"""Build, validate, then time isolated frontend applications."""
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from run import HERE, ROOT, COMPILER, TARGETS as BASE_TARGETS, output, sha, source_info
from startup_fixtures import APPS, prepare

from startup_vite import FRAMEWORKS, FIXTURES, VITE

TARGETS = BASE_TARGETS + FRAMEWORKS
COMPILED = tuple(t for t in TARGETS if t != 'vanilla')
SDK = Path(os.environ['NAXUS_SDK'])
NX = SDK/'bin/naxus-compiler'
NG = ['node','node_modules/@angular/cli/bin/ng.js','build','--output-path','dist']
BASE = ROOT/'out/perf/frontend'


def save(f,data):
    f.write_text(json.dumps(data,ensure_ascii=False,indent=2))


def digest(d):
    return {p.name:sha(p) for p in sorted(d.iterdir()) if p.is_file()}


def build(d,t):
    cmd = [NX,'build','--release'] if t=='naxus' else NG if t=='angular' else VITE
    ts = time.perf_counter_ns()
    p = subprocess.run(cmd,cwd=d,capture_output=True,text=True,timeout=90)
    elapsed = (time.perf_counter_ns()-ts)/1e6
    if p.returncode:
        raise RuntimeError(p.stdout+p.stderr)
    return elapsed


def init(r, targets=TARGETS, apps=APPS, fixture=prepare):
    manifest = {}
    for a in apps:
        for t in targets:
            d = r/'src'/a/t
            fixture(d,a,t)
            dest = r/'public'/a/t
            dest.mkdir(parents=True)
            if t=='vanilla':
                for f in d.iterdir():
                    shutil.copy(f,dest)
            else:
                build(d,t)
                if t!='naxus':
                    folder=d/('dist/browser' if t=='angular' else 'dist')
                    if t in FRAMEWORKS:
                        assert sorted(p.name for p in folder.iterdir())==['index.html','main.js']
                    shutil.copytree(folder,dest,dirs_exist_ok=True)
                else:
                    output(NX,'build',cwd=d)
                    files = digest(d/'out/release')
                    assert files==digest(d/'out/debug') and [k for k in files if not k.startswith('.')] == ['main.mjs'],files
                    shutil.copy(d/'out/release/main.mjs',dest)
                    shutil.copy(d/'index.html',dest)
            manifest[a+'/'+t]=digest(dest)
        print(a,'built',flush=True)
    save(r/'manifest.json',manifest)
    environment(r)

def environment(r):
    save(r/'environment.json',dict(os=platform.platform(),cpu=output('sysctl','-n','machdep.cpu.brand_string'),
        product=source_info(COMPILER),bench=source_info(ROOT),node=output('node','-v'),pnpm=output('pnpm','-v'),
        playwright=output('playwright-cli','--version'),sdk=sha(NX),version=output(NX,'--version'),
        inputs={str(f.relative_to(HERE)):sha(f) for folder in (HERE,HERE/'angular',HERE/'vanilla',FIXTURES,*(FIXTURES/t for t in FRAMEWORKS)) for f in folder.iterdir() if f.is_file()}))


def session(r):
    name = '-s=nx'+uuid.uuid4().hex[:10]
    def cli(*args):
        return output('playwright-cli',name,*args,cwd=r,timeout=150)
    cli('open','--browser=chrome')
    return cli


def execute(r,cli,source):
    (r/'driver.js').write_text('async page => {\n'+source+'\n}')
    raw=cli('run-code','--filename=driver.js','--raw')
    try:
        return json.loads(raw)
    except ValueError:
        raise RuntimeError(raw[:1500])


def verify(r, targets=TARGETS, apps=APPS):
    shared=(HERE/'scenarios.mjs').read_text().replace('export ','')
    specs=json.loads((HERE/'scenarios.json').read_text())
    plans=json.loads(output('node','debug-plan.mjs'))
    checks={}
    cli=session(r)
    try:
        for a in apps:
            ids={'A01':['mini'],'A03':['S04'],'A04':['S03','S04'],'U3':['S01','S02','S04']}.get(a,['S01','S02'])
            for t in targets:
                d=r/'public'/a/t
                files={p.name:str(p) for p in d.iterdir()}
                for case in ids:
                    driver=(HERE/'playwright.js').read_text()
                    if a=='A04' and case=='S04':
                        driver=driver.replace('    if (digest)',"""    await p.locator('nav button').first().waitFor();
    await p.getByText('ライトに変更',{exact:true}).click();
    await p.locator('[data-theme=light]').waitFor();
    await p.getByText('編集',{exact:true}).click();
    await p.locator('form').waitFor();
    await p.getByText('記事',{exact:true}).click();
    await p.locator('[data-theme=light] li').first().waitFor();
    await p.getByText('編集',{exact:true}).click();
    await p.locator('form').waitFor();
    if (digest)""")
                    if case=='mini':
                        driver=driver.replace('const steps = await scenario({open},id,spec);',"""const c=await open();
    await c.click('body','開始'); await c.evaluate(() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => ok(true))))); if(await c.evaluate(()=>document.querySelector('button').textContent.trim())!=='完了'||errors.length) throw Error('button');
    const steps=['change'];""")
                    args=[case,specs.get(case),files,sha(d/'main.mjs') if t=='naxus' else None]
                    row=execute(r,cli,shared.replace("querySelectorAll('#app li')", "querySelectorAll('#app li:has(strong)')")+driver+'\nreturn run(page,...'+json.dumps(args)+');')
                    key='/'.join([a,t,case])
                    checks[key]=row
                    save(r/'checks.json',checks)
                    expected=['change'] if case=='mini' else [e['args'][0] for e in plans[case] if e['op']=='check']
                    if row.get('steps')!=expected or row['status']!='PASS':
                        raise RuntimeError((key,row))
                print(a,t,'PASS',flush=True)
        assert len({row['browser'] for row in checks.values()})==1
        save(r/'passed.json',dict(manifest=sha(r/'manifest.json'),checks=sha(r/'checks.json')))
    finally:
        cli('close')


def gate(r):
    assert json.loads((r/'passed.json').read_text())==dict(manifest=sha(r/'manifest.json'),checks=sha(r/'checks.json'))
    manifest=json.loads((r/'manifest.json').read_text())
    for k,v in manifest.items():
        assert digest(r/'public'/k)==v
    return manifest


if __name__=='__main__':
    r=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(tempfile.mkdtemp(dir=BASE,prefix='startup-'))
    print(r,flush=True)
    if sys.argv[1]=='init': init(r)
    elif sys.argv[1]=='verify': verify(r)
