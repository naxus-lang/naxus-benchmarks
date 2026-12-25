"""Separate Chrome sessions for rendering and reclamation. Pass a verified fixture directory."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from lists import BASE, HERE, ORDER, execute, gate, read, save, session, sha
from transition import verified


def insert(source, old, new):
    assert source.count(old)==1
    return source.replace(old,new)


def render_source():
    src=(HERE/'lists_browser.js').read_text()
    # Allow layout before the visibility assertion.
    src=insert(src,'    const rect=nodes','    await frame();\n    const rect=nodes')
    trace=(HERE/'single_trace.js').read_text()
    trace=insert(trace,'|Paint$', '|UpdateLayoutTree$|Layout$|PrePaint$|Layerize$|Paint$|RasterTask$')
    return src+'\n'+insert(trace,'events.push({name','events.push({dur:e.dur,name')


def main(mode,r):
    assert __debug__ and mode in ('render','natural','gc','shrink','idle')
    out=Path(tempfile.mkdtemp(dir=BASE,prefix=mode+'-'))
    print(out,flush=True)
    if mode in ('render','shrink'):
        version=gate(r)
        files={k:v for k,v in read(r/'manifest.json').items() if k.startswith('board/')}
        for k in files:
            shutil.copytree(r/'public'/k,out/'public'/k)
        save(out/'manifest.json',files)
        source=render_source() if mode=='render' else (HERE/'shrink.js').read_text()
    else:
        version=verified(r,out)
        source=(HERE/'reclaim.js').read_text()
    (out/'source.js').write_text(source)
    save(out/'origin.json',dict(mode=mode,fixture=r.name,version=version,source=sha(out/'source.js')))
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        orders=[ORDER] if mode=='idle' else [ORDER,ORDER[::-1],ORDER[3:]+ORDER[:3]]
        for run,order in enumerate(orders):
            cli=session(out)
            try:
                for t in order:
                    if mode=='render':
                        ops=[[1+(i+2*run+j)%7,False] for j in range(4) for i in range(7)]
                        cfg=dict(base=base,trace=True,plans=[dict(t=t,n=10000,run=run,warm=7,ops=ops)])
                        func='listRun'
                    else:
                        cfg=dict(base=base,t=t,run=run,gc=mode=='gc',idle=mode=='idle')
                        func='shrink' if mode=='shrink' else 'reclaim'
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
