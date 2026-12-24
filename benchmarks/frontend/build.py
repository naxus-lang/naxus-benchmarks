"""Build isolated fixtures. Never edit the selected compiler checkout."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMPILER = Path(os.getenv("NAXUS_COMPILER", ROOT.parent / "naxus/compiler")).resolve()
PAGES = ("store", "forms", "site", "lifetime", "hosts")


def replace(file, before, after):
    text = file.read_text()
    if text.count(before) != 1:
        raise ValueError(f"fixture drift in {file.name}: {before}")
    file.write_text(text.replace(before, after))


def prepare(app, name):
    if name in ("site", "hosts", "lifetime"):
        replace(app / "features/search/search.html", "</li>", '<input aria-label="行メモ"></li>')
    if name == "hosts":
        # Two independent home views in one shared app, without global URL navigation.
        shell = app / "app/app-component.nx"
        replace(shell, "import { AppRoutes } from './app-routes.nx';",
                "import { HomeComponent } from '../features/home/home-component.nx';")
        replace(shell, ',\n  routes: AppRoutes', '')
        replace(shell, 'theme: string', 'visible: boolean = true;\n  hide(): void { this.visible = false; }\n  show(): void { this.visible = true; }\n  theme: string')
        html = app / 'app/app.html'
        replace(html, '<a [routerLink]="HomeRoute">ホーム</a>',
                '<button type="button" (click)="show()">ホーム</button>')
        replace(html, '<a [routerLink]="AboutRoute">紹介</a>',
                '<button type="button" (click)="hide()">紹介</button>')
        replace(html, '<router-outlet></router-outlet>', '@if (visible) { <app-home></app-home> }')
        replace(app / "main.nx", "return 0.0;", 'this.ui.mount<AppComponent>("other");return 0.0;')
        replace(app / "index.html", "</body>", '<div id="other"></div></body>')
    if name != "lifetime":
        return
    # The shell outlives each routed view. It witnesses the same Store updates.
    replace(app / "app/app.html", "</header>", '''
        <button id="advance" (click)="advance()">次へ</button>
        <span id="witness">{{ current }}</span></header>''')
    shell = app / "app/app-component.nx"
    replace(shell, "import { Store }", """import { ExamplesState } from '../features/examples/examples-state.nx';
import { SelectExample } from '../features/examples/select-example.nx';
import { Store }""")
    replace(shell, "constructor(", """current: int = 0;
  advance(): void {
    if (this.current == 1) { this.examples.dispatch(new SelectExample { id: 2 }); }
    else { this.examples.dispatch(new SelectExample { id: 1 }); }
  }
  seen(id: int): void { this.current = id; }
  constructor(private examples: Store<ExamplesState>, """)
    replace(shell, "onInit(): void {", """onInit(): void {
    this.examples.select(ExamplesState.current).subscribe(this, id => this.seen(id));""")
    view = app / "features/examples/examples-component.nx"
    (view.parent / "sequence.nx").write_text("""
class Sequence {
  private last: int;
  next(): int { this.last = this.last + 1; return this.last; }
}
""")
    replace(view, "import { Store }", "import { Sequence } from './sequence.nx';\nimport { Store }")
    replace(view, "constructor(", "owner: int = 0;\n  constructor(private sequence: Sequence, ")
    replace(view, "onInit(): void {", "onInit(): void { this.owner = this.sequence.next();")
    replace(view, "show(id: int): void {", '''show(id: int): void {
    console.log(1000 + this.owner * 10 + id);''')


def naxus(sdk, work, public):
    compiler = sdk / "bin/naxus-compiler"
    subprocess.run(["shasum", "-a", "256", "--check", "--quiet", "SHA256SUMS"],
                   cwd=sdk, check=True)
    for item in ("components", "state", "browser"):
        if (sdk / f"lib/naxus-{item}.js").read_bytes() != (COMPILER.parent / f"tools/debug/browser/{item}.js").read_bytes():
            raise ValueError(f"SDK mismatch: {item}")
    for item in ("runtime", "packages"):
        subprocess.run(["diff", "-rq", COMPILER / item, sdk / item], check=True)
    for name in PAGES:
        src = COMPILER / "examples" / ("site" if name in ("lifetime", "hosts") else name)
        app = shutil.copytree(src, work / name, ignore=shutil.ignore_patterns("out", ".naxus"))
        prepare(app, name)
        for flags in ([], ["--release"]):
            subprocess.run([compiler, "build", *flags], cwd=app, check=True)
        for profile in ("debug", "release"):
            folder = app / "out" / profile
            if list(folder.glob("*.mjs")) != [folder / "main.mjs"] or list(folder.glob("*.map")):
                raise ValueError(f"unexpected JS output: {name}/{profile}")
        body = (app / "out/release/main.mjs").read_bytes()
        if body != (app / "out/debug/main.mjs").read_bytes():
            raise ValueError(f"Debug/Release mismatch: {name}")
        dest = public / name
        dest.mkdir(parents=True)
        (dest / "main.mjs").write_bytes(body)
        html = (app / "index.html").read_text().replace("/out/debug/main.mjs", "/main.mjs")
        (dest / "index.html").write_text(html)
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
            [compiler, sdk / "bin/naxus-debug", sdk / "bin/naxus-dev"]}


def other(target, public):
    if target == "angular":
        subprocess.run(["node", "node_modules/@angular/cli/bin/ng.js", "build",
                        "--output-path", public.parent / "angular-output"], cwd=HERE,
                       check=True, env=dict(os.environ, NG_CLI_ANALYTICS="false"))
    for name in PAGES:
        dest = public / name
        if target == "angular":
            shutil.copytree(public.parent / "angular-output/browser", dest)
            replace(dest / "index.html", "<app-root>", f'<app-root data-page="{name}">')
        else:
            dest.mkdir(parents=True)
            shutil.copy(HERE / "vanilla/main.mjs", dest)
            shutil.copy(HERE / "data.json", dest)
            (dest / "index.html").write_text(f'<!doctype html><meta charset="utf-8"><body data-page="{name}"><script type="module" src="/main.mjs"></script>')
