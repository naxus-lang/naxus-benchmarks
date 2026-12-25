"""Summaries per operation, size, framework and path. No subtraction between runs."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
import csv

from lists import gate,plan,read,save,sha,ORDER,SIZES
from single_report import distributions
from single_presentation import pair


def observations(folder,partial=False):
    meta=read(folder/('plan.json' if partial else 'complete.json'))
    source=Path(meta['checks'])
    assert sha(source/'passed.json')==meta['gate']
    assert gate(source)==meta['version']
    for run in range(meta['rounds']):
        for n in SIZES:
            for t in ORDER:
                file=folder/f'{run}-{n}-{t}.json'
                if partial and not file.exists():
                    continue
                if not partial:
                    assert meta['hashes'][file.name]==sha(file)
                entry=read(file)
                spec=plan(n,t,run,meta['mode'])
                assert [s[3:5] for s in entry['rows']]==spec['ops']
                assert entry['warm']==spec['warm']
                rows=entry['rows'][entry['warm']:]
                tracing=meta['mode']=='trace'
                matched=pair(entry) if tracing else [('normal',{})]*len(rows)
                assert len(matched)==len(rows)
                for i,(sample,(status,link)) in enumerate(zip(rows,matched)):
                    start,capture,dom,op,ready,begin,generated,assigned=sample
                    assert start<=capture<=begin<=generated<=assigned<=dom
                    data=dict(session=run,n=n,target=t,op=op,path='prepared' if ready else 'fresh',
                              ordinal=i,status=status)
                    if tracing:
                        if status=='ok':
                            data.update(link)
                    else:
                        data.update(total=dom-start,capture=capture-start,toBuilder=begin-capture,
                                    generation=generated-begin,propagate=dom-generated)
                        if t=='naxus':
                            data.update(copy=assigned-generated,afterCopy=dom-assigned)
                    yield data


def reduce_rows(rows,mode):
    groups=defaultdict(list)
    for row in rows:
        groups[row['n'],row['op'],row['path'],row['target']].append(row)
    result=[]
    for (n,op,path,t),items in sorted(groups.items()):
        metrics=['total','capture','toBuilder','generation','propagate']
        if t=='naxus':
            metrics+=['copy','afterCopy']
        if mode=='trace':
            metrics=['presentation','afterDOM','inputDelay','processing','afterProcessing']
        for metric in metrics:
            valid=[d for d in items if metric in d]
            pooled=distributions([d[metric] for d in valid])
            sessions={f'run{i+1}':distributions([d[metric] for d in valid if d['session']==i])['p50']
                      for i in range(3)}
            result.append(dict(size=n,case=f'L0{op}',path=path,target=t,metric=metric,
                               samples=len(items),valid=len(valid),**pooled,**sessions))
    return result


def main(folder):
    meta=read(folder/'complete.json')
    rows=list(observations(folder))
    stats=reduce_rows(rows,meta['mode'])
    assert len({(d['n'],d['op'],d['target'],d['path']) for d in rows})==392
    assert len(rows)==(2352 if meta['mode']=='trace' else 10290)
    save(folder/'observations.json',rows)
    with (folder/'summary.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(stats[0]))
        writer.writeheader()
        writer.writerows(stats)
    print(len(rows),Counter(d['status'] for d in rows))
    for n in SIZES:
        print(n,Counter(d['status'] for d in rows if d['n']==n))


if __name__=='__main__':
    main(Path(sys.argv[1]))
