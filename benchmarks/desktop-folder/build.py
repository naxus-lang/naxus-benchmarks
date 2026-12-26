"""Build the folder example from isolated copies of the approved comparisons."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SDK = Path(os.environ['NAXUS_SDK'])
OUT = Path(sys.argv[1]).resolve()


def run(*argv, cwd=OUT, **options):
    subprocess.run(argv, cwd=cwd, check=True, **options)


def specialize(file, before, after):
    path = OUT / file
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f'Check {file} against the original comparison')
    path.write_text(source.replace(before, after))


def prepare():
    OUT.mkdir(parents=True, exist_ok=False)
    for name, files in [
        ('desktop-files', 'main.nx note-ffi.nx transfer.nx naxus.toml bridge.m note.h host.m'),
        ('desktop-graphics', 'scene.h surface.h surface.m'),
        ('desktop-layout', 'rows.h rows.m'),
        ('desktop-folder', 'folder.h folder.m directory.h directory.m exercise.m'),
    ]:
        for file in files.split():
            shutil.copyfile(HERE.parent / name / file, OUT / file)
    specialize('naxus.toml', '"desktop-files"', '"desktop-folder"')
    specialize('bridge.m', '#import "note.h"', '#import "folder.h"')
    specialize('bridge.m', '[NXNote new]', '[NXFolderNote new]')
    # Keep the layout example's E renderer. Key each visible band by its
    # own file name instead of a common timetable prefix.
    specialize('rows.h', 'NSString *prefix;', 'NSArray<NSString *> *names;')
    specialize('rows.m', 'NSString *oldPrefix;', 'NSArray<NSString *> *oldNames;')
    # Use the same clipped pixel interval for allocation, row selection and blits.
    specialize('rows.m', '#import "rows.h"', '#import "folder.h"')
    specialize('rows.m', """  NSRect r = self.visibleRect;
  if (NSIsEmptyRect(r))
    return;
  int s = MAX(1, self.window.backingScaleFactor);
  int y = floor(NSMinY(r) * s), bottom = ceil(NSMaxY(r) * s);""",
               """  NSRect r = self.visibleRect;
  int s = MAX(1, self.window.backingScaleFactor);
  int y, bottom;
  if (!fileRowPixels(r, self.count, s, &y, &bottom)) {
    _first = _end = _built = 0;
    _updates = @[];
    viewport.layer.contents = nil;
    return;
  }""")
    specialize('rows.m', '[NSString stringWithFormat:@"%07ld    %@", i + 1, self.prefix]',
               'self.names[i]')
    specialize('rows.m', '!self.prefix', '!self.names')
    specialize('rows.m', '![oldPrefix isEqual:self.prefix]',
               'i >= (NSInteger)oldNames.count || ![oldNames[i] isEqual:self.names[i]]')
    specialize('rows.m', 'oldPrefix = self.prefix;', 'oldNames = self.names;')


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
    sdk_path = subprocess.check_output(['xcrun', '--show-sdk-path'], text=True).strip()
    files = sorted(p for p in OUT.iterdir() if p.suffix in ('.m', '.h', '.nx', '.toml'))
    results = []
    for mode in ['manual', 'debug', 'release']:
        dest = OUT / mode
        dest.mkdir()
        for path in files:
            shutil.copyfile(path, dest / path.name)
        objects = ['host', 'bridge', 'folder', 'directory', 'rows', 'surface']
        flags = []
        if mode != 'manual':
            objects.append('exercise')
            flags.append('-DNX_NOTE_TEST')
        run('xcrun', 'clang', '-isysroot', sdk_path, '-mmacosx-version-min=14',
            '-Wall', '-Wextra', '-Werror', '-fobjc-arc', '-fmodules', '-I', SDK / 'runtime',
            '-O0' if mode == 'debug' else '-O2', *flags, '-c', *(s + '.m' for s in objects), cwd=dest)
        links = [arg for name in objects for arg in ('--link', name + '.o')]
        run(SDK / 'bin/naxus', 'build', *([] if mode == 'debug' else ['--release']), *links, cwd=dest)
        results.append(dest / 'out' / ('debug' if mode == 'debug' else 'release') / 'desktop-folder')
    with (OUT / 'links.txt').open('w') as log:
        run('otool', '-L', results[0], stdout=log)
    with (OUT / 'build.sha256').open('w') as log:
        for path in files + results:
            print(hashlib.sha256(path.read_bytes()).hexdigest(), '  ', path.relative_to(OUT), sep='', file=log)


def samples():
    docs = OUT / 'manual/documents'
    docs.mkdir()
    cities = ['京都', '大阪', '神戸', '奈良', '金沢', '仙台']
    for i in range(48):
        city = cities[i % len(cities)]
        title = f'{i+1:02} {city}の旅'
        lines = [title, '', f'{city}で途中下車。駅前から街を歩きます。', '']
        for n in range(1, 31):
            lines += [f'{n} 日目　{city}の散歩', '朝は駅前を出発。午後は川沿いを散策します。', '']
        (docs / (title + '.txt')).write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    prepare()
    build()
    samples()
