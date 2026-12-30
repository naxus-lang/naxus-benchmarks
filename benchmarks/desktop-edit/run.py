"""Drive one generated search screen through three input paths."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from http.server import HTTPServer
from threading import Thread

HERE = Path(__file__).resolve().parent
state = runpy.run_path(str(HERE.parent / 'desktop-state/run.py'))
run = state['run']


def browser(web, profile):
    base = state['COMPILER'] / 'scripts/bootstrap'
    sys.path.insert(0, str(base))
    env = runpy.run_path(str(base / 'test-browser.py'))
    import component_browser
    import store_browser
    chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    stream = io.StringIO()
    with HTTPServer(('127.0.0.1', 0), env['Fixture']) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with contextlib.redirect_stdout(stream):
                env['run'](chrome, server, web, profile, 'edit',
                           observe=component_browser.OBSERVE, action=store_browser.CHECK,
                           before=component_browser.TRACE + store_browser.TRACE,
                           after='\n' + (HERE / 'edit.js').read_text())
        finally:
            server.shutdown()
            worker.join()
    return json.loads(stream.getvalue().splitlines()[0].split(' ', 1)[1])


def build(out, profile, mode):
    driver = out / (mode + '-' + profile)
    flags = ['-DCUSTOM'] if mode == 'custom' else []
    if mode == 'manual':
        flags.append('-DMANUAL')
    run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
        '-Wall', '-Wextra', '-Werror', '-Wno-override-module',
        '-O0' if profile == 'debug' else '-O2', *flags,
        '-I', Path(os.environ['NAXUS_SDK']) / 'runtime', HERE / ('archive.m' if mode == 'archive' else 'probe.m'),
        out / 'desktop.ll',
        Path(os.environ['NAXUS_SDK']) / 'lib' / ('libnaxus_desktop_debug.a' if profile == 'debug' else 'libnaxus_desktop.a'),
        '-o', driver, cwd=out)
    return driver


def archive_check(out, profile):
    driver = build(out, profile, 'archive')
    env = os.environ.copy()
    env.pop('NX_UI_PAINT_STAGE', None)
    for stage in ('default', '4'):
        if stage == '4':
            env['NX_UI_PAINT_STAGE'] = stage
        log = run(driver, cwd=out, env=env)
        (out / f'archive-{profile}-{stage}.log').write_text(log)
        assert 'PASS SDK archive' in log
        print(profile, stage, 'PASS SDK archive', flush=True)


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    out = Path(tempfile.mkdtemp(prefix='desktop-edit-')).resolve()
    print(out, flush=True)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    cli, compiler = sdk / 'bin/naxus', sdk / 'bin/naxus-compiler'
    print(sdk, run(cli, '--version', cwd=out), state['digest'](compiler), flush=True)
    native, web = state['example'](out)
    probe = state['comparison_sdk'](sdk, out)
    run(compiler, 'compile', 'main.nx', '-o', out / 'desktop.ll', cwd=native)
    cases = []
    for profile, flags in [('debug', []), ('release', ['--release'])]:
        state['build_pair'](sdk, probe, native, web, *flags)
        if '--build-only' in sys.argv:
            for mode in ('archive', 'standard', 'custom'):
                print('built', build(out, profile, mode), flush=True)
            continue
        samples = browser(web, profile)
        (out / (profile + '.json')).write_text(json.dumps(samples, ensure_ascii=False))
        expected = samples['settled']
        assert samples['composing'] == ['おおさか', 2]
        archive_check(out, profile)
        cases.append((profile, expected))
    if '--build-only' in sys.argv:
        return
    # Only the custom control requires an active key window. Keep both
    # profiles of the other clients observable if activation times out.
    for mode in ('standard', 'custom'):
        for profile, expected in cases:
            driver = build(out, profile, mode)
            log = run(driver, cwd=out, env=dict(os.environ, NX_UI_PAINT_STAGE='4' if mode == 'custom' else '3'))
            driver.with_suffix('.log').write_text(log)
            actual = [json.loads(line[7:]) for line in log.splitlines() if line.startswith('sample ')]
            assert actual == expected and len(actual) == 11, (actual, expected)
            assert 'PASS closed' in log
            print(profile, mode, 'PASS', len(actual), flush=True)
    print(build(out, 'release', 'manual'))


if __name__ == '__main__':
    main()
