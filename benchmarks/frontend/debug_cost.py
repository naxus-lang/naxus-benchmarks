"""Measure Naxus A04 with product CLI attached, then time separate CLI operations."""
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from threading import Thread
from urllib.parse import unquote

from startup import SDK, COMPILER
from lists import BASE, HERE, execute, read, save, session, sha
from transition import verified


def measure(r,out):
    version=verified(r,out)
    scripts=COMPILER/'scripts/bootstrap'
    sys.path.insert(0,str(scripts))
    api=runpy.run_path(str(scripts/'test-browser-debug.py'))
    manifest=read(out/'manifest.json')
    key='A04/naxus'
    js=(HERE/'debug_cost.js').read_text()
    (out/'probe.js').write_text(js)
    expected=manifest[key]['main.mjs']
    # transition-check/src contains the subscription probe. Use the original A04.
    original=Path(read(r/'passed.json')['input'])/'src'/key
    assert sha(original/'out/release/main.mjs')==expected
    with api['ThreadingHTTPServer'](('127.0.0.1',0),api['API']) as http:
        http.received=api['Queue']()
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            for run in range(3):
                for mode in (['debug','plain'] if run!=1 else ['plain','debug'])+['commands']:
                    token=uuid.uuid4().hex
                    commands=mode=='commands'
                    probe=js.replace('COMMANDS',json.dumps(commands)).replace('TOKEN',token).replace('API_ORIGIN','http://127.0.0.1:'+str(http.server_port))
                    def receive(n):
                        path=http.received.get(timeout=25)
                        assert path.startswith('/'+token+'/')
                        attached,ua,w,h,rows=json.loads(unquote(path.split('/')[-1]))
                        assert attached==(mode!='plain') and len(rows)==n
                        assert all(edit==(i%2==0) and us>=0 for i,(edit,trusted,us) in enumerate(rows))
                        return dict(ua=ua,w=w,h=h,attached=attached,rows=rows,run=run,mode=mode,main=expected)
                    html=(r/'public'/key/'index.html').read_text()+'<script>'+probe+'</script>'
                    if mode=='plain':
                        f=out/'public'/key/'index.html'
                        f.write_text(html)
                        manifest[key]['index.html']=sha(f)
                        save(out/'manifest.json',manifest)
                        server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
                        try:
                            url='http://127.0.0.1:'+str(int(server.stdout.readline()))+'/run/identity/A04/naxus/index.html'
                            cli=session(out)
                            try:
                                viewport=dict(width=width,height=height)
                                info=execute(out,cli,'await page.setViewportSize('+json.dumps(viewport)+');await page.goto('+json.dumps(url)+');return {version:page.context().browser().version()};')
                                assert info['version']==version
                                result=receive(160)
                            finally:
                                cli('close')
                        finally:
                            server.terminate()
                            server.wait()
                    else:
                        app=out/(mode+str(run))
                        shutil.copytree(original,app,ignore=shutil.ignore_patterns('out','.naxus'))
                        (app/'index.html').write_text(html.replace('./main.mjs','/out/debug/main.mjs'))
                        with api['session'](SDK,app,http) as client:
                            assert sha(app/'out/debug/main.mjs')==expected
                            timings=[]
                            if commands:
                                receive(0)
                                for i in range(80):
                                    times=[]
                                    def clock(cmd,**args):
                                        start=time.perf_counter_ns()
                                        reply=(client.act if cmd=='click' else client.call)(cmd,**args)
                                        times.append((time.perf_counter_ns()-start)/1e6)
                                        return reply
                                    clock('click',selector='#app nav button',index=1-i%2)
                                    client.wait('form' if i%2==0 else 'li','count',expected=1 if i%2==0 else 6)
                                    tree=clock('components')
                                    states=clock('stores')
                                    history=clock('componentHistory',limit=8)
                                    assert tree['components'] and states['stores'] and history['events']
                                    timings.append(times)
                            result=receive(80 if commands else 160)
                            result['cliMs']=timings
                            result['sequence']=client.call('components')['sequence']
                    if run==0 and mode=='debug':
                        width,height,agent=result['w'],result['h'],result['ua']
                    assert (result['w'],result['h'],result['ua'])==(width,height,agent)
                    save(out/f'{run}-{mode}.json',result)
                    print(run,mode,result['ua'],result['w'],result['h'],result['rows'][-2:],flush=True)
        finally:
            http.shutdown()


if __name__=='__main__':
    assert __debug__
    directory=Path(tempfile.mkdtemp(dir=BASE,prefix='debug-cost-'))
    print(directory,flush=True)
    measure(BASE/sys.argv[1],directory)
