"""Independent integrated article-search run on the unchanged A04 builds."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from lists import BASE,HERE,ORDER,execute,save,session,read,sha
from startup import gate
from single_presentation import pair,distributions


def main():
    if not __debug__:
        raise RuntimeError('Python assertions required')
    root=Path(sys.argv[1]).resolve()
    verified=gate(root)
    version=read(root/'result.json')['browser']
    out=Path(tempfile.mkdtemp(dir=BASE,prefix='lists-search-'))
    print(out,flush=True)
    files={}
    for t in ORDER:
        key='A04/'+t
        files[key]=verified[key]
        shutil.copytree(root/'public'/key,out/'public'/key)
    save(out/'manifest.json',files)
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=out,stdout=subprocess.PIPE,text=True)
    observations=[]
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        for trace in (False,True):
            source=(HERE/'lists_search.js').read_text()
            if trace:
                source+='\n'+(HERE/'single_trace.js').read_text()
            (out/f'source-{trace}.js').write_text(source)
            for run,order in enumerate([ORDER,ORDER[::-1],ORDER[3:]+ORDER[:3]]):
                cli=session(out)
                try:
                    cfg=dict(targets=order,run=run,base=base,trace=trace)
                    data=execute(out,cli,source+'\nreturn searchRun(page,'+json.dumps(cfg)+');')
                    assert data['version']==version
                    save(out/f'{run}-{trace}.json',data)
                    for entry in data['results']:
                        rows=entry['rows'][entry['warm']:]
                        pairs=pair(entry) if trace else []
                        for j,(start,_,dom) in enumerate(rows):
                            item=dict(t=entry['target'],trace=trace,session=run,step=j%3)
                            if trace:
                                status,record=pairs[j]
                                item.update(status=status,**record)
                            else:
                                item['total']=dom-start
                            observations.append(item)
                    print(trace,run,'PASS',flush=True)
                finally:
                    cli('close')
    finally:
        server.terminate()
        server.wait()
    save(out/'observations.json',observations)
    result=[]
    for t in ORDER:
        for i in range(3):
            subset=[x for x in observations if x['t']==t and x['step']==i]
            row=dict(t=t,step=i)
            for metric in ['total','presentation','afterDOM']:
                values=[x[metric] for x in subset if metric in x and x.get('status','ok')=='ok']
                row[metric]=dict(n=len(values),**distributions(values))
            assert row['total']['n']==30
            result.append(row)
    save(out/'summary.json',result)


if __name__=='__main__':
    main()
