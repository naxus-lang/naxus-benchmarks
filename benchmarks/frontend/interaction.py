"""M26.4.3 correctness gate. Run before instrument calibration."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from startup import BASE, HERE, TARGETS, FRAMEWORKS, SDK, init, verify, gate, sha, save, digest
from interaction_app import fixture
from interaction_hosts import hosts,FIX
from interaction_board import boards
from interaction_check import check

APPS=('A02','A03','A04')


def common():
    p=subprocess.run([sys.executable,'-B',str(HERE/'run.py'),'--sdk',str(SDK)],
                     cwd=HERE,capture_output=True,text=True)
    if p.returncode:
        raise RuntimeError(p.stdout+p.stderr)
    path=Path(p.stdout.splitlines()[0])
    data=json.loads(path.read_text())
    assert len(data['eligible'])==6
    return path,data


def fixture_hashes():
    return {k:v for k,v in digest(FIX).items() if k!='precision.js'}


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    BASE.mkdir(parents=True,exist_ok=True)
    r=Path(tempfile.mkdtemp(dir=BASE,prefix='interaction-'))
    print(r,flush=True)
    save(r/'fixtures.json',fixture_hashes())
    path,data=common()
    print(path,flush=True)
    init(r,apps=APPS,fixture=fixture)
    transitions=check(r,{t:r/'public/A04'/t for t in TARGETS},'transition')
    updates=check(r,boards(r),'board')
    extra=hosts(r)
    verify(r,apps=APPS)
    gate(r)
    checks=json.loads((r/'checks.json').read_text())
    results={}
    for t in TARGETS:
        cases={case:checks[a+'/'+t+'/'+case] for a,case in (
            ('A02','S01'),('A02','S02'),('A04','S03'),('A03','S04'))}
        for case in ('S05','S06'):
            cases[case]=extra[t+'/'+case] if t in FRAMEWORKS else data['targets'][t]['cases'][case]
        assert sum(len(row['steps']) for row in cases.values())==89
        results[t]={**cases,'integratedForm':checks['A04/'+t+'/S04'],
                    'board':updates[t],'transition':transitions[t]}
    rows=[row for result in results.values() for row in result.values()]
    versions={row['browser'] for row in rows}
    assert len(versions)==1 and all(row['status']=='PASS' for row in rows)
    assert fixture_hashes()==json.loads((r/'fixtures.json').read_text())
    save(r/'result.json',dict(browser=versions.pop(),common=str(path),commonHash=sha(path),
        targets=results,steps=sum(len(row['steps']) for row in rows),eligible=list(TARGETS)))
    print(r/'result.json',flush=True)


if __name__=='__main__':
    main()
