"""Aggregate per-event wall intervals and paired within-process heap changes."""
import csv
import sys
from collections import defaultdict
from statistics import median

from lists import BASE, ORDER, read, save
from single_presentation import pair

KINDS=('UpdateLayoutTree','Layout','PrePaint','Paint','Layerize','RasterTask')


def union(events,start,end):
    total=0
    for e in sorted(events,key=lambda e:e['ts']):
        a=max(start,e['ts'])
        b=min(end,e['ts']+e['dur'])
        if b>a:
            total+=b-a
            start=b
    return total/1000


def detail(row):
    events=row['log']['events']
    marks={e['name']:e for e in events if e['name'].startswith('nx-dom-')}
    for sample,(status,d) in zip(row['rows'][row['warm']:],pair(row)):
        assert not sample[4]
        data=dict(t=row['target'],run=row['run'],op=sample[3],status=status,**d)
        if status=='ok':
            mark=marks['nx-dom-'+str(d['index'])]
            a,b,c=d['beginUs'],d['domMarkUs'],d['endUs']
            data['toDOM']=(b-a)/1000
            grouped=defaultdict(list)
            for e in events:
                k=e['name']
                if k not in KINDS or e['pid']!=mark['pid'] or e['ph']!='X':
                    continue
                if e['tid']!=mark['tid'] and k!='RasterTask':
                    continue
                if e['ts']<c and e['ts']+e['dur']>a:
                    grouped[k].append(e)
            for k in KINDS:
                data[k]=union(grouped[k],b,c)
                data['early'+k]=union(grouped[k],a,b)
            data['elements']=sum(e['args'].get('elementCount',0) for e in grouped['UpdateLayoutTree'] if e['ts']>=b)
            data['dirty']=sum(e['args']['beginData']['dirtyObjects'] for e in grouped['Layout'] if e['ts']>=b)
            data['main']=union([e for k in KINDS[:-1] for e in grouped[k]],b,c)
        yield data


def reclaim(row):
    start=row['samples'][0]
    for end in row['samples']:
        assert end['dom']['documents']>=1
        last=row.get('cleared') if end['n']==100 else None
        yield dict(t=row['t'],run=row['run'],n=end['n'],
                   **{k:v-start['dom'][k] for k,v in end['dom'].items()},
                   **{k:(v-start['heap'][k])/1024 for k,v in end['heap'].items()},
                   delta=((last or end)['heap']['usedSize']-start['heap']['usedSize'])/1024,
                   **dict(zip(('ul','search','form','textarea'),[p[1] for p in end['live']])))


def shrink(r):
    with (r/'summary.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['target','step','size','live','nodes','listeners','heapDeltaKiB'])
        for t in ORDER:
            runs=[read(r/f'{run}-{t}.json')['samples'] for run in range(3)]
            for i,n in enumerate([6,10000,6,6,10000,6,6]):
                assert all(s[i]['n']==n for s in runs)
                writer.writerow([t,i,n,median(s[i]['live'] for s in runs),
                    median(s[i]['dom']['nodes']-s[0]['dom']['nodes'] for s in runs),
                    median(s[i]['dom']['jsEventListeners']-s[0]['dom']['jsEventListeners'] for s in runs),
                    round(median((s[i]['heap']['usedSize']-s[0]['heap']['usedSize'])/1024 for s in runs),2)])


def debug(r):
    from math import ceil
    with (r/'summary.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['mode','metric','n','p50','p95','run1','run2','run3'])
        for mode in ('plain','debug','commands'):
            d=[read(r/f'{run}-{mode}.json') for run in range(3)]
            assert all(row['attached']==(mode!='plain') for row in d)
            def emit(label,runs):
                samples=sorted(sum(runs,[]))
                writer.writerow([mode,label,len(samples),median(samples),samples[ceil(.95*len(samples))-1],*map(median,runs)])
            for edit in [True,False]:
                emit('edit' if edit else 'list',[[us/1000 for direction,trusted,us in row['rows'][20:] if direction==edit] for row in d])
            if mode=='commands':
                for i,cmd in enumerate(['click','components','stores','componentHistory']):
                    emit(cmd,[[v[i] for v in row['cliMs'][20:]] for row in d])
                emit('inspect',[[sum(v[1:]) for v in row['cliMs'][20:]] for row in d])


def main(r):
    if (r/'probe.js').exists():
        return debug(r)
    if read(r/'origin.json')['mode']=='idle':
        with (r/'summary.csv').open('w',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(['target','time','live','nodes','listeners','heapDeltaKiB'])
            for t in ORDER:
                row=read(r/f'0-{t}.json')
                start=row['samples'][0]
                for label,x in zip(['200ms','2s','10s','GC'],[row['samples'][-1],*row['delayed']]):
                    writer.writerow([t,label,sum(k[1] for k in x['live']),
                        x['dom']['nodes']-start['dom']['nodes'],
                        x['dom']['jsEventListeners']-start['dom']['jsEventListeners'],
                        round((x['heap']['usedSize']-start['heap']['usedSize'])/1024,2)])
        return
    if read(r/'origin.json')['mode']=='shrink':
        return shrink(r)
    render=read(r/'origin.json')['mode']=='render'
    groups=defaultdict(list)
    raw=[]
    for t in ORDER:
        for run in range(3):
            f=r/f'{run}-{t}.json'
            if not f.exists():raise FileNotFoundError(f)
            row=read(f)
            assert row['run']==run
            if render:
                assert row['target']==t and len(row['rows'])==28 and row['warm']==7
            else:
                assert row['t']==t and [s['n'] for s in row['samples']]==[0,10,50,100]
            for x in (detail if render else reclaim)(row):
                raw.append(x)
                groups[x['op' if render else 'n'],t].append(x)
    save(r/'matches.json',raw)
    keys=(['toDOM','afterDOM','presentation','main',*KINDS,'elements','dirty','earlyLayout','earlyPaint'] if render else
          ['ul','search','form','textarea','nodes','jsEventListeners','usedSize','delta','embedderHeapUsedSize'])
    with (r/'summary.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['op' if render else 'rounds','target','count','valid',*keys])
        for (i,t),xs in groups.items():
            valid=[x for x in xs if x.get('status','ok')=='ok']
            writer.writerow([i,t,len(xs),len(valid),*[round(median(x[k] for x in valid),3) if valid and k in valid[0] else '' for k in keys]])


if __name__=='__main__':
    main(BASE/sys.argv[1])
