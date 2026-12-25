"""Serial list measurements on verified board copies. No product dependencies."""
import argparse
import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from startup import BASE, HERE, execute, save, sha, output, digest
from single import ORDER, read
from lists_fixture import SIZES,oracle


def gate(r):
    proof=read(r/'passed.json')
    assert proof=={name:sha(r/name) for name in ('manifest.json','origin.json','checks.json','oracle.js')}
    assert oracle()==(r/'oracle.js').read_text()
    origin=read(r/'origin.json')
    assert origin['manifest']==proof['manifest.json']
    checks=read(r/'checks.json')
    assert set(checks)==set(ORDER)
    files=read(r/'manifest.json')
    for t in ORDER:
        row=checks[t]
        assert row['browser']==origin['browser'] and row['status']=='PASS'
        assert len(row['steps'])==125
        assert digest(r/'public/board'/t)==files['board/'+t]
    return origin['browser']


def plan(n,t,run,mode):
    # Rotate operations and alternate paths; every operation starts at the same baseline.
    if mode=='smoke':
        warm,count=0,1
    elif mode=='trace':
        warm,count=1,2
    else:
        warm,count=(1,5) if n==10000 else (2,10)
    ops=[]
    for i in range(warm+count):
        for j in range(7):
            op=1+(j+run*2+i)%7
            first=bool((run+i+j)%2)
            ops.extend([[op,first],[op,not first]])
    return dict(n=n,t=t,run=run,warm=14*warm,ops=ops)


def session(out):
    name='-s=nx'+uuid.uuid4().hex[:10]
    def cli(*args):
        return output('playwright-cli',name,*args,cwd=out,timeout=900)
    cli('open','--browser=chrome')
    return cli


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path)
    ap.add_argument('--mode',choices=['smoke','normal','trace'],default='smoke')
    ap.add_argument('--resume',type=Path)
    args=ap.parse_args()
    r=args.directory.resolve()
    version=gate(r)
    mode=args.mode
    out=args.resume.resolve() if args.resume else Path(tempfile.mkdtemp(dir=BASE,prefix='lists-'+mode+'-'))
    print(out,flush=True)
    source=(HERE/'lists_browser.js').read_text()
    if mode=='trace':
        source+='\n'+(HERE/'single_trace.js').read_text()
    manifest={k:v for k,v in read(r/'manifest.json').items() if k.startswith('board/')}
    meta=dict(mode=mode,version=version,checks=str(r),gate=sha(r/'passed.json'),
              script=sha(HERE/'lists.py'),rounds=1 if mode=='smoke' else 3)
    if args.resume:
        assert read(out/'plan.json')==meta and (out/'source.js').read_text()==source
        assert read(out/'manifest.json')==manifest and not (out/'complete.json').exists()
    else:
        for key in manifest:
            shutil.copytree(r/'public'/key,out/'public'/key)
        save(out/'manifest.json',manifest)
        save(out/'plan.json',meta)
        (out/'source.js').write_text(source)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        for run in range(meta['rounds']):
            cli=session(out)
            try:
                for i,n in enumerate(SIZES):
                    start=(i+3*(run//2))%7
                    order=ORDER[start:]+ORDER[:start]
                    if run%2:
                        order=order[::-1]
                    pending=[t for t in order if not (out/f'{run}-{n}-{t}.json').exists()]
                    batch=1 if n==10000 else (2 if mode=='trace' else 7)
                    for offset in range(0,len(pending),batch):
                        plans=[plan(n,t,run,mode) for t in pending[offset:offset+batch]]
                        cfg=dict(base=base,plans=plans,trace=mode=='trace')
                        data=execute(out,cli,source+'\nreturn listRun(page,'+json.dumps(cfg)+');')
                        assert data['version']==version and len(data['results'])==len(plans)
                        for p,row in zip(plans,data['results']):
                            assert (row['target'],row['n'],row['run'])==(p['t'],n,run)
                            assert [a[3:5] for a in row['rows']]==p['ops']
                            save(out/f"{run}-{n}-{p['t']}.json",row)
                            print(run,n,p['t'],'PASS',flush=True)
            finally:
                cli('close')
    finally:
        server.terminate()
        server.wait()
    meta['hashes']={p.name:sha(p) for p in out.glob('[0-9]-*.json')}
    assert len(meta['hashes'])==meta['rounds']*len(ORDER)*len(SIZES)
    save(out/'complete.json',meta)


if __name__=='__main__':
    main()
