"""M26.4.3-7. Reuse only hash-verified board and A04 artifacts."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from independent import BASE,HERE,ORDER,execute,gate,read,save,session,sha,verified,render_source


def main(mode,r):
    assert __debug__ and mode in ('endurance','paced','reverse','extended','tail')
    out=Path(tempfile.mkdtemp(dir=BASE,prefix=mode+'-'))
    print(out,flush=True)
    if mode=='reverse':
        version=gate(r)
        files={k:v for k,v in read(r/'manifest.json').items() if k.startswith('board/')}
        for k in files:
            shutil.copytree(r/'public'/k,out/'public'/k)
        save(out/'manifest.json',files)
        source=render_source()+'\n'+(HERE/'reverse.js').read_text()
        targets=('naxus','vanilla')
    else:
        version=verified(r,out)
        source=(HERE/'endurance.js').read_text()
        targets=ORDER if mode in ('endurance','extended') else ORDER[:2]
    (out/'source.js').write_text(source)
    save(out/'origin.json',dict(mode=mode,fixture=r.name,version=version,source=sha(out/'source.js')))
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        orders=[targets,targets[::-1],targets[3:]+targets[:3]]
        for run,order in enumerate(orders[:1] if mode in ('paced','tail') else orders):
            cli=session(out)
            try:
                for t in order:
                    cfg=dict(base=base,t=t,run=run,paced=mode=='paced',
                             points=[0,100,250,500,750,1000,1250,1500,1750,2000,2250,2500,2750,3000])
                    if mode=='extended':
                        cfg['points']=[0,100,1000,3000]+list(range(5000,30001,2500))
                    if mode=='tail':
                        cfg['points']=[0,100,1000,3000,5000,7500]+list(range(10000,100001,5000))
                    func='reverseRun' if mode=='reverse' else 'endurance'
                    data=execute(out,cli,source+'\nreturn '+func+'(page,'+json.dumps(cfg)+');')
                    assert data['version']==version
                    save(out/f'{run}-{t}.json',data['results'][0])
                    print(run,t,flush=True)
            finally:
                cli('close')
    finally:
        server.terminate()
        server.wait()


if __name__=='__main__':
    main(sys.argv[1],BASE/sys.argv[2])
