"""Validate matched runs; all time differences are within one operation."""
import csv
import sys
from pathlib import Path
from collections import Counter,defaultdict

from single import read,save,sha,ORDER
from single_report import distributions
from single_presentation import pair

KINDS=('clean','dirty')
DIRECTIONS=('T01','T02')


def expected_deliveries():
    # Every view receives the current theme at mount, then a change.
    return [str(1000+10*owner+value) for owner in range(1,22)
            for value in ((1,2) if owner%2 else (2,1))]


def check_lifetime(data):
    assert set(data)=={kind+'/'+t for kind in ('probe',*KINDS) for t in ORDER}
    for k,v in data.items():
        assert v['deliveries']==(expected_deliveries() if k.startswith('probe/') else [])
        assert len(v['steps'])==42 and [e[3] for e in v['rows']]==['T01','T02']*10
        assert [e[4] for e in v['rows']]==['light','dark']*10


def rows(folder,mode):
    meta=read(folder/'complete.json')
    assert meta['mode']==mode and meta['driver']==sha(folder/'source.js')
    assert sha(folder/'manifest.json')==meta['manifest']
    assert len(meta['plans'])==42
    proof=Path(meta['input'])
    assert read(proof/'passed.json')['checks']==sha(proof/'checks.json')
    check_lifetime(read(proof/'checks.json'))
    for plan in meta['plans']:
        run,t,kind=plan['run'],plan['target'],plan['kind']
        filename=f'{run}-{kind}-{t}.json'
        assert sha(folder/filename)==meta['files'][filename]
        entry=read(folder/filename)
        assert entry['target']==t and entry['run']==run and entry['kind']==kind
        assert entry['browser']==meta['browser'] and not entry['deliveries']
        assert entry['warm']==2*meta['warm']
        measured=entry['rows'][entry['warm']:]
        assert len(measured)==2*meta['count']
        assert [e[3] for e in measured]==list(DIRECTIONS)*meta['count']
        assert bool(entry['log'])==(mode=='trace')
        matches=pair(entry) if mode=='trace' else [('normal',{})]*len(measured)
        for i,((start,capture,dom,direction,theme),(status,link)) in enumerate(zip(measured,matches)):
            assert start<=capture<=dom and theme==('dark' if run%2 else 'light')
            yield dict(session=run,target=t,kind=kind,direction=direction,theme=theme,
                       cycle=i//2+1,status=status,dom=dom-start,capture=capture-start,
                       afterCapture=dom-capture,**link)


def summarize(data,mode):
    grouped=defaultdict(list)
    for d in data:
        grouped[d['target'],d['kind'],d['direction']].append(d)
    assert set(grouped)=={(t,k,i) for t in ORDER for k in KINDS for i in DIRECTIONS}
    for (target,kind,direction),samples in grouped.items():
        assert Counter(d['session'] for d in samples)=={i:(100 if mode=='normal' else 34) for i in range(3)}
        metrics=['dom','capture','afterCapture'] if mode=='normal' else [
            'presentation','afterDOM','inputDelay','processing','afterProcessing']
        matched=[d for d in samples if d['status'] in ('normal','ok')]
        for metric in metrics:
            pooled=distributions([d[metric] for d in matched])
            sessions={f'run{i+1}':distributions([d[metric] for d in matched if d['session']==i])['p50']
                      for i in range(3)}
            edges={}
            if mode=='normal':
                for name,selector in [('first10',lambda c:c<=10),('last10',lambda c:c>90)]:
                    edges[name]=distributions([d[metric] for d in matched if selector(d['cycle'])])['p50']
            yield dict(target=target,kind=kind,direction=direction,metric=metric,
                       n=len(samples),matched=len(matched),**pooled,**sessions,**edges)


def report(folder,mode):
    data=list(rows(folder,mode))
    table=list(summarize(data,mode))
    save(folder/'observations.json',data)
    with (folder/'summary.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(mode,len(data),Counter(d['status'] for d in data))
    for kind in KINDS:
        for direction in DIRECTIONS:
            print(kind,direction,[(d['target'],d['p50'],d['p95'],d['matched']) for d in table
              if d['metric'] in ('dom','presentation') and d['kind']==kind and d['direction']==direction])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Python assertions required')
    for folder in map(Path,sys.argv[1:]):
        report(folder,read(folder/'complete.json')['mode'])
