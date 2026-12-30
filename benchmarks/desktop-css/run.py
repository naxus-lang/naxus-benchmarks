"""Build an isolated CSS variant of the shared store example on macOS."""
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'desktop-city'))
from run import SOURCE, comparison_sdk, digest, prepare, project, run


def measured_example(folder):
    shutil.copyfile(HERE / 'measure.html', folder / 'search-input.html')
    child = folder / 'search-input-component.nx'
    child.write_text(child.read_text().replace('  count: int', '''  hint: string = "都市を検索";
  caption: string = "確認";

  english(): void {
    this.hint = "Enter a city name and check the number of matching cities before you continue.";
    this.caption = "Check result count";
  }

  count: int'''))
    root = folder / 'search-component.nx'
    root.write_text(root.read_text().replace('  clear():', '''  reverse(): void {
    let cities = new List<City> {};
    cities.add(new City { id: 2, name: "京都" });
    cities.add(new City { id: 1, name: "東京" });
    this.results = cities;
  }

  clear():'''))
    page = folder / 'search.html'
    page.write_text(page.read_text() + '<button type="button" (click)="reverse()">並べ替え</button>\n')


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    sdk = Path(os.environ['NAXUS_SDK'])
    assert sdk.is_absolute()
    out = Path(tempfile.mkdtemp(prefix='desktop-css-')).resolve()
    print(out, flush=True)
    run('shasum', '-a', '256', '--check', '--quiet', 'SHA256SUMS', cwd=sdk)
    cli = sdk / 'bin/naxus'
    print(run(cli, '--version', cwd=out), digest(sdk / 'bin/naxus-compiler'))
    for opt in ('0', '2'):
        layout = out / ('layout-' + opt)
        run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
            '-Wall', '-Wextra', '-Werror', '-O'+opt, '-I', sdk / 'runtime',
            HERE / 'layout.m', sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
            '-o', layout, cwd=out)
        deps = run('otool', '-L', layout, cwd=out)
        assert not any(framework in deps for framework in ('AppKit', 'Metal', 'QuartzCore'))
        print('O' + opt, run(layout, cwd=out).strip(), flush=True)
    case = out / 'app'
    prepare(case)
    folder = case / 'features/search'
    component = folder / 'search-input-component.nx'
    component.write_text(component.read_text().replace(
        'templateUrl:', 'styleUrl: "./search-input.css", templateUrl:'))
    shutil.copyfile(HERE / 'search-input.html', folder / 'search-input.html')
    css = folder / 'search-input.css'
    valid = (HERE / css.name).read_text()
    exe = case / 'out/release/store-search'
    for statement, reason, token in [
        ('li:first-child { color: white; }', 'selector', 'li'),
        ('p { max-width: 8px; }', 'property', 'max-width'),
        ('label { flex: 1; }', 'property', 'flex'),
        ('.panel { flex-wrap: wrap; }', 'property', 'flex-wrap'),
        ('button:hover { color: white; }', 'selector', 'button'),
        ('.panel > button { width: 1px; }', 'selector', '.panel'),
        ('input { position: fixed; }', 'property', 'position'),
        ('input { gap: 4px; }', 'property', 'gap'),
        ('button { width: 20%; }', 'value', '20%'),
        ('input { font-size: -1px; }', 'value', '-1px'),
        ('input { color: #gggggg; }', 'value', '#gggggg'),
        ('.panel { display: grid; }', 'value', 'grid'),
        ('.panel { flex-direction: column-reverse; }', 'value', 'column-reverse'),
        ('input { flex-grow: 1.5; }', 'value', '1.5'),
        ('input { flex-shrink: -2; }', 'value', '-2'),
        ('input { flex-basis: 25%; }', 'value', '25%'),
        ('.panel { flex-grow: 2; }', 'property', 'flex-grow'),
        ('.panel { overflow-y: auto; }', 'requires flex-direction', 'overflow-y'),
        ('.panel { flex-direction: column; overflow-y: scroll; }', 'requires height', 'overflow-y'),
        ('input { overflow-y: clip; }', 'property', 'overflow-y'),
        ('.panel { overflow-y: visible; }', 'value', 'visible'),
        ('.panel { overflow-x: scroll; }', 'property', 'overflow-x'),
        ('button { font-family: serif; }', 'value', 'serif'),
        ('input { width 12px; }', 'expected :', '12px'),
    ]:
        css.write_bytes((valid + '\r\n  ' + statement).encode())
        check = run(cli, 'check', cwd=case, ok=False)
        build = run(cli, 'build', '--release', cwd=case, ok=False)
        assert check == build and reason in build, (statement, check, build)
        assert f'{css}\n{len(valid.splitlines())+2}\n{statement.index(token)+3}\n' in build, build
        assert not exe.exists()
        print('rejected', statement, flush=True)
    css.write_text(valid)
    run(cli, 'check', cwd=case)
    run(cli, 'build', '--release', cwd=case)
    initial = digest(exe)
    overlay = out / 'overlay'
    for binary in ('naxus', 'naxus-editor'):
        for source in ('button { display: grid; }', valid):
            overlay.write_text(source)
            message = run(sdk / 'bin' / binary, 'editor', case / 'main.nx', 'diagnostics',
                          '0', css, overlay, cwd=case, ok=source == valid)
            assert f'source\n{css}\n' in message, message
            if source != valid:
                assert f'{css}\n1\n19\ndesktop CSS: unsupported value' in message, message
            assert css.read_text() == valid
    css.write_text('input { width: 3em; }')
    failure = run(cli, 'build', '--release', cwd=case, ok=False)
    assert 'unsupported value' in failure and digest(exe) == initial
    print('PASS editor overlay, recovery and failed rebuild')
    css.write_text(valid.replace('100px', '110px'))
    run(cli, 'build', '--release', cwd=case)
    assert initial != digest(exe)
    css.write_text(valid)
    run(cli, 'build', '--release', cwd=case)
    print('PASS CSS-only rebuild', exe, flush=True)
    web = out / 'web'
    shutil.copytree(case / 'features', web / 'features')
    for name in ('main.nx', 'naxus.toml'):
        shutil.copyfile(SOURCE / name, web / name)
    (web / 'features/search' / css.name).write_text('button:hover { display: grid; }')
    comparison = comparison_sdk(sdk, out)
    project(comparison, web, 'check')
    project(comparison, web, 'build', '--release')
    assert (web / 'out/release/main.mjs').exists()
    print('PASS Web accepts browser CSS', flush=True)
    for variant in ('search-input', 'resize', 'column', 'clip', 'fit', 'forced', 'scroll', 'measure'):
        if variant == 'measure':
            measured_example(folder)
        if variant in ('fit', 'forced', 'scroll'):
            shutil.copyfile(HERE / 'scroll.html', folder / 'search-input.html')
        if variant in ('fit', 'forced'):
            mode = 'auto' if variant == 'fit' else 'scroll'
            sheet = (HERE / 'scroll.css').read_text().replace('112px', '176px')
            css.write_text(sheet.replace('overflow-y: auto', 'overflow-y: ' + mode))
        else:
            css.write_text((HERE / (variant + '.css')).read_text())
        run(cli, 'check', cwd=case)
        run(cli, 'build', '--release', cwd=case)
        shutil.copy2(exe, out / variant)
        print('built', out / variant, flush=True)
        module = out / (variant + '.ll')
        run(sdk / 'bin/naxus-compiler', 'compile', 'main.nx', '-o', module, cwd=case)
        assert 'flex-child' not in module.read_text()
        for opt in ('0', '2'):
            probe = out / (variant + '-probe-' + opt)
            run('/usr/bin/clang', '-fobjc-arc', '-fmodules', f'-fmodules-cache-path={out}/modules',
                '-Wall', '-Wextra', '-Werror', '-Wno-override-module', '-O'+opt,
                '-I', sdk / 'runtime', HERE / 'probe.m', module,
                sdk / 'lib' / ('libnaxus_desktop_debug.a' if opt == '0' else 'libnaxus_desktop.a'),
                '-o', probe, cwd=out)
            if '--build-only' not in sys.argv:
                result = run(probe, cwd=out, env=dict(os.environ, NX_VARIANT=variant))
                print(result, flush=True)
                if variant == 'measure':
                    assert 'PASS measured text' in result
                    continue
                if variant in ('clip', 'fit', 'forced', 'scroll'):
                    assert 'PASS viewport' in result
                assert 'PASS edit shortcuts' in result
                assert 'PASS IME' in result
                assert 'PASS CSS' in result and '\n京\n2\n' in result


if __name__ == '__main__':
    main()
