"""Use the original S05/S06 oracle on the four Vite applications."""
import json
import shutil

from startup import HERE, FRAMEWORKS, build, execute, output, prepare, save, session, digest
from startup_vite import EXT
from build import replace

FIX = HERE/'interaction'


def hosts(r):
    specs = json.loads((HERE/'scenarios.json').read_text())
    plans = json.loads(output('node','debug-plan.mjs'))
    source = (HERE/'scenarios.mjs').read_text().replace('export ','')+(HERE/'playwright.js').read_text()
    rows = {}
    cli = session(r)
    try:
        for t in FRAMEWORKS:
            ext = EXT[t]
            for case in ('S05','S06'):
                d = r/'hosts'/t/case
                prepare(d,'A04',t)
                save(d/'initial.json',dict(selected=1,dual=case=='S06',light=False))
                main = {'react':'Hosts','solid':'SolidHosts'}.get(t,'Shell')
                shutil.copy(FIX/(main+'.'+ext), d/('Home.'+ext))
                if main=='Shell':
                    shutil.copy(FIX/('Hosts.'+ext),d)
                if t=='vue':
                    shutil.copy(FIX/'Watcher.vue',d)
                replace(d/'index.html','id="app"','id="root"')
                replace(d/('entry.jsx' if ext=='jsx' else 'entry.js'),'app','root')
                build(d,t)
                files = {p.name:str(p) for p in (d/'dist').iterdir()}
                args = json.dumps([case,specs[case],files,None])
                row = execute(r,cli,source+'\nreturn run(page,...'+args+');')
                row['files'] = digest(d/'dist')
                rows[t+'/'+case] = row
                save(r/'hosts.json',rows)
                print(t,case,row['status'],row.get('error',''),flush=True)
                assert row['status']=='PASS' and row['steps']==[e['args'][0] for e in plans[case] if e['op']=='check'],row
    finally:
        cli('close')
    return rows
