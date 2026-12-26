"""Build the standard or custom editor in a new directory, leaving the single-window examples intact."""
from pathlib import Path
import os
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
folder = runpy.run_path(str(HERE.parent / 'desktop-folder/build.py'))
OUT, SDK = folder['OUT'], folder['SDK']
run, specialize = folder['run'], folder['specialize']
CUSTOM = sys.argv[2:] == ['--custom']


def prepare():
    folder['prepare']()
    specialize('naxus.toml', '"desktop-folder"', '"desktop-dock"')
    specialize('bridge.m', '#import "folder.h"', '#import "dock.h"')
    specialize('bridge.m', '[NXFolderNote new]', '[NXDockNote new]')
    specialize('host.m', '#import "note.h"', '#import "dock.h"')
    specialize('host.m', 'NSView *root = _window.contentView;',
               'NSView *root = [[NXEditorPane alloc] initWithFrame:_window.contentView.bounds];\n'
               '  _window.contentView = root;')
    # An open or save can complete with the editor in the other window.
    specialize('host.m', '[_window makeFirstResponder:_editor];\n  [self show:command',
               '[_editor.window makeFirstResponder:_editor];\n  [self show:command')
    if CUSTOM:
        shutil.copyfile(HERE / 'custom.m', OUT / 'custom.m')
    for name in ('dock.m', 'dock.h', 'exercise.m'):
        shutil.copyfile(HERE / name, OUT / name)


def build():
    os.environ['CLANG_MODULE_CACHE_PATH'] = str(OUT / 'modules')
    os.environ['TMPDIR'] = str(OUT / 'tmp')
    (OUT / 'tmp').mkdir()
    with (OUT / 'sdk.txt').open('w') as log:
        run('shasum', '-a', '256', '--quiet', '-c', 'SHA256SUMS', cwd=SDK, stdout=log)
        run('shasum', '-a', '256', 'bin/naxus-compiler', cwd=SDK, stdout=log)
        run(SDK / 'bin/naxus', '--version', stdout=log)
        run('sw_vers', stdout=log)
        run('xcrun', 'clang', '--version', stdout=log)
    run(SDK / 'bin/naxus', 'check')
    sources = sorted(p for p in OUT.iterdir() if p.suffix in ('.m', '.h', '.nx', '.toml'))
    results = []
    for mode in ('manual', 'debug', 'release'):
        dest = OUT / mode
        dest.mkdir()
        for p in sources:
            shutil.copyfile(p, dest / p.name)
        units = [p.stem for p in sources if p.suffix == '.m' and
                 (mode != 'manual' or p.stem != 'exercise')]
        run('xcrun', 'clang', '-mmacosx-version-min=14', '-Wall', '-Wextra', '-Werror',
            '-fobjc-arc', '-fmodules', '-I', SDK / 'runtime', '-O0' if mode == 'debug' else '-O2',
            *(['-DNX_NOTE_CUSTOM'] if CUSTOM else []),
            *([] if mode == 'manual' else ['-DNX_NOTE_TEST']), '-c',
            *(name + '.m' for name in units), cwd=dest)
        links = [part for name in units for part in ('--link', name + '.o')]
        if CUSTOM:
            suffix = '_debug' if mode == 'debug' else ''
            links.extend(['--link', SDK / f'lib/libnaxus_desktop{suffix}.a'])
        run(SDK / 'bin/naxus', 'build', *([] if mode == 'debug' else ['--release']), *links, cwd=dest)
        results.append(dest / 'out' / ('debug' if mode == 'debug' else 'release') / 'desktop-dock')
    with (OUT / 'links.txt').open('w') as log:
        run('otool', '-L', results[0], stdout=log)
    with (OUT / 'build.sha256').open('w') as log:
        run('shasum', '-a', '256', *(p.relative_to(OUT) for p in sources + results), stdout=log)


if __name__ == '__main__':
    if len(sys.argv) > 2 and not CUSTOM:
        raise SystemExit('Usage: build.py DEST [--custom]')
    prepare()
    build()
    folder['samples']()
