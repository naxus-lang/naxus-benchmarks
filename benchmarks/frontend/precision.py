"""Calibrate browser instrumentation only after a complete interaction gate."""
import argparse
import json
import statistics
import tempfile
from pathlib import Path

from startup import BASE,TARGETS,session,execute,save,sha,digest,gate
from interaction import FIX,fixture_hashes


def summarize(run):
    meta=run['meta']
    assert meta['visible']=='visible' and meta['deltas'] and not run['errors']
    samples,events=run['samples'],run['events']
    assert len(samples)==90
    frames=run['frames']
    deltas=[b-a for a,b in zip(frames,frames[1:]) if b>a]
    result=dict(clockMinMs=min(meta['deltas']),clockMedianMs=statistics.median(meta['deltas']),
                frames=len(deltas),frameMedianMs=statistics.median(deltas),
                firstInput=len(run['first']),fields=meta['fields'],isolated=meta['isolated'],
                rounded8=all(e['duration']%8==0 for e in events),groups={})
    used=set()
    for i,s in enumerate(samples,1):
        target=[x for x in s['raw'] if x['name']==s['target']]
        assert len(target)==1 and target[0]['trusted'] and s['value']==str(i),s
        raw=target[0]
        assert raw['stamp']<=raw['now']<=s['handlerEnd']<=s['dom']<=s['raf'],s
        if s['busy']:
            assert s['handlerEnd']-raw['now']>=31.9
        key=s['kind']+('-control' if s['busy'] else '-short')
        group=result['groups'].setdefault(key,dict(total=0,matched=0,withId=0,
            presented=0,painted=0,ambiguous=0,roundedBeforeEnd=0,anyEvent=0,dom=0))
        group['total']+=1
        group['dom']+=1
        # Keep click, keydown and input separate even if they share an interactionId.
        if any(e['name']==x['name'] and abs(e['startTime']-x['stamp'])<0.11
               for x in s['raw'] for e in events):
            group['anyEvent']+=1
        found=[(j,e) for j,e in enumerate(events)
               if e['name']==raw['name'] and abs(e['startTime']-raw['stamp'])<0.11]
        if not found:
            continue
        if len(found)!=1 or found[0][0] in used:
            group['ambiguous']+=1
            continue
        j,e=found[0]
        used.add(j)
        assert e['startTime']<=e['processingStart']<=e['processingEnd']
        group['matched']+=1
        group['withId']+=int(bool(e.get('interactionId')))
        group['roundedBeforeEnd']+=int(e['startTime']+e['duration']<e['processingEnd'])
        for field,counter in [('presentationTime','presented'),('paintTime','painted')]:
            if (e.get(field) or 0)>=e['processingEnd']:
                group[counter]+=1
    assert result['groups']['click-control']['matched']>0, 'positive control missing'
    return result


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path,help='completed interaction directory')
    r=parser.parse_args().directory.resolve()
    report=json.loads((r/'result.json').read_text())
    assert set(report['eligible'])==set(TARGETS)
    assert all(row['status']=='PASS' for t in TARGETS for row in report['targets'][t].values())
    assert fixture_hashes()==json.loads((r/'fixtures.json').read_text())
    gate(r)
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='precision-'))
    print(out,flush=True)
    summary=dict(driver=sha(FIX/'precision.js'),correctness=str(r),sha256=sha(r/'result.json'),browser=report['browser'],sessions=[])
    for seed in (0,5,13):
        cli=session(out)
        try:
            data=execute(out,cli,(FIX/'precision.js').read_text()+'\nreturn calibrate(page,'+str(seed)+');')
        finally:
            cli('close')
        save(out/f'raw-{seed}.json',data)
        assert data['browser']==report['browser']
        summary['sessions'].append(summarize(data))
        print('session',seed,'PASS',flush=True)
    save(out/'summary.json',summary)


if __name__=='__main__':
    main()
