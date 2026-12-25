"""Measure only the actual snapshot builders, without committing their results."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import shutil
import csv
from lists import gate,session,save,sha,execute,BASE,HERE,ORDER,SIZES
from single_report import distributions


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    r=Path(sys.argv[1]).resolve()
    version=gate(r)
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='lists-array-'))
    print(out,flush=True)
    shutil.copytree(r/'public',out/'public')
    shutil.copy(r/'manifest.json',out)
    source=(HERE/'lists_arrays.js').read_text()
    (out/'source.js').write_text(source)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    rows=[]
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        for run,order in enumerate([ORDER,ORDER[::-1],ORDER[3:]+ORDER[:3]]):
            cli=session(out)
            try:
                cfg=json.dumps(dict(base=base,targets=order,sizes=SIZES,run=run))
                data=execute(out,cli,source+'\nreturn builders(page,'+cfg+');')
                assert data['browser']==version and len(data['rows'])==196
                rows.extend(data['rows'])
                save(out/f'{run}.json',data)
                print(run,'PASS',flush=True)
            finally:
                cli('close')
    finally:
        server.terminate()
        server.wait()
    with (out/'summary.csv').open('w',newline='') as f:
        csvout=csv.writer(f)
        csvout.writerow(['size','case','target','p50_us','p75_us','p90_us','p95_us','max_us'])
        for n in SIZES:
            for op in range(1,8):
                for t in ORDER:
                    times=[v*1000 for d in rows if (d['n'],d['op'],d['t'])==(n,op,t) for v in d['calls']]
                    assert len(times)==15
                    csvout.writerow([n,'L0'+str(op),t,*distributions(times).values()])
    save(out/'complete.json',dict(browser=version,source=sha(out/'source.js'),checks=str(r)))


if __name__=='__main__':
    main()
