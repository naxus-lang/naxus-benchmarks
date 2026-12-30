"""Build the two-field variant without changing the M31.5 comparison."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
state = runpy.run_path(str(HERE.parent / 'desktop-state/run.py'))
run, replace = state['run'], state['replace']


def example(out):
    native, web = state['example'](out)
    for app in (native, web):
        folder = app / 'features/search'
        shutil.copyfile(HERE / 'search-input.html', folder / 'search-input.html')
        shutil.copyfile(HERE / 'fields.css', folder / 'search-input.css')
        component = folder / 'search-component.nx'
        replace(component, '  templateUrl:', '  styleUrl: "./search-input.css",\n  templateUrl:')
        replace(component, '  query: string', '''  memo: string = "";

  write(text: string): void {
    this.memo = text;
  }

  query: string''')
        replace(folder / 'search.html', '<h1>都市名検索</h1>', '<h1>都市検索とメモ</h1>')
        replace(folder / 'search.html', '<app-search-summary',
                (HERE / 'memo.html').read_text() + '<app-search-summary')
    assert state['common'](native) == state['common'](web)
    return native, web


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    out = Path(tempfile.mkdtemp(prefix='desktop-focus-')).resolve()
    print(out, flush=True)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    compiler = sdk / 'bin/naxus-compiler'
    cli = sdk / 'bin/naxus'
    print(run(cli, '--version', cwd=out), state['digest'](compiler), flush=True)
    native, web = example(out)
    comparison = state['comparison_sdk'](sdk, out)
    state['build_pair'](sdk, comparison, native, web, '--release')
    module = out / 'desktop.ll'
    run(compiler, 'compile', 'main.nx', '-o', module, cwd=native)
    if '--build-only' in sys.argv:
        return
    for opt in ('0', '2'):
        probe = out / ('focus-' + opt)
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O'+opt,
            '-I', sdk / 'runtime', HERE / 'probe.m', module,
            sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
            '-o', probe, cwd=out)
        log = run(probe, cwd=out, env=dict(os.environ, NX_UI_PAINT_STAGE='3'))
        (out / ('focus-' + opt + '.log')).write_text(log)
        for check in ('isolated history', 'copy, cancellation and insertion', 'focus'):
            assert 'PASS ' + check in log, check
            print('O' + opt, 'PASS', check, flush=True)
        for buttons in ('', '1'):
            env = dict(os.environ, NX_UI_PAINT_STAGE='4')
            if buttons:
                env['NX_TEST_BUTTON_TAB'] = buttons
            log = run(probe, cwd=out, env=env)
            (out / f'custom-{opt}-{buttons or "default"}.log').write_text(log)
            assert 'PASS isolated history' in log and 'PASS independent selection' in log
            print('O' + opt, 'PASS custom history, selection, IME, focus', buttons or 'default')
        env = dict(os.environ, NX_UI_PAINT_STAGE='3', NX_TEST_BUTTON_TAB='1')
        log = run(probe, cwd=out, env=env)
        (out / ('buttons-' + opt + '.log')).write_text(log)
        assert 'PASS focus' in log
        print('O' + opt, 'PASS Tab and Shift+Tab including painted buttons', flush=True)


if __name__ == '__main__':
    main()
