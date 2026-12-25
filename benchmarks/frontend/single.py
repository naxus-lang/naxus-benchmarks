"""I01-I05 on verified production artifacts. No debugger or trace in normal runs."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from startup import BASE, HERE, TARGETS, digest, execute, gate, save, session, sha
from interaction import fixture_hashes

CASES=('I01','I02-1','I03-10','I03-100','I04','I05')
ORDER=('naxus','angular','react','vue','svelte','solid','vanilla')


def read(f):
    return json.loads(f.read_text())


def prepare(r,out):
    report=read(r/'result.json')
    assert set(report['eligible'])==set(TARGETS)==set(ORDER)
    assert sha(Path(report['common']))==report['commonHash']
    assert fixture_hashes()==read(r/'fixtures.json')
    manifest=gate(r)
    boards=read(r/'boards.json')
    files={}
    for t in ORDER:
        cases=report['targets'][t]
        assert set(cases)=={'S01','S02','S03','S04','S05','S06','board','transition','integratedForm'}
        assert all(v['status']=='PASS' and v['browser']==report['browser'] for v in cases.values())
        assert sum(len(v['steps']) for v in cases.values())==215
        for app in ('board','A02','A03'):
            key=app+'/'+t
            if app=='board':
                folder={'naxus':'out/release','angular':'dist/browser','vanilla':''}.get(t,'dist')
                src=r/'boards'/t/folder
                expected=boards[t]
            else:
                src=r/'public'/key
                expected=manifest[key]
            assert digest(src)==expected
            files[key]={name:h for name,h in expected.items() if not name.startswith('.')}
            dest=out/'public'/key
            dest.mkdir(parents=True)
            for name in files[key]:
                shutil.copy(src/name,dest)
    save(out/'manifest.json',files)
    return report['browser']


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--mode',choices=['normal','trace','smoke'],default='normal')
    args=parser.parse_args()
    trace=args.mode=='trace'
    r=args.directory.resolve()
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='single-'+args.mode+'-'))
    print(out,flush=True)
    version=prepare(r,out)
    source=(HERE/'single_browser.js').read_text()
    if trace:
        source+='\n'+(HERE/'single_trace.js').read_text()
    (out/'source.js').write_text(source)
    rounds=1 if args.mode=='smoke' else 3
    count={'normal':100,'trace':34,'smoke':4}[args.mode]
    warm=10 if args.mode!='smoke' else 2
    meta=dict(input=str(r),gate=sha(r/'result.json'),browser=version,mode=args.mode,
              driver=sha(out/'source.js'),rounds=rounds,count=count,warm=warm,plans=[])
    save(out/'plan.json',meta)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        for run in range(rounds):
            cli=session(out)
            try:
                for j,id_ in enumerate(CASES):
                    app={'I04':'A02','I05':'A03'}.get(id_,'board')
                    shift=(j+run//2*3)%7
                    order=ORDER[shift:]+ORDER[:shift]
                    if run%2:
                        order=order[::-1]
                    plans=[dict(id=id_,key=app+'/'+t,target=t,warm=warm,count=count) for t in order]
                    meta['plans'].append(plans)
                    save(out/'plan.json',meta)
                    group=[]
                    for batch in ([plans[:4],plans[4:]] if trace else [plans]):
                        cfg=dict(base=base,plans=batch,seed=run*5+j,trace=trace)
                        data=execute(out,cli,source+'\nreturn measure(page,'+json.dumps(cfg)+');')
                        assert data['version']==version
                        assert [row['target'] for row in data['results']]==[b['target'] for b in batch]
                        group.extend(data['results'])
                    save(out/f'{run}-{id_}.json',group)
                    print(run,id_,'PASS',flush=True)
            finally:
                cli('close')
    finally:
        server.terminate()
        server.wait()
    save(out/'complete.json',meta)


if __name__=='__main__':
    main()
