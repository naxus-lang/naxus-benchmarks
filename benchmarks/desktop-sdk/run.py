"""Check ordinary SDK projects and optionally collect separate macOS timings."""
import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import time

HERE = Path(__file__).resolve().parent
SDK = Path(os.environ['NAXUS_SDK']).resolve()
COMPILER = Path(os.environ['NAXUS_COMPILER']).resolve()


def run(*args, cwd, env=None):
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError((args, result.returncode, result.stdout, result.stderr))
    return result.stdout + result.stderr


def check_desktop(product, cwd):
    symbols = run('/usr/bin/nm', '-j', product, cwd=cwd).splitlines()
    assert '_ui_run' in symbols and '_OBJC_CLASS_$_NXTextArea' in symbols, product
    for name in ('DockTrial', 'makeTrial', 'SDKObservation', 'probe_event', 'nx_desktop_document_',
                 'NXDocumentInput', 'NXDocumentWindow', 'NXDocumentBrowser', 'nxNewDocumentEditor'):
        assert not any(name in symbol for symbol in symbols), (product, name)
    assert 'WebKit' not in run('/usr/bin/otool', '-L', product, cwd=cwd)


def prepare(out, build_only):
    out.mkdir(parents=True)
    run('shasum', '-a', '256', '--quiet', '-c', 'SHA256SUMS', cwd=SDK)
    print(run('shasum', '-a', '256', 'bin/naxus-compiler', cwd=SDK))
    flags = ['-fmodules', '-fobjc-arc', '-Wall', '-Wextra', '-Werror', '-O2']
    run('/usr/bin/clang', *flags, HERE / 'launch.m', '-o', 'launch', cwd=out)
    run('/usr/bin/clang', *flags, '-c', HERE / 'observe.m', '-o', 'observe.o', cwd=out)
    for project in ('store', 'store-desktop', 'text-editor'):
        shutil.copytree(COMPILER / 'examples' / project, out / project,
                        ignore=shutil.ignore_patterns('out', '.naxus', 'documents', '*.js'))
    docs = out / 'text-editor/documents'
    docs.mkdir(exist_ok=True)
    for i in range(48):
        (docs / f'{i:02}.txt').write_text('京都\n大阪')
    cli = SDK / 'bin/naxus'
    for project, name in [('store-desktop', 'store-search'), ('text-editor', 'text-editor')]:
        folder = out / project
        run(cli, 'check', cwd=folder)
        for profile, release in [('debug', []), ('release', ['--release'])]:
            product = folder / 'out' / profile / name
            run(cli, 'build', *release, cwd=folder)
            original = product.read_bytes()
            check_desktop(product, folder)
            # Observe a separate copy, then restore the ordinary build through the CLI.
            run(cli, 'build', *release, '--link', out / 'observe.o', cwd=folder)
            assert 'SDKObservation' in run('/usr/bin/nm', product, cwd=folder)
            shutil.copy2(product, folder / profile)
            run(cli, 'build', *release, cwd=folder)
            assert original == product.read_bytes()
            if build_only:
                continue
            for kind in (['standard', 'custom'] if name == 'store-search' else ['custom']):
                env = environment(project, kind, False)
                print(name, profile, kind, run(out / 'launch', product, cwd=folder, env=env).strip())
                (docs / '00.txt').write_text('京都\n大阪')
                sample(out, project, profile, kind, False)

    # Neither the app name nor the entry directory selects the desktop archive.
    other = out / 'renamed'
    shutil.copytree(out / 'text-editor', other, ignore=shutil.ignore_patterns('out', '.naxus', 'debug', 'release'))
    (other / 'src').mkdir()
    for source in other.iterdir():
        if source.suffix in ('.nx', '.html', '.css'):
            source.rename(other / 'src' / source.name)
    manifest = other / 'naxus.toml'
    manifest.write_text(manifest.read_text().replace('text-editor', 'viewer').replace('main.nx', 'src/main.nx'))
    run(cli, 'build', cwd=other)
    check_desktop(other / 'out/debug/viewer', other)
    (other / 'src/main.nx').write_text('class App { run() { return 0.0; } }')
    run(cli, 'build', cwd=other)
    assert 'AppKit' not in run('/usr/bin/otool', '-L', other / 'out/debug/viewer', cwd=other)
    print('PASS renamed project and removal of desktop dependency')


def environment(project, kind, measure):
    env = os.environ.copy()
    for key in ['EXPECT_CUSTOM', 'EXPECT_MEMO', 'NX_UI_PAINT_STAGE', 'NX_MEASURE']:
        env.pop(key, None)
    if kind == 'custom':
        env.update(EXPECT_CUSTOM='1', NX_UI_PAINT_STAGE='4')
    if project == 'text-editor':
        env.update(EXPECT_MEMO='1')
    if measure:
        env.update(NX_MEASURE='1')
    return env


def sample(out, project, profile, kind, measure):
    folder = out / project
    env = environment(project, kind, measure)
    start = time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)
    log = run(folder / profile, cwd=folder, env=env)
    assert 'remaining owner=0 layout=0 graphics=0 directory=0' in log, log
    edits = [[int(n) / 1e6 for n in line.split()[1:]] for line in log.splitlines() if line.startswith('edit ')]
    assert len(edits) == 20
    if measure:
        ready, = [int(line.split()[1]) for line in log.splitlines() if line.startswith('ready ')]
        assert start < ready < time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)
        resize = [int(line.split()[1]) / 1e6 for line in log.splitlines() if line.startswith('resize ')]
        assert len(resize) == 10
        return [(ready - start) / 1e6, *map(statistics.median, zip(*edits)), statistics.median(resize)]
    print('PASS edits, close and release')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--measure', action='store_true')
    mode.add_argument('--build-only', action='store_true', help='verify builds without launching any GUI')
    args = parser.parse_args()
    out = args.out.resolve()
    if not args.measure:
        return prepare(out, args.build_only)
    cases = [('store-desktop', 'standard'), ('store-desktop', 'custom'), ('text-editor', 'custom')]
    results = {project + '-' + kind: [] for project, kind in cases}
    for i in range(11):
        for project, kind in cases[::1 if i % 2 else -1]:
            data = sample(out, project, 'release', kind, True)
            if i:
                results[project + '-' + kind].append(data)
    (out / 'samples.json').write_text(json.dumps(results, indent=2))
    for key, rows in results.items():
        print(key, 'ready / input / through flush / resize (ms)', *map(statistics.median, zip(*rows)))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Python assertions required')
    main()
