"""Full keyed-row preflight, including both snapshot paths."""
import json
import tempfile
from pathlib import Path
import sys
from lists_fixture import setup,oracle,SIZES
from startup import BASE,save,session,execute,sha,TARGETS

def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='lists-check-'))
    print(out,flush=True)
    version=setup(Path(sys.argv[1]).resolve(),out)
    code=oracle()
    (out/'oracle.js').write_text(code)
    checks={}
    cli=session(out)
    try:
        for t in TARGETS:
            folder=out/'public/board'/t
            files={p.name:str(p) for p in folder.iterdir()}
            args=json.dumps([files,'board',SIZES])
            row=execute(out,cli,code+'\nreturn check(page,...'+args+');')
            print(t,row['status'],row.get('error',''),flush=True)
            checks[t]=row
            save(out/'checks.json',checks)
            assert row['browser']==version and row['status']=='PASS' and len(row['steps'])==125,row
    finally:
        cli('close')
    save(out/'passed.json',{name:sha(out/name) for name in ('manifest.json','origin.json','checks.json','oracle.js')})

if __name__=='__main__':
    main()
