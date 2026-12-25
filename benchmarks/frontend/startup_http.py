"""Local HTTP/1.1. Run separately from builds and the debugger."""
from startup import HERE, Path, execute, gate, json, save, session, sha, subprocess, sys, uuid


def main(r, modes):
    manifest=gate(r)
    chrome={v['browser'] for v in json.loads((r/'checks.json').read_text()).values()}
    server=subprocess.Popen(['node',HERE/'startup_server.mjs'],cwd=r,stdout=subprocess.PIPE,text=True)
    try:
        base='http://127.0.0.1:'+str(int(server.stdout.readline()))
        sizes=json.loads((r/'sizes.json').read_text())
        cli=session(r)
        try:
            def batch(mode,i,keys,encs):
                token=uuid.uuid4().hex[:10]
                plans=[dict(key=k,enc=e,run=token+'-'+str(n)) for n,(k,e) in
                       enumerate((k,e) for k in keys for e in encs)]
                args=json.dumps([base,plans,mode])
                data=execute(r,cli,(HERE/'startup_browser.js').read_text()+'\nreturn sample(page,...'+args+');')
                assert chrome=={data['version']}
                requests={}
                for line in (r/'requests.jsonl').read_text().splitlines():
                    if token not in line: continue
                    q=json.loads(line)
                    requests.setdefault(q['run'],[]).append((q['path'],q['bytes']))
                rows=data['rows']
                assert len(rows)==len(plans)*(1 if mode=='audit' else 2)
                for row in rows:
                    k,e=row['key'],row['enc']
                    row['round']=i
                    fs=sizes[k]
                    rs=row['resources']
                    names=sorted(x['file'] for x in rs)
                    assert names==sorted(set(names)) and set(names)<=set(fs)
                    if mode=='audit':
                        expected=manifest[k].copy()
                        if k=='U1/vanilla':
                            # Unreferenced static file is shipped but never requested.
                            expected.pop('profile.mjs')
                        assert dict(row['audit'])==expected and names==sorted(expected),row
                    if not row['warm']:
                        assert sorted(requests[row['run']])==sorted((k+'/'+f,fs[f][e]) for f in names),row
                    for x in rs:
                        f=x['file']
                        assert x['decoded']==fs[f]['identity'] and x['encoded']==fs[f][e],(x,fs[f])
                        assert (x['transfer']==0)==row['warm'],x
                    row['bodyBytes']=0 if row['warm'] else sum(x['encoded'] for x in rs)
                with (r/(mode+'.jsonl')).open('a') as fp:
                    for row in rows: print(json.dumps(row),file=fp)
                print(mode,i,len(rows),flush=True)
            keys=list(manifest)
            for mode in modes:
                if (r/(mode+'.done')).exists(): continue
                if mode=='audit':
                    for e in ('identity','gzip','br'): batch(mode,0,keys,[e])
                elif mode=='repeat':
                    for i in range(-3,8):
                        pair=['A02/naxus','A02/angular']
                        batch(mode,i,pair+pair[::-1] if i%2==0 else pair[::-1]+pair,['br'])
                else:
                    n=21
                    if mode=='recheck':
                        keys=[k for k in manifest if k.startswith(('A02/','A04/')) or k=='U2/naxus']
                    for i in range(-3,n):
                        offset=(i//2)%len(keys) if mode=='recheck' else i%len(keys)
                        order=keys[offset:]+keys[:offset]
                        batch(mode,i,order if i%2==0 else order[::-1],['br'])
                (r/(mode+'.done')).touch()
        finally:
            cli('close')
    finally:
        server.terminate()
        server.wait()


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(), sys.argv[2:] or ('audit','repeat','normal','probe','recheck'))
