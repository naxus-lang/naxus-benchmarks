"""Compare a pair of fixed siblings using the same scoped Store."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
from http.server import HTTPServer
from threading import Thread

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'desktop-city'))
from run import COMPILER, SOURCE, common, digest, prepare, run


def replace(file, old, new):
    text = file.read_text()
    assert text.count(old) == 1, old
    file.write_text(text.replace(old, new))


def example(out):
    native = out / 'native'
    prepare(native)
    folder = native / 'features/search'
    for file in ('search-input.html', 'search-summary.html', 'search-summary-component.nx', 'summary.css'):
        shutil.copyfile(HERE / file, folder / file)
    shutil.copyfile(HERE.parent / 'desktop-css/search-input.css', folder / 'search-input.css')
    root = folder / 'search-component.nx'
    # Import order intentionally differs from the two hosts in search.html.
    replace(root, 'import { SearchInputComponent }', """import { SearchSummaryComponent } from './search-summary-component.nx';
import { SearchInputComponent }""")
    replace(root, '  clear()', '''  onDestroy(): void {
    console.log("root destroyed");
  }

  clear()''')
    replace(folder / 'search.html', '''<p [attr.data-query]="query">検索語「{{ query }}」</p>
<p>検索結果 {{ count }} 件</p>''',
            '<app-search-summary [value]="count" (searched)="search($event)"></app-search-summary>')
    child = folder / 'search-input-component.nx'
    replace(child, '  templateUrl:', '  styleUrl: "./search-input.css",\n  templateUrl:')
    replace(child, '  onInit(): void {', '''  onChanges(): void {
    console.log("input changed");
  }

  onDestroy(): void {
    console.log("input destroyed");
  }

  preset(): void {
    this.change("京");
  }

  onInit(): void {
    console.log("input init");''')
    web = out / 'web'
    shutil.copytree(native / 'features', web / 'features')
    for name in ('main.nx', 'naxus.toml', 'index.html'):
        shutil.copyfile(SOURCE / name, web / name)
    replace(web / 'main.nx', 'return 0.0;', 'this.ui.unmount("absent"); return 0.0;')
    expected = set(common(SOURCE)) | {'features/search/search-summary-component.nx',
                                     'features/search/search-summary.html'}
    assert set(common(web)) == expected and common(web) == common(native)
    for sheet in folder.glob('*.css'):
        assert digest(sheet) == digest(web / 'features/search' / sheet.name)
    return native, web


def browser(web, profile):
    base = COMPILER / 'scripts/bootstrap'
    sys.path.insert(0, str(base))
    env = runpy.run_path(str(base / 'test-browser.py'))
    import component_browser
    import store_browser
    chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    with HTTPServer(('127.0.0.1', 0), env['Fixture']) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        stream = io.StringIO()
        try:
            with contextlib.redirect_stdout(stream):
                env['run'](chrome, server, web, profile, 'sibling Store',
                           observe=component_browser.OBSERVE, action=store_browser.CHECK,
                           before=component_browser.TRACE + store_browser.TRACE,
                           after='\n' + (HERE / 'history.js').read_text())
        finally:
            server.shutdown()
            worker.join()
    return json.loads(stream.getvalue().splitlines()[0].split(' ', 1)[1])


def negative(sdk, out, native):
    case = out / 'duplicate'
    shutil.copytree(native, case, ignore=shutil.ignore_patterns('out', '.naxus'))
    page = case / 'features/search/search.html'
    lines = page.read_text().splitlines()
    assert lines[1].startswith('<app-search-input ')
    lines.insert(3, lines[1])
    page.write_text('\n'.join(lines) + '\n')
    cli = sdk / 'bin/naxus'
    error = run(cli, 'check', cwd=case, ok=False)
    assert error == run(cli, 'build', '--release', cwd=case, ok=False)
    assert 'search.html\n4\n2\nunsupported desktop binding: child' in error, error
    assert not (case / 'out/release/store-search').exists()
    print('PASS duplicate child rejected at the second tag', flush=True)


def compare(log, expected):
    samples, hooks = [], []
    for line in log.splitlines():
        if line.startswith(('input ', 'summary ', 'root ')):
            hooks.append(line)
        if line.startswith('sample '):
            item = json.loads(line[7:])
            item['hooks'], hooks = hooks, []
            samples.append(item)
    assert len(samples) == len(expected) == 19 and not hooks, (len(samples), len(expected), hooks)
    for i, (a, b) in enumerate(zip(samples, expected)):
        assert a == b, (i, a, b)
    assert samples[0]['hooks'] == ['input changed', 'input init', 'summary changed', 'summary init']
    assert samples[0]['active'] == 5 and samples[0]['outputs'] == 2
    assert samples[5]['hooks'] == ['input changed'] and not samples[7]['hooks']
    assert samples[7]['pending'] == 2 and not samples[7]['order']
    for index in (12, 13, 15):
        assert (samples[index]['active'], samples[index]['outputs']) == (4, 1)
    assert samples[13]['snapshot'] == ['京', [1, 2], 2]
    assert samples[15]['snapshot'] == ['大阪', [3], 1]
    assert samples[17]['snapshot'] == ['', [1, 2, 3], 3]
    assert samples[-1]['hooks'][-3:] == ['summary destroyed', 'input destroyed', 'root destroyed']
    assert samples[-1]['active'] == samples[-1]['pending'] == samples[-1]['outputs'] == 0


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    out = Path(tempfile.mkdtemp(prefix='desktop-state-')).resolve()
    print(out, flush=True)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    cli = sdk / 'bin/naxus'
    compiler = sdk / 'bin/naxus-compiler'
    print(run(cli, '--version', cwd=out), digest(compiler))
    native, web = example(out)
    negative(sdk, out, native)
    module = out / 'desktop.ll'
    run(compiler, 'compile', 'main.nx', '-o', module, cwd=native)
    last = None
    for profile, opt in [('debug', '0'), ('release', '2')]:
        flags = [] if opt == '0' else ['--release']
        for folder in (native, web):
            run(cli, 'check', cwd=folder)
            run(cli, 'build', *flags, cwd=folder)
        if '--build-only' in sys.argv:
            continue
        oracle = browser(web, profile)
        (out / (profile + '.json')).write_text(json.dumps(oracle, ensure_ascii=False, indent=2))
        assert last is None or last == oracle
        last = oracle
        print(profile, 'Chrome', len(oracle), 'samples', flush=True)
        driver = out / ('probe-' + profile)
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O'+opt,
            '-I', sdk / 'runtime', HERE / 'probe.m', module,
            sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
            '-o', driver, cwd=out)
        for stage in (3, 4):
            log = run(driver, cwd=out, env=dict(os.environ, NX_UI_PAINT_STAGE=str(stage)))
            (out / f'{profile}-{stage}.log').write_text(log)
            compare(log, oracle)
        print(profile, 'PASS Web and Native, sibling events and teardown', flush=True)


if __name__ == '__main__':
    main()
