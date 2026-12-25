"""Export intervals and within-page changes. Reject incomplete runs."""
import csv
import sys
from statistics import median

from independent import BASE, ORDER, read, save, sha
from independent_report import detail


def reverse(r):
    samples=[]
    for t in ('naxus','vanilla'):
        for run in range(3):
            row=read(r/f'{run}-{t}.json')
            assert row['target']==t and row['run']==run
            assert len(row['checks'])==3 and len(row['rows'])==21
            for i,d in enumerate(detail(row),row['warm']):
                mode=row['modes'][i]
                check=next(x for x in row['checks'] if x['mode']==mode)
                assert check['count']==9999
                samples.append(dict(**d,**check))
    save(r/'matches.json',samples)
    keys=['toDOM','UpdateLayoutTree','elements','Layout','dirty','PrePaint','Paint','afterDOM','presentation']
    with (r/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['target','mode','api','focusCheck','valid',*keys,'style1','style2','style3'])
        for t in ('naxus','vanilla'):
            for mode in ('original','same','cross'):
                group=[x for x in samples if x['t']==t and x['mode']==mode]
                assert len(group)==18 and len({(x['api'],x['focus']) for x in group})==1
                ok=[x for x in group if x['status']=='ok']
                w.writerow([t,mode,group[0]['api'],group[0]['focus'],len(ok),
                            *[round(median(x[k] for x in ok),3) for k in keys],
                            *[round(median(x['UpdateLayoutTree'] for x in ok if x['run']==i),3) for i in range(3)]])


def memory(r,mode):
    targets=ORDER[:2] if mode in ('paced','tail') else ORDER
    count=1 if mode in ('paced','tail') else 3
    total={'extended':30000,'tail':100000}.get(mode,3000)
    with (r/'summary.csv').open('w',newline='') as f,(r/'series.csv').open('w',newline='') as series:
        w=csv.writer(f)
        w.writerow(['target','run','rounds','seconds','delta100','delta1000','delta3000','deltaFinal',
                    'lastHalfDelta','lastHalfRange','lastHalfPct','lastHalfEmbedderDelta','maxNodeDelta','maxListenerDelta'])
        curve=csv.writer(series)
        curve.writerow(['target','run','n','beforeKiB','usedKiB','deltaKiB','embedderDeltaKiB','nodes','listeners','documents'])
        for t in targets:
            for run in range(count):
                row=read(r/f'{run}-{t}.json')
                a=row['samples']
                assert row['t']==t and row['run']==run and row['paced']==(mode=='paced')
                assert a[0]['n']==0 and a[-1]['n']==total
                start=a[0]
                used={x['n']:x['heap']['usedSize']/1024 for x in a}
                late=[v for n,v in used.items() if n>=total//2]
                delta=lambda n:used[n]-used[0]
                dom=lambda k:max(abs(x['dom'][k]-start['dom'][k]) for x in a)
                for x in a:
                    curve.writerow([t,run,x['n'],x['before']['usedSize']/1024,used[x['n']],delta(x['n']),
                                    (x['heap']['embedderHeapUsedSize']-start['heap']['embedderHeapUsedSize'])/1024,
                                    *[x['dom'][k] for k in ['nodes','jsEventListeners','documents']]])
                mid=next(x for x in a if x['n']==total//2)
                w.writerow([t,run,total,a[-1]['elapsed']/1000,*[round(delta(n),2) for n in [100,1000,3000,total]],
                            round(late[-1]-late[0],2),round(max(late)-min(late),2),
                            round(100*(max(late)-min(late))/median(late),3),
                            round((a[-1]['heap']['embedderHeapUsedSize']-mid['heap']['embedderHeapUsedSize'])/1024,2),
                            dom('nodes'),dom('jsEventListeners')])


def main(r):
    origin=read(r/'origin.json')
    assert origin['source']==sha(r/'source.js')
    if origin['mode']=='reverse':
        reverse(r)
    else:
        memory(r,origin['mode'])


if __name__=='__main__':
    assert __debug__
    main(BASE/sys.argv[1])
