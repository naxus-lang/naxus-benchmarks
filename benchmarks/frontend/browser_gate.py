"""Build per-browser baselines. A missing or incomparable observation is not a win."""
import csv
import json
import math
import sys
from pathlib import Path
from statistics import median
from single import BASE,ORDER,read,sha,save


def stats(series,tick):
    med=[median(x) for x in series]
    flat=sorted(v for x in series for v in x)
    return dict(count=len(flat),p50=median(flat),p95=flat[math.ceil(.95*len(flat))-1],
                blocks=med,span=max(med)-min(med),zeros=flat.count(0),
                state='RESOLUTION' if median(flat)<tick*.999 else 'BASELINE')


def compare(a,b,tick):
    if a['count']!=b['count'] or len(a['blocks'])!=len(b['blocks']):return 'INCOMPARABLE'
    if b['p95']>a['p95'] and b['state']=='RESOLUTION':return 'RECHECK'
    if b['state']=='RESOLUTION':return 'RESOLUTION'
    diffs=[y-x for x,y in zip(a['blocks'],b['blocks'])]
    if b['p50']>a['p50'] or b['p95']>a['p95'] or all(d>0 for d in diffs):
        if min(diffs)>=tick*.999 and min(b['blocks'])>max(a['blocks']):return 'REVIEW'
        return 'RECHECK'
    return 'NO_SIGNAL'


def summarize(r):
    meta=read(r/'metadata.json')
    assert meta['manifest']==sha(r/'manifest.json') and meta['driver']==sha(r/'driver.js')
    raw=[json.loads(x) for x in (r/'rows.jsonl').read_text().splitlines()]
    env=raw[0]
    assert env['phase']=='environment'
    if meta['mode']=='lifetime':
        expected=[str(1000+10*i+v) for i in range(1,22) for v in ((1,2) if i%2 else (2,1))]
        checks={t:False for t in ORDER}
        for x in raw:
            if x['phase']=='check':
                checks[x['t']]=x['notifications']==expected and x['focus']==21 and x['detached']==20
        ok=all(checks.values()) and len(raw)==9 and raw[-1]['phase']=='done'
        result=dict(browser=meta['browser'],mode='lifetime',checks=checks,issues=[] if ok else ['lifetime'])
        save(r/'summary.json',result)
        print(result)
        return result
    tick=round(env['resolution'],5)
    assert tick>0
    machine=read(r/'machine.json') if (r/'machine.json').exists() else None
    large=meta['mode']=='large'
    groups={}
    exclusions=read(r/'exclude.json') if (r/'exclude.json').exists() else {}
    omit=exclusions.get('blocks',[])
    if omit and (not large or not exclusions.get('reason') or omit!=[0]):
        raise ValueError('unexpected exclusion')
    issues=[x for x in raw if x['phase']=='failure']
    if (r/'interruption.json').exists():issues.append('interrupted run')
    if raw[-1]['phase']!='done':issues.append('incomplete')
    if any(x.get('visibility','visible')!='visible' for x in raw):issues.append('hidden check')
    for k,row in read(r/'manifest.json').items():
        for name,h in row.items():
            if sha(r/'public'/k/name)!=h:issues.append('changed '+k+'/'+name)
    if sum(x['phase']=='environment' for x in raw)!=1:issues.append('reload')
    if not (set(meta['order'])==set(ORDER) and len(meta['order'])==7):issues.append('targets')
    checks={}
    for t in ORDER:
        for app in (('board',) if large else ('board','A04')):
            k=t+'/'+app
            subset=[x for x in raw if x.get('t')==t and x.get('app')==app]
            proof=[x for x in subset if x['phase']=='check']
            expected=(['I01']*4+['W1']*2+['W10']*2+['W100']*2+
                      [f'L0{i}-{n}' for n in (6,100,1000) for i in range(1,8)]) if app=='board' else [
                      f'T0{i}-{kind}' for kind in ('clean','dirty') for _ in range(3) for i in (1,2)]
            if large:expected=['L04-10000','L06-10000']
            passed=len(proof)==1 and proof[0]['steps']==expected
            checks[k]=len(expected) if passed else 0
            if not passed:
                issues.append('check '+k)
                continue
            times=[x for x in subset if x['phase']=='time']
            if [x['run'] for x in times]!=[0,1,2]:
                issues.append('missing blocks '+k)
                continue
            cases={'I01':6,'W1':6,'W10':6,'W100':6,
                   **{f'L0{i}-1000':5 for i in (4,7,6)}} if app=='board' else {
                   f'T0{i}-{kind}':6 for kind in ('clean','dirty') for i in (1,2)}
            if large:cases={'L04-10000':1,'L06-10000':1}
            if any(len(x['rows'])!=sum(cases.values()) for x in times):issues.append('unexpected count '+k)
            for case,count in cases.items():
                series=[[v for op,v,start,end in x['rows'] if op==case and start==end=='visible' and math.isfinite(v) and v>=0] for x in times]
                if not all(len(x)==count for x in series):
                    issues.append('missing or hidden '+k+'/'+case)
                    continue
                groups[t+'/'+case]=stats([sample for i,sample in enumerate(series) if i not in omit],tick)
                if large:groups[t+'/'+case]['state']='INSUFFICIENT'
    if issues:
        for row in groups.values():row['state']='DIAGNOSTIC'
    summary=dict(exclusions=exclusions,machine=machine,mode=meta['mode'],browser=meta['browser'],driver=meta['driver'],manifest=meta['manifest'],environment=env,checks=checks,
                 tick=tick,issues=issues,metrics=groups,kind='page-click-to-DOM',presentation='not observed')
    save(r/'summary.json',summary)
    with (r/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['target','case','count','median','p95','block1','block2','block3','range','zeros','state'])
        for k,x in groups.items():
            w.writerow([*k.split('/'),x['count'],round(x['p50'],4),round(x['p95'],4),*(['']*len(omit)),*[round(y,4) for y in x['blocks']],round(x['span'],4),x['zeros'],x['state']])
    print(meta['browser'],sum(checks.values()),len(groups),sum(x['count'] for x in groups.values()),issues[:3])
    return summary


def gate(a,b):
    if a.get('mode')=='lifetime' and b.get('mode')=='lifetime':
        raise ValueError('validate correctness separately for each build')
    if a['issues'] or b['issues'] or not all(b['checks'].values()):raise ValueError('invalid or incomplete runs')
    for k in ['browser','mode','driver','checks','kind']:
        if a[k]!=b[k]:raise ValueError('changed '+k)
    if not a['machine'] or not a['machine'].get('version') or a['machine']!=b['machine']:raise ValueError('changed machine')
    if a['tick']!=b['tick']:raise ValueError('changed timer precision')
    for k in ['ua','viewport','locale','devicePixelRatio','moveBefore']:
        if a['environment'][k]!=b['environment'][k]:raise ValueError('changed '+k)
    if a['metrics'].keys()!=b['metrics'].keys():raise ValueError('different coverage')
    if a.get('exclusions') or b.get('exclusions'):raise ValueError('interrupted campaign, diagnostic only')
    if a['mode']=='large':
        return {k:'RECHECK' if b['metrics'][k]['p50']>v['p50'] else 'INSUFFICIENT' for k,v in a['metrics'].items()}
    return {k:compare(v,b['metrics'][k],max(a['tick'],b['tick'])) for k,v in a['metrics'].items()}


if __name__=='__main__':
    assert __debug__
    paths=[BASE/x for x in sys.argv[1:]]
    if len(paths)==1:sys.exit(int(bool(summarize(paths[0])['issues'])))
    elif len(paths)==2:
        assert paths[0].resolve()!=paths[1].resolve()
        result=gate(*(summarize(p) for p in paths))
        save(paths[1]/'comparison.json',dict(baseline=paths[0].name,verdicts=result))
        sys.exit(int(any(v in ('INCOMPARABLE','REVIEW','RECHECK') for v in result.values())))
    else:raise SystemExit('browser_gate.py BASELINE [CANDIDATE]')
