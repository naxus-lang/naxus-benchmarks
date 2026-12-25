"""Sequential release builds. Every cycle starts in a fresh project."""
from startup import APPS, COMPILED, Path, build, gate, prepare, sha, sys, json, time
from startup_vite import FRAMEWORKS, change
from build import replace


def edit(d,a,t,step):
    if t in FRAMEWORKS:
        return change(d,a,t,step)
    nx=t=='naxus'
    which=a if a in ('A01','A03','A04') else 'A02'
    if step=='B03':
        file,before,after={
            'A01':('root.html','{{label}}','操作 {{label}}'),
            'A02':('features/search/search.html','都市名検索','都市名の検索'),
            'A03':('features/profile/profile.html','リセット','初期化'),
            'A04':('root.html','>記事<','>記事一覧<')
        }[which]
        replace(d/(file if nx else ('angular/profile.ts' if a=='A03' else 'angular/main.ts')),before,after)
    elif step=='B04':
        file,ng,before,after={
            'A01':('root-component.nx','main','"完了"','"終了"'),
            'A02':('features/search/search-component.nx','main','this.search("");' if nx else "app.search('')",
                   'this.search("京");' if nx else "app.search('京')"),
            'A03':('features/profile/profile-component.nx','profile','true });' if nx else 'true}); }','false });' if nx else 'false}); }'),
            'A04':('features/search/search-component.nx','main','this.filter("");' if nx else "query.set('')",
                   'this.filter("Store");' if nx else "query.set('Store')")
        }[which]
        replace(d/(file if nx else 'angular/'+ng+'.ts'),before,after)


def measure(r):
    manifest=gate(r)
    targets=tuple(t for t in COMPILED if 'A01/'+t in manifest)
    ref={}
    log=r/'build.jsonl'
    if log.exists():
        for row in map(json.loads,log.read_text().splitlines()):
            ref[row['key'],row['step']]=row['js']
    for i in range(-3,11):
        for j,a in enumerate(APPS if i%2==0 else APPS[::-1]):
            for t in (targets if (i+j)%2==0 else targets[::-1]):
                k=a+'/'+t
                d=r/'cycles'/str(i)/k
                if (d/'complete').exists(): continue
                if d.exists():
                    d.rename(d.with_name(t+'-interrupted-'+str(time.time_ns())))
                prepare(d,a,t)
                rows=[]
                for b in ['B01','B02','B03','B04']:
                    edit(d,a,t,b)
                    f=d/('out/release/main.mjs' if t=='naxus' else 'dist/browser/main.js' if t=='angular' else 'dist/main.js')
                    old=f.stat().st_mtime_ns if f.exists() else None
                    ms=build(d,t)
                    h=sha(f)
                    if b in ('B01','B02'):
                        assert h==manifest[k][f.name], (i,k,b,h)
                    else:
                        assert h!=rows[-1]['js']
                    assert ref.setdefault((k,b),h)==h
                    rows.append(dict(round=i,key=k,step=b,ms=ms,js=h,rewritten=old!=f.stat().st_mtime_ns))
                    if i==-3:
                        import shutil
                        dest=r/'edits'/b/k
                        dest.mkdir(parents=True,exist_ok=True)
                        shutil.copy(f,dest)
                        shutil.copy(r/'public'/k/'index.html',dest)
                with log.open('a') as fp:
                    for row in rows: print(json.dumps(row),file=fp)
                (d/'complete').touch()
        print('cycle',i,flush=True)


if __name__=='__main__':
    measure(Path(sys.argv[1]).resolve())
