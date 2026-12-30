"""M32.3.3: build once, observe the same split view on Desktop and Web."""
import argparse
from http.server import HTTPServer
import os
from pathlib import Path
import runpy
import shutil
import sys
from threading import Thread

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'split'
sys.path.insert(0, str(HERE.parent / 'desktop-city'))
from run import COMPILER, comparison_sdk, digest, project, run

PROFILES = (('debug', [], '0', '_debug'), ('release', ['--release'], '2', ''))


def prepare(root, web=False):
    root.mkdir()
    for name in ('file-row.nx', 'split-component.nx', 'split.html', 'split.css'):
        shutil.copyfile(SOURCE / name, root / name)
    shutil.copyfile(SOURCE / ('web.nx' if web else 'main.nx'), root / 'main.nx')
    manifest = (SOURCE / 'naxus.toml').read_text()
    if web:
        shutil.copyfile(SOURCE / 'index.html', root / 'index.html')
        manifest += 'target = "js"\n'
    (root / 'naxus.toml').write_text(manifest)


def negatives(cli, root):
    css = root / 'split.css'
    html = root / 'split.html'
    sheet = css.read_text()
    page = html.read_text()
    exe = root / 'out/release/split'
    before = digest(exe)

    def reject(path, content, token, reason):
        path.write_bytes(content.encode())
        offset = content.rindex('<' + token) + 1 if path == html else content.rindex(token)
        line = content.count('\n', 0, offset) + 1
        column = offset - content.rfind('\n', 0, offset)
        check = run(cli, 'check', cwd=root, ok=False)
        build = run(cli, 'build', '--release', cwd=root, ok=False)
        assert check == build and reason in check, (token, check, build)
        assert f'{path}\n{line}\n{column}\n' in check, check
        assert digest(exe) == before
        print('PASS', path.name, line, column, token, reason)

    for statement, token, reason in (
        ('.panes { display: grid; }', 'grid', 'unsupported value'),
        ('.panes { flex-wrap: wrap; }', 'flex-wrap', 'unsupported property'),
        ('.panes { overflow-y: auto; }', 'overflow-y', 'requires flex-direction'),
        ('.panes { gap: 1rem; }', '1rem', 'unsupported value'),
        ('.panes { gap: calc(var(--spacing) * 2); }', 'calc', 'unsupported value'),
        ('.left { width: 50%; }', '50%', 'unsupported value'),
        ('.left { color: var(--ink); }', 'var', 'unsupported value'),
        ('.left:focus { color: black; }', '.left', 'unsupported selector'),
        ('@media (width < 480px) { .panes { gap: 0; } }', '@media', 'unsupported selector'),
        ('@layer utilities { .flex { display: flex; } }', '@layer', 'unsupported selector'),
        ('li { height: 24px; }', 'li', 'unsupported selector'),
    ):
        reject(css, sheet + '\r\n  ' + statement, token, reason)
    css.write_text(sheet)
    # These are HTML ownership restrictions. No CSS value is changed.
    head, tail = page.rsplit('</div>', 1)
    for fragment, tag in (('<div class="flex"></div>', 'div'), ('<ul></ul>', 'ul')):
        reject(html, head + '  ' + fragment + '\n</div>' + tail, tag,
               'unsupported desktop binding: element ' + tag)
    html.write_text(page)
    run(cli, 'check', cwd=root)
    run(cli, 'build', '--release', cwd=root)


def build(out):
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    cli, compiler = sdk / 'bin/naxus', sdk / 'bin/naxus-compiler'
    out.mkdir()
    print(run(cli, '--version', cwd=out), digest(compiler), flush=True)
    native, web = out / 'native', out / 'web'
    prepare(native)
    prepare(web, True)
    comparison = comparison_sdk(sdk, out)
    for tool, root in ((sdk, native), (comparison, web)):
        project(tool, root, 'check')
        for profile, flags, _, _ in PROFILES:
            project(tool, root, 'build', *flags)
            target = 'split' if root == native else 'main.mjs'
            print('PASS', root.name, profile, digest(root / 'out' / profile / target))
    negatives(cli, native)
    module = out / 'split.ll'
    run(compiler, 'compile', 'main.nx', '-o', module, cwd=native)
    for profile, _, opt, suffix in PROFILES:
        for name in ('split-core', 'split'):
            exe = out / (profile + '-' + name)
            run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
                '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O' + opt,
                '-I', sdk / 'runtime', HERE.parent / f'desktop-layout/{name}.m', module,
                sdk / 'lib' / f'libnaxus_desktop{suffix}.a', '-o', exe, cwd=out)
            if name == 'split-core':
                deps = run('otool', '-L', exe, cwd=out)
                assert not any(lib in deps for lib in ('AppKit', 'Metal', 'QuartzCore')), deps
                print(profile, run(exe, cwd=out).strip())
        print('PASS linked', profile, flush=True)


def desktop(out):
    reference = None
    for profile, *_ in PROFILES:
        for stage in ('0', '4'):
            log = run(out / (profile + '-split'), cwd=out, env=dict(os.environ, NX_UI_PAINT_STAGE=stage))
            print(profile, stage, log, flush=True)
            assert 'PASS split' in log
            steps = [line for line in log.splitlines() if line.startswith('scale=')]
            assert len(steps) == 12, steps
            logical = [line.split(' ', 1)[1] for line in steps]
            assert logical[:6] == logical[6:], steps
            if reference is None:
                reference = steps
            assert steps == reference, (profile, stage, steps, reference)
    print('PASS matching logical rectangles for both displays, profiles and scales')


def browser(out):
    sys.path.insert(0, str(COMPILER / 'scripts/bootstrap'))
    env = runpy.run_path(str(COMPILER / 'scripts/bootstrap/test-browser.py'))
    web = out / 'web'
    chrome = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')

    class Fixture(env['Fixture']):
        def do_GET(self):
            self.server.files['/split.css'] = ('text/css', (web / 'split.css').read_bytes())
            super().do_GET()

    with HTTPServer(('127.0.0.1', 0), Fixture) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            for profile, *_ in PROFILES:
                env['run'](chrome, server, web, profile, 'split', action=(HERE / 'split.js').read_text())
        finally:
            server.shutdown()
            worker.join()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Python assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=('build', 'desktop', 'web'))
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    {'build': build, 'desktop': desktop, 'web': browser}[args.step](args.out.resolve())
