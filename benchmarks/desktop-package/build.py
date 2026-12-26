"""Create two local arm64 application bundles and installable test archives."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import runpy
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
dock = runpy.run_path(str(HERE.parent / 'desktop-dock/build.py'))
out, sdk = dock['OUT'], dock['SDK']
run, replace = dock['run'], dock['specialize']
APP = 'Naxus Memo.app'
EXE = 'NaxusMemo'
ID = 'dev.naxuslang.local.memo'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    dock['prepare']()
    (out / 'manual').mkdir()
    dock['folder']['samples']()  # Always generate new fixtures. Never take a user's working files.
    for name in ('package.h', 'package.m'):
        shutil.copyfile(HERE / name, out / name)
    replace('bridge.m', '#import "dock.h"', '#import "package.h"')
    replace('bridge.m', 'NXNote *note = [NXDockNote new];\n    [note start:YES];',
            'NXNote *note = makePackagedNote();')
    for file, header in [('host.m', 'dock.h'), ('folder.m', 'folder.h')]:
        replace(file, f'#import "{header}"', '#import "package.h"')
        replace(file, '[NSURL fileURLWithPath:@"documents" isDirectory:YES].absoluteURL', 'memoDocuments()')
    replace('folder.m', 'labelWithString:@"試験文書"', 'labelWithString:memoHeading()')
    os.environ['CLANG_MODULE_CACHE_PATH'] = str(out / 'modules')
    os.environ['TMPDIR'] = str(out / 'tmp')
    (out / 'tmp').mkdir()
    with (out / 'environment.txt').open('w') as log:
        run('shasum', '-a', '256', '--quiet', '-c', 'SHA256SUMS', cwd=sdk, stdout=log)
        run('shasum', '-a', '256', 'bin/naxus-compiler', 'lib/libnaxus_host.a', 'lib/libnaxus_core.a',
            cwd=sdk, stdout=log)
        run(sdk / 'bin/naxus', '--version', stdout=log)
        run('sw_vers', stdout=log)
        run('xcrun', 'clang', '--version', stdout=log)
        run('xcrun', '--show-sdk-version', stdout=log)
        for root in (HERE.parents[1], HERE.parents[2] / 'naxus'):
            run('git', 'rev-parse', 'HEAD', cwd=root, stdout=log)
    run(sdk / 'bin/naxus', 'check')


def make_icon():
    folder = out / 'Memo.iconset'
    folder.mkdir()
    run('xcrun', 'clang', '-Wall', '-Wextra', '-Werror', HERE / 'icon.c', '-framework', 'CoreGraphics',
        '-framework', 'CoreFoundation', '-framework', 'ImageIO', '-o', 'icon')
    for points in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ''), (2, '@2x')):
            run(out / 'icon', str(points * scale), folder / f'icon_{points}x{points}{suffix}.png')
    run('iconutil', '-c', 'icns', folder)


def compile_app(revision):
    target = out / f'build-{revision}'
    target.mkdir()
    inputs = sorted(p for p in out.iterdir() if p.suffix in ('.nx', '.toml', '.h', '.m')
                    and p.name != 'exercise.m')
    for src in inputs:
        shutil.copyfile(src, target / src.name)
    units = [p.stem for p in inputs if p.suffix == '.m']
    run('xcrun', 'clang', '-arch', 'arm64', '-mmacosx-version-min=14', '-O2',
        '-fobjc-arc', '-fmodules', '-Wall', '-Wextra', '-Werror', '-I', sdk / 'runtime',
        f'-DNX_MEMO_REVISION={revision}', '-c', *(name + '.m' for name in units), cwd=target)
    links = [part for name in units for part in ('--link', name + '.o')]
    run(sdk / 'bin/naxus', 'build', '--release', *links, cwd=target)
    binary = target / 'out/release/desktop-dock'
    if subprocess.check_output(['lipo', '-archs', binary], text=True).strip() != 'arm64':
        raise ValueError('Expected arm64')
    commands = subprocess.check_output(['otool', '-l', binary], text=True)
    minimum = re.search(r'\bminos\s+([0-9.]+)', commands)
    if not minimum or 'LC_RPATH' in commands:
        raise ValueError('Unexpected platform or run path')
    linked = subprocess.check_output(['otool', '-L', binary], text=True).splitlines()[1:]
    libs = [line.strip().split(' (')[0] for line in linked]
    if not libs or not all(lib.startswith(('/System/Library/', '/usr/lib/')) for lib in libs):
        raise ValueError('Unexpected runtime dependency')
    if any(marker in binary.read_bytes() for marker in
           (b'/Users/', b'/.worktrees/', b'/private/tmp/', b'DockTrial', b'NXFolderTrial')):
        raise ValueError('Unexpected build path or test driver in executable')
    return binary, dict(minimum=minimum.group(1), linked=libs,
                        sources={p.name: sha(p) for p in inputs})


def bundle(revision, dist):
    binary, audit = compile_app(revision)
    app = out / f'image-{revision}' / APP
    contents = app / 'Contents'
    executable = contents / 'MacOS' / EXE
    executable.parent.mkdir(parents=True)
    shutil.copyfile(binary, executable)
    executable.chmod(0o755)
    samples = contents / 'Resources/Samples'
    shutil.copytree(out / 'manual/documents', samples)
    shutil.copyfile(out / 'Memo.icns', contents / 'Resources/Memo.icns')
    if len(list(samples.glob('*.txt'))) != 48:
        raise ValueError('Incomplete sample set')
    info = dict(CFBundleIdentifier=ID, CFBundleName='Naxus Memo', CFBundleDisplayName='Naxus Memo',
                CFBundleIconFile='Memo.icns', CFBundleDevelopmentRegion='ja', CFBundleExecutable=EXE, CFBundlePackageType='APPL',
                CFBundleInfoDictionaryVersion='6.0', CFBundleVersion=str(revision),
                CFBundleShortVersionString=f'0.0.{revision}', LSMinimumSystemVersion=audit['minimum'],
                NSHighResolutionCapable=True, NSPrincipalClass='NSApplication')
    plist = contents / 'Info.plist'
    plist.write_bytes(plistlib.dumps(info))
    run('plutil', '-lint', plist)
    run('codesign', '--force', '--sign', '-', '--timestamp=none', app)
    run('codesign', '--verify', '--strict', app)
    report = subprocess.check_output(['codesign', '-dvv', app], stderr=subprocess.STDOUT, text=True)
    if 'Signature=adhoc' not in report or 'Identifier=' + ID not in report:
        raise ValueError('Unexpected signature')
    archive = dist / f'Naxus-Memo-local-{revision}-arm64.zip'
    run('ditto', '-c', '-k', '--norsrc', '--noextattr', '--noacl', '--keepParent', app, archive)
    audit['packaging'] = {name: sha(HERE / name) for name in ('build.py', 'icon.c', 'check.py')}
    audit.update(build=revision, archive=archive.name, sha256=sha(archive),
                 executable=sha(executable), signature='adhoc',
                 members={str(p.relative_to(app)): sha(p) for p in sorted(app.rglob('*')) if p.is_file()})
    return audit


if __name__ == '__main__':
    prepare()
    make_icon()
    dist = out / 'dist'
    dist.mkdir()
    versions = [bundle(n, dist) for n in (1, 2)]
    (out / 'inventory.json').write_text(json.dumps(versions, ensure_ascii=False, indent=2) + '\n')
    with (dist / 'SHA256SUMS').open('w') as log:
        for item in versions:
            print(item['sha256'], '  ', item['archive'], sep='', file=log)
            print(item['archive'], 'minimum macOS', item['minimum'], 'system links', len(item['linked']))
