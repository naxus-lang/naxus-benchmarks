"""Opt-in Apple Japanese IME test on fresh copies, never on the sample's files."""
from run import COMPILER, HERE, SDK, run
from pathlib import Path
import shutil
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("out", type=Path)
parser.add_argument("--build-only", action="store_true", help="link probes without sending any input")
args = parser.parse_args()
out = args.out.resolve()
out.mkdir(parents=True)
failed = False
for mode, flags in [('debug', []), ('release', ['--release'])]:
    folder = out / mode
    shutil.copytree(COMPILER / 'examples/text-editor', folder,
                    ignore=shutil.ignore_patterns('out', '.naxus', 'documents'))
    (folder / 'documents').mkdir()
    run('/usr/bin/clang', '-Wall', '-Wextra', '-Werror', '-fmodules', '-fobjc-arc',
        '-c', HERE / 'ime.m', '-o', 'ime.o', cwd=folder)
    run(SDK / 'bin/naxus', 'build', *flags, '--link', 'ime.o', cwd=folder)
    if args.build_only:
        continue
    try:
        log = run(folder / 'out' / mode / 'text-editor', cwd=folder)
    except RuntimeError as error:
        print(mode, error, flush=True)
        failed = True
        continue
    print(mode, log, flush=True)
    if 'PASS real open' not in log or 'PASS SDK document IME' not in log:
        raise RuntimeError('incomplete input sequence')
if failed:
    raise SystemExit(1)
