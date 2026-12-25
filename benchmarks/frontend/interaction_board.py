"""Generate production builds with keyed rows and native state subscriptions."""
import shutil
from startup import TARGETS, build, prepare, digest, save
from startup_vite import EXT
from interaction_hosts import FIX

SIZES = (6,100,1000,10000)


def controls(t):
    buttons = []
    def add(name, label, n=None):
        args = '' if n is None else str(n)
        if t=='naxus' and name=='setup':
            args += ','+str(n//2)
        call = name+'('+args+')'
        if t in ('angular','naxus'):
            attr = '(click)="'+call+'"'
        elif t=='vue':
            attr = '@click="'+call+'"'
        elif t=='vanilla':
            attr = 'data-action="'+name+':'+args+'"'
        else:
            attr = ('onclick' if t=='svelte' else 'onClick')+'={()=>'+call+'}'
        buttons.append('<button '+attr+'>'+label+'</button>')
    add('change',{'vanilla':'開始','solid':'{label()}','react':'{label}','svelte':'{label}'}.get(t,'{{label}}'))
    add('toggle','toggle')
    for n in (1,10,100):
        add('watch','W'+str(n),n)
    for n in SIZES:
        add('setup','N'+str(n),n)
    for op in range(1,8):
        add('apply','L0'+str(op),op)
    return ''.join(buttons)


def board(d,t):
    prepare(d,'A04',t)
    if t=='naxus':
        shutil.copy(FIX/'root.nx',d/'root-component.nx')
        (d/'features/appearance/appearance.html').write_text('<span>{{label}}</span>')
        (d/'root.html').write_text('<nav>'+controls(t)+'''</nav>
<aside>@for (w of watchers; track w.id) {<app-appearance></app-appearance>}</aside>
<ul>@for (r of rows; track r.id) {<li><strong>{{r.id}}</strong><span>{{r.title}}</span><input></li>}</ul>''')
    else:
        src = d
        if t=='angular':
            src = d/'angular'
            model = (FIX/'model.js').read_text().replace('snapshot(n,op)','snapshot(n:number,op:number)')
            (src/'model.ts').write_text(model)
            template,entry = 'board.ts','main.ts'
        else:
            shutil.copy(FIX/'model.js',d)
            template,entry = 'vanilla.js','main.mjs'
            if t in EXT:
                ext = EXT[t]
                template = ('SolidBoard' if t=='solid' else 'Board')+'.'+ext
                entry = 'Home.'+ext
                if t in ('vue','svelte'):
                    shutil.copy(FIX/('Watch.'+ext),d)
        (src/entry).write_text((FIX/template).read_text().replace('CONTROLS',controls(t)))
    if t!='vanilla':
        build(d,t)
    if t=='naxus':
        shutil.copy(d/'index.html',d/'out/release')
        return d/'out/release'
    return d if t=='vanilla' else d/('dist/browser' if t=='angular' else 'dist')


def boards(r):
    paths={}
    for t in TARGETS:
        paths[t] = board(r/'boards'/t,t)
        print(t,'built',flush=True)
    save(r/'boards.json',{t:digest(p) for t,p in paths.items()})
    return paths
