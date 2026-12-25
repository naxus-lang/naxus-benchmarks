"""Isolated diagnostic runs. Do not mix these with normal timing samples."""
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from startup import APPS, COMPILER, HERE, NX, SDK, TARGETS, execute, gate, output, save, session, sha


def edited(r):
    manifest=gate(r)
    files={}
    for row in map(json.loads,(r/'build.jsonl').read_text().splitlines()):
        if row['step'] not in ('B03','B04'): continue
        key=row['step']+'/'+row['key']
        d=r/'edits'/key
        assert sha(d/('main.mjs' if key.endswith('naxus') else 'main.js'))==row['js']
        files[key]={p.name:str(p) for p in d.iterdir()}
    assert set(files)=={step+'/'+key for key in manifest if not key.endswith('/vanilla')
                       for step in ('B03','B04')}
    cli=session(r)
    try:
        result=execute(r,cli,(HERE/'startup_edits.js').read_text()+'\nreturn edits(page,'+json.dumps(files)+');')
        assert sorted(result)==sorted(files)
        save(r/'edited.json',result)
    finally:
        cli('close')


def debug(r):
    # Product CLI launch includes its browser and development server. No subtraction from navigation time.
    manifest=gate(r)
    scripts=COMPILER/'scripts/bootstrap'
    sys.path.insert(0,str(scripts))
    api=runpy.run_path(str(scripts/'test-browser-debug.py'))
    for i in range(-3,11):
        for a in (['A02','A04'] if i%2==0 else ['A04','A02']):
            with tempfile.TemporaryDirectory(dir=r) as tmp:
                d=Path(tmp)/a
                shutil.copytree(r/'src'/a/'naxus',d,ignore=shutil.ignore_patterns('out'))
                f=d/'index.html'
                f.write_text(f.read_text().replace('./main.mjs','/out/debug/main.mjs'))
                start=time.perf_counter_ns()
                with api['session'](SDK,d) as client:
                    ready=(time.perf_counter_ns()-start)/1e6
                    client.wait('#search li' if a=='A02' else 'li', 'count', expected=3 if a=='A02' else 6)
                    seen=(time.perf_counter_ns()-start)/1e6
                    assert sha(d/'out/debug/main.mjs')==manifest[a+'/naxus']['main.mjs']
                with (r/'debug.jsonl').open('a') as log:
                    print(json.dumps(dict(round=i,app=a,ready=ready,verified=seen)),file=log)
        print('debug',i,flush=True)


def cli_cost(r):
    for i in range(-3,11):
        for t in (TARGETS[:2] if i%2==0 else TARGETS[:2][::-1]):
            d=r/'src/A02'/t
            cmd=[NX,'--version'] if t=='naxus' else ['node','node_modules/@angular/cli/bin/ng.js','version']
            start=time.perf_counter_ns()
            p=subprocess.run(cmd,cwd=d,text=True,capture_output=True,timeout=30)
            ms=(time.perf_counter_ns()-start)/1e6
            assert p.returncode==0,p.stderr
            with (r/'version.jsonl').open('a') as log:
                print(json.dumps(dict(round=i,key=t,ms=ms)),file=log)


if __name__=='__main__':
    {'edited':edited,'debug':debug,'cli':cli_cost}[sys.argv[1]](Path(sys.argv[2]).resolve())
