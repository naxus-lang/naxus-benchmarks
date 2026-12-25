"""A04 conditional screen replacement. Qualify plain and diagnostic copies separately."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from single import ORDER,read
from startup import BASE,HERE,gate,save,sha,digest,session,execute,init
from transition_probe import diagnostic


def stage(r,out):
    original=gate(r)
    report=read(r/'result.json')
    assert set(report['eligible'])==set(ORDER)
    for t in ORDER:
        cases=report['targets'][t]
        assert all(cases[key]['status']=='PASS' for key in ('S05','S06','transition','integratedForm'))
    init(out,apps=('A04',),fixture=diagnostic)
    (out/'public/A04').rename(out/'public/probe')
    manifest={}
    for t in ORDER:
        key='A04/'+t
        shutil.copytree(r/'public'/key,out/'public'/key)
        manifest[key]=original[key]
        manifest['probe/'+t]=digest(out/'public/probe'/t)
    save(out/'manifest.json',manifest)
    return report['browser']


def verified(r,out):
    proof=read(r/'passed.json')
    assert proof['checks']==sha(r/'checks.json') and proof['manifest']==sha(r/'manifest.json')
    assert proof['driver']==sha(HERE/'transition_browser.js')
    checks=read(r/'checks.json')
    files=read(r/'manifest.json')
    plain={}
    for t in ORDER:
        for kind in ('probe','clean','dirty'):
            row=checks[kind+'/'+t]
            assert row['browser']==proof['browser'] and len(row['steps'])==42
            assert len(row['deliveries'])==(42 if kind=='probe' else 0)
        key='A04/'+t
        plain[key]=files[key]
        assert digest(r/'public'/key)==files[key]
        shutil.copytree(r/'public'/key,out/'public'/key)
    save(out/'manifest.json',plain)
    return proof['browser']


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path)
    ap.add_argument('--mode',choices=['check','normal','trace'],default='check')
    args=ap.parse_args()
    r=args.directory.resolve()
    mode=args.mode
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='transition-'+mode+'-'))
    print(out,flush=True)
    check=mode=='check'
    version=stage(r,out) if check else verified(r,out)
    source=(HERE/'transition_browser.js').read_text()
    if mode=='trace':
        source+='\n'+(HERE/'single_trace.js').read_text()
    (out/'source.js').write_text(source)
    rounds=1 if check else 3
    count={'check':10,'normal':100,'trace':34}[mode]
    warm=0 if check else 10
    meta=dict(mode=mode,input=str(r),browser=version,rounds=rounds,warm=warm,count=count,
              manifest=sha(out/'manifest.json'),driver=sha(out/'source.js'),plans=[])
    save(out/'plan.json',meta)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    checks={}
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        for run in range(rounds):
            cli=session(out)
            try:
                kinds=['probe','clean','dirty'] if check else (['dirty','clean'] if run%2 else ['clean','dirty'])
                for kind in kinds:
                    shift=(3*(run//2)+2*(kind=='dirty'))%7
                    order=ORDER[shift:]+ORDER[:shift]
                    for t in (order[::-1] if run%2 else order):
                        cfg=dict(target=t,run=run,kind=kind,mode=mode,warm=warm,count=count)
                        meta['plans'].append(cfg)
                        params=json.dumps(dict(cfg,base=base,articles=read(HERE/'data.json')['articles']))
                        row=execute(out,cli,source+'\nreturn transitions(page,'+params+');')
                        assert row['browser']==version and row['target']==t
                        assert [x[3] for x in row['rows']]==['T01','T02']*(warm+count)
                        if check:
                            assert len(row['steps'])==42
                            checks[kind+'/'+t]=row
                            save(out/'checks.json',checks)
                        else:
                            save(out/f'{run}-{kind}-{t}.json',row)
                        print(run,kind,t,'PASS',flush=True)
            finally:
                cli('close')
    finally:
        server.terminate()
        server.wait()
    if check:
        meta['checks']=sha(out/'checks.json')
        save(out/'passed.json',meta)
    else:
        meta['files']={f.name:sha(f) for f in out.glob('[0-9]-*.json')}
        assert len(meta['files'])==42
        save(out/'complete.json',meta)


if __name__=='__main__':
    main()
