"""Screen a trusted-input diagnostic separately from the common DOM baseline."""
import csv
import sys
from pathlib import Path

from browser_gate import summarize
from browser_trusted import BASE,read,sha,save,ORDER,report


def screen(before,after,trace):
    name='tracePresentation' if trace else 'normalDOM'
    if not before[name] or not after[name]:return 'MISSING'
    if before['samples']!=after['samples']:return 'INCOMPARABLE'
    if trace and any(x['samples']!=x['matched'] for x in (before,after)):return 'MISSING'
    if float(after[name])>float(before[name]):return 'RECHECK'
    return 'INSUFFICIENT'


def load_probe(r):
    origin=read(r/'origin.json')
    assert origin['driver']==sha(r/'source.js')
    parent=summarize(BASE/origin['parent'])
    # The trusted run has a separate clock. Only correctness and fixture
    # identity are inherited from its parent, not the page-click timings.
    assert all(parent['checks'].values()) and parent['manifest']==origin['manifest']
    assert not (r/'interruption.json').exists()
    assert parent['browser']==origin['browser']
    assert not origin['trace'] or origin['browser']=='chrome'
    versions=set()
    for t in ORDER:
        x=read(r/(t+'.json'))
        versions.add(x['version'])
        assert len(x['results'])==2
        for item in x['results']:
            assert item['t']==t and len(item['rows'])==4*item['warm']
            assert bool(item['log'])==origin['trace']
    assert len(versions)==1
    report(r)
    with (r/'summary.csv').open() as f:
        groups={(x['target'],x['case']):x for x in csv.DictReader(f)}
    assert len(groups)==49
    return (origin['browser'],origin['driver'],origin['trace'],versions.pop(),parent['machine']),groups


if __name__=='__main__':
    assert __debug__ and len(sys.argv)==3
    a,b=[BASE/name for name in sys.argv[1:]]
    assert a.resolve()!=b.resolve()
    ka,first=load_probe(a)
    kb,second=load_probe(b)
    if ka!=kb or first.keys()!=second.keys():raise ValueError('different instrument, browser, environment or coverage')
    decisions={'/'.join(k):screen(v,second[k],ka[2]) for k,v in first.items()}
    save(b/'probe-comparison.json',dict(baseline=a.name,verdicts=decisions))
    sys.exit(int(any(v!='INSUFFICIENT' for v in decisions.values())))
