"""Prepare examples and run the independent Desktop CLI with their scenarios."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CLI = HERE.parents[1] / 'tools/desktop-test/desktop_test.py'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ime', action='store_true', help='run the foreground Japanese IME scenario only')
    parser.add_argument('--release', action='store_true')
    args = parser.parse_args()
    out = Path(tempfile.mkdtemp(prefix='desktop-scenarios-')).resolve()
    print(out, flush=True)
    flags = ['--release'] if args.release else []
    if args.ime:
        flags.append('--ime')

    def test(name, project, script, stage):
        log = out / (name + '.jsonl')
        with log.open('w') as stream:
            status = subprocess.run([sys.executable, '-B', CLI, project, script, *flags],
                                    env=dict(os.environ, NX_UI_PAINT_STAGE=str(stage)),
                                    stdout=stream, timeout=90)
        records = [json.loads(line) for line in log.read_text().splitlines()]
        if status.returncode or not records or records[-1] != {'event': 'closed', 'ok': True}:
            raise SystemExit(f'FAIL {name} {records[-1:]} {log}')
        checks = [r for r in records if r.get('command') in ('wait', 'assert', 'quit')]
        # Compare observed checkpoints, excluding asynchronous work between steps.
        print('PASS', name, len(records) - 2, 'steps', flush=True)
        return [(r['id'], r['result']['actions']) for r in checks]

    native, _ = runpy.run_path(str(HERE.parent / 'desktop-state/run.py'))['example'](out)
    scenario = HERE / ('ime.jsonl' if args.ime else 'search.jsonl')
    def compare(project, script, prefix=''):
        results = {}
        for stage, name in [(3, 'standard'), (4, 'custom')]:
            try:
                results[name] = test(prefix + name, project, script, stage)
            except SystemExit as error:
                print(error, file=sys.stderr)
        if len(results) != 2 or results['standard'] != results['custom']:
            raise SystemExit(f'Incomplete or different Action counts: {results}')

    compare(native, scenario)
    if not args.ime:
        focus = HERE.parent / 'desktop-focus'
        folder = out / 'two-fields'
        folder.mkdir()
        native, _ = runpy.run_path(str(focus / 'run.py'))['example'](folder)
        compare(native, focus / 'focus.jsonl', 'focus-')


if __name__ == '__main__':
    main()
