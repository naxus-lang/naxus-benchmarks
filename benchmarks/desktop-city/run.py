"""Run in a macOS GUI session with a private build-workspace SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from web import history

HERE = Path(__file__).resolve().parent
COMPILER = Path(os.getenv("NAXUS_COMPILER", HERE.parents[2] / "naxus/compiler")).resolve()
SOURCE = COMPILER / "examples/store"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def common(folder):
    return {str(path.relative_to(folder)): digest(path)
            for path in sorted((folder / 'features').rglob('*')) if path.suffix in ('.nx', '.html')}


def run(*args, cwd, ok=True, timeout=40, env=None):
    proc = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=timeout, env=env)
    log = proc.stdout + proc.stderr
    assert (proc.returncode == 0) == ok, (args, proc.returncode, log)
    return log


def comparison_sdk(sdk, out):
    """The legacy BrowserApplication fixture requires the private JS driver."""
    existing = os.getenv('NAXUS_COMPARISON_SDK')
    if existing:
        probe = Path(existing)
        if not probe.is_absolute() or probe.resolve().is_relative_to(sdk.resolve()):
            raise ValueError('NAXUS_COMPARISON_SDK must be an absolute path outside NAXUS_SDK')
    else:
        probe = out / 'comparison-sdk'
        run(sys.executable, '-B', COMPILER / 'scripts/bootstrap/build-comparison.py',
            sdk, probe, cwd=out, timeout=900)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=probe)

    # build-comparison.py rebuilds five executables and their two version files.
    def inputs(root):
        files = {}
        for line in (root / 'SHA256SUMS').read_text().splitlines():
            sha, name = line.split(maxsplit=1)
            files[name] = sha
        for tool, version in (('naxus-editor', 'v2'), ('naxus-daemon', 'v1')):
            marker = f'lib/{tool}-{version}'
            assert (root / marker).read_text().strip() == files['bin/' + tool]
            del files[marker]
        for tool in ('naxus', 'naxus-compiler', 'naxus-pm', 'naxus-editor', 'naxus-daemon'):
            del files['bin/' + tool]
        return files

    assert inputs(probe) == inputs(sdk), 'comparison SDK does not match the development SDK'
    print('Web comparison', probe, digest(probe / 'bin/naxus-compiler'), flush=True)
    return probe


def project(sdk, folder, *args, ok=True):
    return run(sdk / 'bin/naxus', *args, cwd=folder, ok=ok, env=dict(os.environ, NAXUS_SDK=str(sdk)))


def build_pair(sdk, probe, native, web, *flags):
    rejected = project(sdk, web, 'check', ok=False)
    assert 'NX2601 unsupported application target js' in rejected, rejected
    for tool, folder in ((sdk, native), (probe, web)):
        project(tool, folder, 'check')
        project(tool, folder, 'build', *flags)


def prepare(folder):
    folder.mkdir()
    shutil.copytree(SOURCE / 'features', folder / 'features', ignore=shutil.ignore_patterns('*.js'))
    shutil.copyfile(SOURCE / 'desktop-main.nx', folder / 'main.nx')
    manifest = (SOURCE / 'naxus.toml').read_text().replace('target = "js"\n', '')
    (folder / 'naxus.toml').write_text(manifest)
    features = common(folder)
    assert set(features) == {f'features/search/{name}' for name in (
        'city.nx', 'search-component.nx', 'search-input-component.nx', 'search-input.html',
        'search-model.nx', 'search-scope.nx', 'search-state.nx', 'search.html', 'set-query.nx')}
    assert features == common(SOURCE)


def negatives(sdk, probe, out):
    cli = sdk / 'bin/naxus'
    # A user's class of the same name must still use normal native codegen
    # and the normal cache, including on its second build.
    ordinary = out / 'ordinary'
    prepare(ordinary)
    (ordinary / 'desktop-application.nx').write_text(
        'class DesktopApplication { value(): double { return 0.0; } }')
    (ordinary / 'main.nx').write_text("""
import { DesktopApplication } from './desktop-application.nx';
class App {
  constructor(private local: DesktopApplication) {}
  run() { return this.local.value(); }
}
""")
    for _ in range(2):
        run(cli, 'build', '--release', cwd=ordinary)
    assert 'AppKit' not in run('otool', '-L', 'out/release/store-search', cwd=ordinary)
    print('local DesktopApplication is an ordinary native class')
    for i, (name, old, new, reason, token) in enumerate([
        ('search.html', 'query }}', 'qurey }}', 'unknown name qurey', 'qurey'),
        ('search.html', 'data-query', 'data-other', 'unsupported desktop', 'data-other'),
        ('search.html', '<h1>', '<h1 style="color:red">', 'unknown attribute', 'style'),
        ('search-input.html', '(input)', '(blur)', 'unknown event', 'blur'),
        ('search-input.html', 'keyword.value', 'keyword.ownerDocument', 'unknown field', 'ownerDocument'),
        ('search-component.nx', 'templateUrl:', 'styleUrl: "./a.css", templateUrl:', 'missing or external desktop CSS ./a.css', 'styleUrl'),
        ('search-component.nx', 'templateUrl:', 'styleUrl: "./a.txt", templateUrl:', 'relative .css', 'styleUrl'),
        ('search-component.nx', 'templateUrl:', 'styleUrl: "/a.css", templateUrl:', 'relative .css', 'styleUrl'),
        ('search-component.nx', 'templateUrl:', 'styleUrl: "./link.css", templateUrl:', 'external desktop CSS', 'styleUrl'),
        ('search-component.nx', 'import { Store }', "import { BrowserApplication } from '@naxus/browser/browser-application';\nimport { Store }", 'NX2604', "'@naxus/browser"),
        ('search-input.html', 'change(keyword.value)', 'change(count)', 'string', 'count'),
    ]):
        case = out / f'negative-{i}'
        prepare(case)
        path = case / 'features/search' / name
        if './link.css' in new:
            outside = case / 'outside.css'
            outside.write_text('')
            (path.parent / 'link.css').symlink_to(outside)
        src = path.read_text()
        assert old in src
        path.write_text(src.replace(old, new, 1))
        checked = run(cli, 'check', cwd=case, ok=False)
        log = run(cli, 'build', '--release', cwd=case, ok=False)
        (case / 'diagnostic.log').write_text(log)
        assert checked == log and reason in log and name in log, log
        line = src[:src.index(old)].count('\n') + 1
        column = path.read_text().splitlines()[line-1].index(token) + 1
        assert f'{name}\n{line}\n{column}\n' in log, log
        assert not (case / 'out/release/store-search').exists()
        if token in ('qurey', 'count'):
            web = out / f'web-negative-{i}'
            shutil.copytree(case / 'features', web / 'features')
            for source in ('main.nx', 'naxus.toml'):
                shutil.copyfile(SOURCE / source, web / source)
            error = project(probe, web, 'check', ok=False)
            assert error == project(probe, web, 'build', '--release', ok=False)
            assert error.replace(str(web), str(case)) == log, (error, log)
            assert not (web / 'out/release/main.mjs').exists()
            (web / 'diagnostic.log').write_text(error)
            print(name, token, 'Web and Native diagnostics matched')
        print(name, reason, 'rejected', flush=True)


def retained(log):
    counts = re.findall(r'^cycle=(\d+) fields=(\d+)$', log, re.M)
    assert [int(i) for i, _ in counts] == list(range(1, 16)), counts
    fields = [int(n) for _, n in counts]
    assert max(fields) <= fields[0] <= 1, fields
    return fields


def compare(log, oracle):
    samples = [json.loads(line[7:]) for line in log.splitlines() if line.startswith('sample ')]
    assert len(samples) == len(oracle)-1
    for actual, expected in zip(samples, oracle):
        # AppKit may focus the field on open. Native button focus is platform-specific.
        a, b = actual.copy(), expected.copy()
        if b['phase'] == 'initial' or b['actions'] == 4:
            a.pop('selection')
            b.pop('selection')
        assert a == b, (a, b)
    assert 'report begin\n京\n2\nreport end' in log
    assert log.count('duplicate desktop key') == 1
    assert 'store rollback and reentry ok' in log
    assert 'extra ok' in log and 'disposed active=0 pending=0 stale=0' in log
    assert 'released windows=0 owners=0 fields=0' in log
    assert oracle[-1]['active'] == oracle[-1]['pending'] == 0
    assert oracle[-1]['snapshot'] == ['京', [1, 2], 2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manual', action='store_true')
    parser.add_argument('--diagnostics', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Python assertions required')
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    out = Path(tempfile.mkdtemp(prefix='desktop-city-')).resolve()
    print(out, flush=True)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    print(run(sdk / 'bin/naxus', '--version', cwd=out), digest(sdk / 'bin/naxus-compiler'))
    folder = out / 'native'
    prepare(folder)
    (out / 'common.json').write_text(json.dumps(common(folder), indent=2))
    cli = sdk / 'bin/naxus'
    exe = folder / 'out/release/store-search'
    run(cli, 'build', '--release', cwd=folder)
    if args.manual:
        subprocess.run([exe], cwd=folder, check=True)
        return
    probe = comparison_sdk(sdk, out)
    negatives(sdk, probe, out)
    if args.diagnostics:
        return
    # store_browser invokes the CLI in subprocesses that inherit this variable.
    os.environ['NAXUS_SDK'] = str(probe)
    try:
        oracle = history(COMPILER, probe, out)
    finally:
        os.environ['NAXUS_SDK'] = str(sdk)
    assert common(out / 'shared') == common(folder)
    module = out / 'desktop.ll'
    run(sdk / 'bin/naxus-compiler', 'compile', 'main.nx', '-o', module, cwd=folder)
    ir = module.read_text()
    assert 'define internal i32 @desktop_event(' in ir and 'call i32 @ui_run(ptr @desktop_event)' in ir
    assert 'probe_event' not in ir and 'call void @ui_group(' in ir
    for opt, profile in [('0', 'debug'), ('2', 'release')]:
        run(cli, 'build', *(['--release'] if opt == '2' else []), cwd=folder)
        binary = folder / 'out' / profile / 'store-search'
        deps = run('otool', '-L', binary, cwd=out) + run('nm', '-u', binary, cwd=out)
        (out / f'{profile}.deps').write_text(deps)
        assert 'AppKit.framework' in deps
        assert not re.search(r'WebKit|WebView|JavaScriptCore|_JSContext|_JSObject|_dlopen|_execv|_posix_spawn', deps + ir)
        assert not list(folder.rglob('*.mjs')) and not list(folder.rglob('*.js'))
        tree = out / f'tree-{profile}'
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-O'+opt, '-I', sdk / 'runtime',
            HERE / 'tree.m', sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
            '-o', tree, cwd=out)
        deps = run('otool', '-L', tree, cwd=out)
        assert not any(framework in deps for framework in ('AppKit', 'Metal', 'QuartzCore'))
        print(profile, run(tree, cwd=out).strip(), flush=True)
        control = out / f'control-{profile}'
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-O'+opt, HERE / 'control.m', '-o', control, cwd=out)
        reference = run(control, cwd=out)
        (out / f'{profile}-control.log').write_text(reference)
        driver = out / f'probe-{profile}'
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O'+opt,
            '-I', sdk / 'runtime', HERE / 'probe.m', module,
            sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
            '-o', driver, cwd=out)
        presses = []
        for stage in range(5):
            env = dict(os.environ, NX_UI_PAINT_STAGE=str(stage))
            log = run(driver, cwd=out, env=env)
            (out / f'{profile}-{stage}.log').write_text(log)
            compare(log, oracle)
            presses.append(next(line for line in log.splitlines() if line.startswith('AX ')))
            print(profile, 'paint stage', stage, 'PASS', flush=True)
        assert len(set(presses[:3])) == 1 and presses[0].endswith('delta 1'), presses
        assert presses[4] == presses[3] == 'AX NXActionView pressed 1 delta 1', presses
        assert 'PASS button events' in log
        print(presses[3])
        print(presses[0])
        print(next(line for line in log.splitlines() if line.startswith('1000 rows')))
        for stage in (3, 4):
            repeated = run(driver, cwd=out, env=dict(os.environ, NX_CITY_REPEAT='1', NX_UI_PAINT_STAGE=str(stage)))
            (out / f'{profile}-repeat-{stage}.log').write_text(repeated)
            assert '15 repeated closures ok' in repeated
            live, limit = retained(repeated), retained(reference)
            assert all(a <= b for a, b in zip(live, limit)), (live, limit)
            print(profile, stage, 'detached fields', live, 'AppKit', limit, flush=True)
        print(profile, 'PASS generated event, sync/flush, lifetime, reentry', flush=True)
    before = digest(exe)
    page = folder / 'features/search/search.html'
    page.write_text(page.read_text().replace('都市名検索', '別の見出し'))
    run(cli, 'build', '--release', cwd=folder)
    assert digest(exe) != before, 'stale external HTML'
    print('HTML-only edit invalidated the native output')


if __name__ == '__main__':
    main()
