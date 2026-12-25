"""Check only the additional M26.4.2 frameworks, without collecting timings."""
import json
import shutil
import tempfile

from startup import BASE, HERE, Path, build, execute, gate, init, prepare, save, session, sha, verify
from startup_fixtures import APPS
from startup_vite import FRAMEWORKS, change
from startup_http import main as http


def check_edits(r):
    manifest=gate(r)
    fixtures={}
    for a in APPS:
        for t in FRAMEWORKS:
            d=r/'edit-input'/a/t
            prepare(d,a,t)
            build(d,t)
            last=manifest[a+'/'+t]['main.js']
            assert sha(d/'dist/main.js')==last
            for step in ('B03','B04'):
                change(d,a,t,step)
                build(d,t)
                h=sha(d/'dist/main.js')
                assert h!=last,(a,t,step)
                last=h
                key='/'.join((step,a,t))
                dest=r/'edits'/key
                shutil.copytree(d/'dist',dest)
                fixtures[key]={p.name:str(p) for p in dest.iterdir()}
    cli=session(r)
    try:
        result=execute(r,cli,(HERE/'startup_edits.js').read_text()+'\nreturn edits(page,'+json.dumps(fixtures)+');')
        assert sorted(result)==sorted(fixtures)
        save(r/'edited.json',result)
    finally:
        cli('close')


def main():
    if not __debug__:
        raise RuntimeError('Python assertions are required')
    BASE.mkdir(parents=True,exist_ok=True)
    r=Path(tempfile.mkdtemp(dir=BASE,prefix='frameworks-'))
    print(r,flush=True)
    init(r,FRAMEWORKS)
    verify(r,FRAMEWORKS)
    check_edits(r)
    http(r, ("audit",))


if __name__=='__main__':
    main()
