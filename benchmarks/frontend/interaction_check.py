import json
from startup import session,execute,save,TARGETS
from interaction_board import FIX,SIZES


def check(r,paths,test):
    rows={}
    cli=session(r)
    try:
        for t in TARGETS:
            d=paths[t]
            files={p.name:str(p) for p in d.iterdir() if p.is_file()}
            args=json.dumps([files,test,SIZES])
            row=execute(r,cli,(FIX/'check.js').read_text()+'\nreturn check(page,...'+args+');')
            rows[t]=row
            save(r/(test+'.json'),rows)
            print(t,test,row['status'],row.get('error',''),flush=True)
    finally:
        cli('close')
    for row in rows.values():
        assert row['status']=='PASS' and len(row['steps'])==(13+14*len(SIZES) if test=='board' else 40),row
    return rows
