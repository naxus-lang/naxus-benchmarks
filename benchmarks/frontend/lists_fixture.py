"""Instrument only the isolated, hash-checked M26.4.3 board copies."""
import re
from single import prepare, read, save, digest, ORDER, sha, HERE
from build import replace
from interaction_board import SIZES

# Keep the native array generator. For the prepared path, produce each fresh
# snapshot before dispatch, never reuse one that a store could have mutated.
WRAPPER="""{
  globalThis.listMake=LIST_MAKE;
  const p=globalThis.listProbe;
  if(!p || !op) return LIST_MAKE(n,op);
  p.begin=performance.now();
  const data=p.prepared || LIST_MAKE(n,op);
  p.generated=performance.now();
  p.assigned=p.generated;
  p.calls++;
  return data;
}"""


def instrument(folder,t):
    if t=='naxus':
        file=folder/'main.mjs'
        text=file.read_text()
        start='function m107(c,v108) {'
        end='c.v3=nxValueCopy(v270);'
        body=text.split(start)[1].split(end)[0]
        code=start+"""
globalThis.listMake=(_n,op)=>listMake(c,BigInt(op));
const p=globalThis.listProbe;
if(!p || !v108){ c.v3=nxValueCopy(listMake(c,v108)); return; }
p.begin=performance.now();
const rows=p.prepared || listMake(c,v108);
p.generated=performance.now();
c.v3=nxValueCopy(rows);
p.assigned=performance.now();
p.calls++;
}
function listMake(c,v108) {"""+body+"return v270;"
        replace(file,start+body+end,code)
    else:
        file=folder/('model.js' if t=='vanilla' else 'main.js')
        text=file.read_text()
        if t=='vanilla':
            head='function snapshot(n,op)'
        else:
            matches=re.findall(r'function [\w$]+\(e,t\)(?=\{let n=\[\];t===2&&n.push\(\{id:e,title:)',text)
            assert len(matches)==1,(t,matches)
            head=matches[0]
        name=head.split('(')[0]
        replace(file,head,name+'(n,op)'+WRAPPER.replace('LIST_MAKE','listMake')+
                '\n'+head.replace(name,'function listMake'))
    file=folder/'index.html'
    replace(file,'</style>','nav{position:sticky;top:0;z-index:2;background:white}nav button{outline:none;background:#eee;border:1px solid #888}</style>')


def setup(source,out):
    version=prepare(source,out)
    manifest=read(out/'manifest.json')
    for t in ORDER:
        key='board/'+t
        folder=out/'public'/key
        instrument(folder,t)
        manifest[key]=digest(folder)
    save(out/'manifest.json',manifest)
    save(out/'origin.json',dict(source=str(source),result=sha(source/'result.json'),
         boards=sha(source/'boards.json'),manifest=sha(out/'manifest.json'),browser=version))
    return version


def oracle():
    code=(HERE/'interaction/check.js').read_text()
    start=code.index("      for(const n of sizes)")
    end=code.index("\n    }else{",start)
    cases=code[start:end].replace("          await press('L0'+op);","""          await p.evaluate(({op,n,ready})=>{
            window.listProbe={calls:0,prepared:ready?window.listMake(n,op):null};
          },{op,n,ready});
          await press('L0'+op);""").replace("          await assertView('L0'+op+'/'+n,rows,{n,op});","""          await assertView((ready?'ready':'fresh')+'/L0'+op+'/'+n,rows,{n,op});
          await p.evaluate(()=>{
            const {calls,begin,generated,assigned}=window.listProbe;
            if(calls!==1 || !(begin<=generated && generated<=assigned)) throw Error('array boundary');
            window.listProbe=null;
          });""")
    return code[:start]+'      for(const ready of [false,true]){\n'+cases+'\n      }'+code[end:]
