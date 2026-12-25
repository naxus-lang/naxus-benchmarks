"""Build the same Naxus board with two SDKs and check native and fallback paths."""
import json
import os
from pathlib import Path
import sys

import browser_regression as browser
from interaction_board import board
import startup


def prepare(out, mode):
    paths = {}
    manifest = {}
    compiler = startup.NX
    original = os.environ["NAXUS_SDK"]
    try:
        for name, sdk in [('base', os.environ['NX_BASE_SDK']), ('product', startup.SDK)]:
            os.environ["NAXUS_SDK"] = str(Path(sdk).resolve())
            startup.NX = Path(sdk).resolve() / 'bin/naxus-compiler'
            release = board(out/name, 'naxus')
            for asset in ('index.html', 'main.mjs'):
                key = name+'/'+asset
                paths[key] = release/asset
                manifest[key] = browser.sha(paths[key])
    finally:
        startup.NX = compiler
        os.environ["NAXUS_SDK"] = original
    assert manifest["base/main.mjs"] != manifest["product/main.mjs"], "identical builds"
    browser.save(out/'manifest.json', manifest)
    js = (browser.HERE/'interaction/check.js').read_text()
    oracle = js[js.index('  function rows('):js.index('  try {')].replace(
        'function rows(', 'function oracle(document,window,')
    repeats = int(os.environ.get('NX_REVERSE_REPEATS', '3'))
    assert repeats > 0
    (out/'driver.js').write_text(f'const repeats={repeats};\n'+oracle+(browser.HERE/'reverse_compare.js').read_text())
    return paths


def summarize(out):
    from browser_gate import compare, stats

    records = [json.loads(line) for line in (out/'rows.jsonl').read_text().splitlines()]
    assert records[0]['phase']=='environment' and records[-1]['phase']=='done'
    assert not (out/'interruption.json').exists()
    assert all(r['phase'] in ('check','sample') for r in records[1:-1])
    native = records[0]['native']
    repeats = records[0].get('repeats', 3) if native else 1
    tick = round(records[0]['tick'], 4)
    assert tick > 0
    checks = [r for r in records if r['phase']=='check']
    assert len(checks)==(28 if native else 12)
    samples = [r for r in records if r['phase']=='sample']
    result = {}
    for forced in ([False, True] if native else [False]):
        for focus in (-1, 5000):
            key = ('forced' if forced else 'default') + '/' + str(focus)
            pair = {}
            for arm in ('base','product'):
                blocks = []
                for run in range(3):
                    rows = [r for r in samples if r['forced']==forced and r['focus']==focus
                            and r['run']==run and r['t']==arm]
                    assert [r['i'] for r in rows]==list(range(repeats))
                    assert all(r['n']==10000 and r['op']==6 and not r['blur'] for r in rows)
                    blocks.append([round(r['ms'], 3) for r in rows])
                pair[arm] = stats(blocks, tick)
            pair['status'] = compare(pair['base'], pair['product'], tick)
            result[key] = pair
            print(key, pair['base']['p50'], pair['product']['p50'], pair['status'])
    assert len(samples)==(24*repeats if native else 12)
    browser.save(out/'reverse.json', result)
    return result


if __name__ == '__main__':
    assert __debug__
    summarize(browser.main(sys.argv[1], 'reverse', prepare=prepare))
