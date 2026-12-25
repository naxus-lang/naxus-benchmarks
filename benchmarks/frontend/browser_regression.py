"""Hash-checked local fixtures, shared page harness, one browser at a time."""
import http.server
import json
import os
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from single import BASE,HERE,ORDER,prepare,read,save,sha
from transition import verified


def setup(out,mode):
    interaction=BASE/os.environ['NX_INTERACTION']
    transition=BASE/os.environ['NX_TRANSITION']
    assert Path(read(transition/'passed.json')['input']).resolve()==interaction.resolve()
    prepare(interaction,out)
    files=read(out/'manifest.json')
    verified(transition,out)
    a04=read(out/'manifest.json')
    original=read(interaction/'manifest.json')
    assert all(original[k]==v for k,v in a04.items())
    files.update(a04)
    files={k:v for k,v in files.items() if k.startswith(('board/','A04/'))}
    save(out/'manifest.json',files)
    js=(HERE/'interaction/check.js').read_text()
    oracle=js[js.index('  function rows('):js.index('  try {')].replace('function rows(','function oracle(document,window,')
    code=oracle+(HERE/'browser_regression.js').read_text()
    if mode=='lifetime':
        import shutil
        proof=read(transition/'manifest.json')
        files={}
        for t in ORDER:
            key='probe/'+t
            folder=out/'public'/key
            shutil.copytree(transition/'public'/key,folder)
            files[key]=proof[key].copy()
            for name,h in files[key].items():
                assert sha(folder/name)==h
            html=folder/'index.html'
            text=html.read_text()
            assert text.count('<head>')==1
            html.write_text(text.replace('<head>','<head><script>window.deliveries=[];console.log=(...x)=>deliveries.push(x.join(" "));</script>'))
            files[key]['index.html']=sha(html)
        save(out/'manifest.json',files)
        code=(HERE/'browser_lifetime.js').read_text()
    if mode=='large':
        # Cold first update on a fresh list. Avoid a second full reverse during reset.
        for before,after in [('n===10000?2:6','n===10000?1:6'),('!verify&&i>0','!verify&&(large||i>0)')]:
            assert code.count(before)==1
            code=code.replace(before,after)
        if mode=='large' and os.environ.get('NX_SPLIT_BLOCKS')=='1':
            # Drop the whole frame tree between heavy blocks. Reject any unplanned navigation.
            for before,after in [
                ("  await send({phase:'environment'", "  const block=Number(location.hash.slice(1)||0);\n  if(!block)await send({phase:'environment'"),
                ('  const good=new Set();', '''  const good=new Set(block?order.map(t=>t+'board'):[]);'''),
                ('for(const run of [-1,0,1,2])','for(const run of [block-1])'),
                ("  await send({phase:'done'});",'''  if(block<3){
    if(good.size!==order.length)throw Error('incomplete block');
    await send({phase:'boundary',block});
    location.replace(base+'?block='+(block+1)+'#'+(block+1));
    return;
  }
  await send({phase:'done'});''')]:
                assert code.count(before)==1
                code=code.replace(before,after)
    (out/'driver.js').write_text(code)
    paths={}
    for k,v in files.items():
        for name,h in v.items():
            f=out/'public'/k/name
            assert sha(f)==h
            paths[k+'/'+name]=f
    return paths


def options(browser):
    if browser=='chrome':
        return '--browser=chrome'
    config=os.environ.get('NX_FIREFOX_CONFIG')
    return '--config='+str(Path(config).resolve()) if config else '--browser=firefox'


def browser_version(browser):
    if browser=='firefox':
        return os.environ.get('NX_FIREFOX_VERSION','')
    app='Safari' if browser=='safari' else 'Google Chrome'
    return subprocess.check_output(['/usr/libexec/PlistBuddy','-c','Print :CFBundleShortVersionString',
             f'/Applications/{app}.app/Contents/Info.plist'],text=True).strip()


def main(browser,mode='core',*,prepare=setup):
    assert mode in ('core','large','lifetime','reverse')
    assert __debug__ and browser in ('safari','chrome','firefox')
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='regression-'+mode+'-'+browser+'-'))
    print(out,flush=True)
    files=prepare(out,mode)
    token='/'+secrets.token_urlsafe(20)+'/'
    done=False
    latest=time.monotonic()
    offset=time.time()-latest
    class Local(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,data,mime):
            self.send_response(200)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            path=urlsplit(self.path).path
            if not path.startswith(token):return self.send_error(404)
            k=path[len(token):]
            if k=='ready':
                return self.respond(b'wait' if proc and proc.poll() is None else b'ok','text/plain')
            if k=='':
                args=json.dumps(dict(base=token,order=ORDER,mode=mode))
                html=('<!doctype html><meta charset=utf-8><title>Naxus M26.4.4</title><link rel=icon href="data:,">'
                      '<style>body{margin:0}iframe{border:0}p{margin:0}</style><p>準備中</p><script src="driver.js"></script>'
                      '<script>regression('+args+').catch(e=>document.querySelector("p").textContent=String(e))</script>')
                return self.respond(html.encode(),'text/html')
            if k=='driver.js':return self.respond((out/k).read_bytes(),'text/javascript')
            if k not in files:return self.send_error(404)
            f=files[k]
            self.respond(f.read_bytes(),{'.json':'application/json','.html':'text/html'}.get(f.suffix,'text/javascript'))
        def do_POST(self):
            nonlocal latest,done
            n=int(self.headers.get('Content-Length','0'))
            if self.path!=token+'record' or self.headers.get('Origin')!=origin or not 0<n<=256000:return self.send_error(403)
            row=json.loads(self.rfile.read(n))
            if row.get('phase')=='environment' and (out/'rows.jsonl').exists():
                done=True
                print('browser reloaded unexpectedly',flush=True)
                return self.send_error(409)
            latest=time.monotonic()
            row['serverTime']=time.time()
            with (out/'rows.jsonl').open('a') as f:print(json.dumps(row),file=f)
            print(row.get('phase'),row.get('run'),row.get('t'),row.get('app'),row.get('error',row.get('ua','')),flush=True)
            done=row.get('phase')=='done'
            self.respond(b'ok','text/plain')
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Local) as server:
        origin='http://127.0.0.1:'+str(server.server_port)
        url=origin+token
        save(out/'metadata.json',dict(browser=browser,mode=mode,driver=sha(out/'driver.js'),manifest=sha(out/'manifest.json'),order=ORDER))
        save(out/'machine.json',dict(version=browser_version(browser),system=platform.platform(),cpu=subprocess.check_output(
             ['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
             playwright=subprocess.check_output(['playwright-cli','--version'],text=True).strip()))
        server.timeout=.3
        proc=None
        cli=['playwright-cli','-s=nx44'+secrets.token_hex(5)]
        try:
            if browser=='safari':
                subprocess.run(['open','-a','Safari',url],check=True)
            else:
                proc=subprocess.Popen(cli+['open',url,options(browser)],cwd=out,stdout=subprocess.DEVNULL)
            while not done:
                server.handle_request()
                if proc and proc.poll() not in (None,0):raise RuntimeError(proc.returncode)
                if abs(time.time()-time.monotonic()-offset)>2:
                    save(out/'interruption.json',dict(reason='wall/monotonic discontinuity'))
                    raise TimeoutError('clock discontinuity, rerun in foreground')
                if time.monotonic()-latest>360:raise TimeoutError('no checkpoint')
        finally:
            if browser!='safari':subprocess.run(cli+['close'],cwd=out)
            if proc and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
    return out



if __name__=='__main__':main(*sys.argv[1:])
