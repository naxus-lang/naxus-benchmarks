"""Summarize verified single-update runs. Never impute missing browser events."""
import csv
import math
import statistics
import sys
from pathlib import Path

from single import CASES, ORDER, read, save, sha


def percentile(values,p):
    if not values:
        return None
    if p==50:
        return statistics.median(values)
    return sorted(values)[math.ceil(len(values)*p/100)-1]


def distributions(values):
    return {f'p{p}':round(percentile(values,p),3) if values else None for p in (50,75,90,95,100)}


def summary(rows):
    matches=[e for _,_,_,e,_ in rows if e is not None]
    assert all(s<=c<=d and n==int(e is not None) for s,c,d,e,n in rows)
    assert all(start<=begin<=end for start,begin,end,_,_ in matches)
    return dict(n=len(rows),matched=len(matches),
                dom=distributions([d-s for s,_,d,_,_ in rows]),
                capture=distributions([c-s for s,c,_,_,_ in rows]),
                afterCapture=distributions([d-c for _,c,d,_,_ in rows]),
                browserDelay=distributions([begin-start for start,begin,_,_,_ in matches]),
                browserProcessing=distributions([end-begin for _,begin,end,_,_ in matches]))


def load_groups(r,mode):
    meta=read(r/'complete.json')
    assert meta['mode']==mode and meta['driver']==sha(r/'source.js')
    assert meta['gate']==sha(Path(meta['input'])/'result.json')
    assert len(meta['plans'])==len(CASES)*meta['rounds']
    for j,plans in enumerate(meta['plans']):
        run,index=divmod(j,len(CASES))
        key=CASES[index]
        group=read(r/f'{run}-{key}.json')
        assert [entry['target'] for entry in group]==[p['target'] for p in plans]
        assert len(group)==len(ORDER) and {entry['target'] for entry in group}==set(ORDER)
        for entry in group:
            assert entry['id']==key and entry['warm']==meta['warm']
            assert len(entry['rows'])==meta['count']+meta['warm']
            entry['samples']=entry['rows'][meta['warm']:]
            yield run,key,entry


def normal(r):
    groups={}
    for run,key,entry in load_groups(r,'normal'):
        target=entry['target']
        samples=entry['samples']
        assert entry['log'] is None
        groups.setdefault((key,target),[]).append(samples)
        if key in ('I04','I05'):
            groups.setdefault((key+'-insert',target),[]).append(samples[::2])
            groups.setdefault((key+'-backspace',target),[]).append(samples[1::2])
    out={}
    with (r/'summary.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['case','target','n','matched','metric','p50','p75','p90','p95','max','session1','session2','session3'])
        for key,t in sorted(groups):
            blocks=groups[key,t]
            assert len(blocks)==3 and len(set(map(len,blocks)))==1
            pooled=summary(sum(blocks,[]))
            sessions=[summary(b) for b in blocks]
            out.setdefault(key,{})[t]=dict(pooled=pooled,sessions=sessions)
            for metric,value in pooled.items():
                if isinstance(value,dict):
                    writer.writerow([key,t,pooled['n'],pooled['matched'],metric,*value.values(),
                                     *(s[metric]['p50'] for s in sessions)])
    save(r/'summary.json',out)
    for key in CASES:
        print(key,[(t,out[key][t]['pooled']['dom']['p50'],out[key][t]['pooled']['dom']['p95']) for t in ORDER])


if __name__=='__main__':
    normal(Path(sys.argv[1]))
