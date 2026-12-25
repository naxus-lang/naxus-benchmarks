"""Trusted Playwright inputs, Chrome presentation in a dedicated process."""
import json
import csv
import tempfile
import sys
import subprocess
import secrets
from collections import defaultdict
from pathlib import Path
from statistics import median

from browser_regression import BASE,HERE,ORDER,options,sha,save,read
from startup import execute,output
from single_presentation import pair
from browser_gate import summarize


def report(r):
    raw=[]
    groups=defaultdict(list)
    trace=read(r/'origin.json')['trace']
    for t in ORDER:
        data=read(r/(t+'.json'))
        for entry in data['results']:
            warm=entry['warm']
            joined=pair(entry) if trace else [('not-traced',{})]*(len(entry['rows'])-warm)
            assert len(joined)==len(entry['rows'])-warm
            for i,(status,d) in enumerate(joined,warm):
                key=entry['cases'][i]
                start,capture,end=entry['rows'][i]
                row=dict(t=t,key=key,observed=end-start,status=status,**d)
                groups[t,key].append(row)
                raw.append(row)
    save(r/'matches.json',raw)
    with (r/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['target','case','samples','matched','normalDOM','tracePresentation','inputDelay','processing','afterProcessing','afterDOM'])
        for (t,key),series in groups.items():
            assert len(series)==3
            good=[x for x in series if x['status']=='ok']
            dom=[x['observed'] for x in series]
            w.writerow([t,key,len(series),len(good) if trace else '',
                        round(median(dom),3) if not trace and min(dom)>=0 else '',
                        *[round(median(x[k] for x in good),3) if good else '' for k in
                          ('presentation','inputDelay','processing','afterProcessing','afterDOM')]])
    print(len(raw),sum(x['status']=='ok' for x in raw),flush=True)


def main(parent,trace):
    gate=summarize(parent)
    browser=gate['browser']
    assert browser in ('chrome','firefox') and (browser=='chrome' or not trace)
    assert all(gate['checks'].values())
    for k,row in read(parent/'manifest.json').items():
        for name,h in row.items():
            assert sha(parent/'public'/k/name)==h
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='trusted-'+browser+('-trace-' if trace else '-normal-')))
    print(out,flush=True)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=parent,stdout=subprocess.PIPE,text=True)
    source=(HERE/'browser_trusted.js').read_text()+'\n'+(HERE/'single_trace.js').read_text()
    (out/'source.js').write_text(source)
    save(out/'origin.json',dict(browser=browser,parent=parent.name,trace=trace,driver=sha(out/'source.js'),manifest=gate['manifest']))
    name='-s=nx44'+secrets.token_hex(5)
    def cli(*args):return output('playwright-cli',name,*args,cwd=out,timeout=240)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        cli('open',options(browser))
        try:
            for i,t in enumerate(ORDER):
                cfg=dict(t=t,run=i,base=base,trace=trace)
                data=execute(out,cli,source+'\nreturn trusted(page,'+json.dumps(cfg)+');')
                save(out/(t+'.json'),data)
                print(t,data['version'],flush=True)
        finally:cli('close')
    finally:
        server.terminate()
        server.wait()
    report(out)


if __name__=='__main__':
    assert __debug__ and sys.argv[2] in ('normal','trace')
    main(BASE/sys.argv[1],sys.argv[2]=='trace')
