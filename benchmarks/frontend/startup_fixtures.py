"""Construct production inputs outside the product and common test fixtures."""
import json
import re
import shutil

from startup_vite import FRAMEWORKS, setup
from build import COMPILER, HERE, replace

APPS = ('A01','A02','A03','A04','U1','U2','U3')
CSS = 'body{font:16px sans-serif;margin:16px}input,button,select,textarea{font:inherit}li span{margin:0 8px}[data-theme=dark]{background:#222;color:white}'
HEADER = '<!doctype html><html lang="ja"><head><meta charset="utf-8"><link rel="icon" href="data:,"><style>'+CSS+'</style></head><body>'
EX = COMPILER / 'examples'
NAV = '<nav><button (click)="list()">記事</button><button (click)="edit()">編集</button></nav>'
MINI = '<button (click)="change()">{{label}}</button>'


def nx(d, a):
    def feature(src, name):
        shutil.copytree(EX/src/'features'/name, d/'features'/name, ignore=shutil.ignore_patterns('*.js'))
    shutil.copy(EX/'store/naxus.toml', d)
    component, path, host = 'RootComponent', 'root-component', 'app'
    template, fields, imports = '', '', ''
    profile = "import { ProfileComponent } from './features/profile/profile-component.nx';\n"
    search = "import { SearchComponent } from './features/search/search-component.nx';\n"
    if a in ('A02','U1','U2','U3'):
        feature('store','search')
        s = d/'features/search'
        (s/'search-input.html').write_text((s/'search-input.html').read_text().splitlines()[0])
        f = s/'search-component.nx'
        f.write_text(re.sub(r'    for \(let i.*?\n    }|    console.log.*?;','',f.read_text(),flags=re.S))
        component, path, host = 'SearchComponent','features/search/search-component','search'
    if a not in ('A01','A02'):
        feature('forms','profile')
        f = d/'features/profile/profile.html'
        f.write_text(re.sub(r'  @if \(profile.controls.*?\n  }','',f.read_text().split('<label>検索')[0],flags=re.S))
    if a == 'A03':
        component, path, host = 'ProfileComponent','features/profile/profile-component','profile'
    if a == 'A01':
        template = MINI
        fields = 'label: string = "開始"; change(): void { this.label = "完了"; }'
    if a == 'U3':
        component, path, host = 'RootComponent','root-component','app'
        imports = search + profile
        template = '<main id="search"><app-search></app-search></main><main id="profile"><app-profile></app-profile></main>'
    if a == 'A04':
        feature('site','search')
        feature('site','appearance')
        f = d/'features/search/search.html'
        f.write_text('''<label>検索語 <input type="search" [value]="query" (valueChange)="filter($event)"></label>
<button type="button" (click)="clear()">クリア</button>
<p role="status">検索結果 {{ count }} 件</p>
<ul>@for (doc of results; track doc.id) {
<li><strong>{{ doc.title }}</strong><span>{{ doc.summary }}</span><input aria-label="行メモ"></li>
}</ul>''')
        imports = search + profile + """import { Store } from '@naxus/store/store';
import { AppearanceComponent } from './features/appearance/appearance-component.nx';
import { AppearanceState } from './features/appearance/appearance-state.nx';
"""
        template = '<div [attr.data-theme]="theme">'+NAV+'''<app-appearance></app-appearance>
@if (home) { <app-search></app-search> } @else { <main id="profile"><app-profile></app-profile></main> }</div>'''
        fields = '''home: boolean = true;
  list(): void { this.home = true; }
  edit(): void { this.home = false; }
  theme: string = "dark";
  constructor(private appearance: Store<AppearanceState>) {}
  onInit(): void { this.appearance.select(AppearanceState.theme).subscribe(this, value => this.applyTheme(value)); }
  applyTheme(value: string): void { this.theme = value; }'''
    if template:
        (d/'root.html').write_text(template)
        (d/'root-component.nx').write_text(imports+'@Component({ selector: "app-root", templateUrl: "./root.html" })\nclass RootComponent {\n  '+fields+'\n}\n')
    main = (EX/'store/main.nx').read_text().replace('SearchComponent',component).replace('features/search/search-component',path).replace('"search"','"'+host+'"')
    (d/'main.nx').write_text((profile if a == 'U2' else '')+main)
    (d/'index.html').write_text(HEADER+f'<main id="{host}"></main><script type="module" src="./main.mjs"></script></body></html>')


def angular(d,a):
    (d/'node_modules').symlink_to(HERE/'node_modules',target_is_directory=True)
    for f in ('package.json','angular.json'):
        shutil.copy(HERE/f,d)
    replace(d/'angular.json','"enabled": false','"enabled": true, "environment": "all"')
    src = d/'angular'
    src.mkdir()
    shutil.copy(HERE/'angular/tsconfig.json',src)
    (src/'index.html').write_text(HEADER+'<app-root id="app"></app-root></body></html>')
    main = (HERE/'angular/main.ts').read_text()
    blocks = main.split('@Component(')
    city = '@Component('+blocks[1].replace('<main id="search">','<main id="search"><h1>都市名検索</h1>')
    form = '@Component('+blocks[2].replace('class Profile','export class Profile')
    home = '@Component('+blocks[3].split('    <div class="choices">')[0]+ '`\n})\nclass Home {'+blocks[3].split('class Home {')[1].split('  constructor()')[0]+'}\n'
    home = home.replace('  selected = signal(0);','').replace('  app = inject(Facade);','')
    ng = blocks[0].splitlines()
    code = ng[0]+'\n'+ng[1]+'\n'
    deps, body, fields = [], MINI, 'label = "開始"; change(){ this.label = "完了"; }'
    providers = 'provideZonelessChangeDetection()'
    if a != 'A01':
        code += ng[4]+'\n'+ng[6]+'\n'
        state = (HERE/'angular/state.ts').read_text()
        state = re.sub(r'export class SelectExample.*?(?=export class Toggle)|  @Action\(SelectExample\).*?(?=  @Action\(Toggle)|^  (selected:|@Selector\(\) static current|current =|deliveries =|nextOwner =|select\().*?\n','',state,flags=re.S|re.M)
        state = state.replace('selected: 1, ','')
        if a != 'A04':
            state = re.sub(r'^export class Toggle.*?\n|^  (light:|@Selector\(\) static light|light =|toggle\(|@Action\(Toggle\)).*?\n','',state,flags=re.M|re.S).replace('light: false, ','')
        if a in ('A03','A04'):
            state = re.sub(r'export class SetQuery.*?\n}|^  (query:|@Action\(SetQuery|search\(|@Selector\(\) static keyword|@Selector\(\) static cities|query =|cities =).*?\n|^import data.*?\n','',state,flags=re.S|re.M).replace("query: '', ",'')
        else:
            code += city
            deps, body = ['City'], '<city-search/>'
        fields = ''
        plugin = ''
        if a != 'A02':
            (src/'profile.ts').write_text(ng[0]+'\n'+ng[3]+'\n'+ng[5]+'\n'+form)
        if a not in ('A02','U1','U2'):
            code += ng[5]+"\nimport {Profile} from './profile';\n"
            deps.append('Profile')
            body = (body if a == 'U3' else '')+'<profile-form/>'
            plugin = ', withNgxsFormPlugin()'
        else:
            state = re.sub(r'^  profile:.*?\n','',state,flags=re.M).replace(", profile: {model: {name: '', city: '', enabled: false}}",'')
            if a == 'U2':
                code += "import {Profile} from './profile';\n"
        if a == 'A04':
            code += ng[7]+'\n'+home
            deps.append('Home')
            body = '''<div [attr.data-theme]="app.light() ? 'light' : 'dark'">'''+NAV+'''<button (click)="app.toggle()">{{app.light() ? 'ダークに変更' : 'ライトに変更'}}</button>
@if (home()) { <article-home/> } @else { <profile-form/> }</div>'''
            fields = 'app=inject(Facade); home=signal(true); list(){this.home.set(true)} edit(){this.home.set(false)}'
        (src/'state.ts').write_text(state)
        providers += ', provideStore([AppState]'+plugin+')'
    code += "@Component({selector:'app-root',changeDetection:ChangeDetectionStrategy.OnPush, imports:["+','.join(deps)+"],template:`"+body+"`})\nclass App {"+fields+"}\nbootstrapApplication(App,{providers:["+providers+"]});\n"
    (src/'main.ts').write_text(code)


def vanilla(d,a):
    js = (HERE/'vanilla/main.mjs').read_text()
    code = js[js.index('function element'):js.index('function city')]
    form = js[js.index('function forms'):js.index('function state')].replace('document.body','rootHost')
    code += "const rootHost=document.querySelector('#app');\n"
    if a == 'A01':
        code += "const b=element(rootHost,'button','開始');b.onclick=()=>{b.textContent='完了'};"
    if a in ('A02','U1','U2','U3','A04'):
        code = js.splitlines()[0]+'\n'+code
    if a in ('A02','U1','U2','U3'):
        code += js[js.index('function city'):js.index('function forms')].replace('document.body','rootHost').replace("root.id = 'search';","root.id = 'search';element(root,'h1','都市名検索');")+'city();\n'
    if a in ('U1','U2'):
        (d/'profile.mjs').write_text('export '+form)
        if a == 'U2':
            code = "import {forms} from './profile.mjs';\n"+code
    if a in ('A03','U3'):
        code += form+'forms();'
    if a == 'A04':
        code += js[js.index('function state'):js.index('const example')]
        code += js[js.index('function home'):js.index('  const choices')].replace('  const owner = ++sequence;','')+'}\n'
        code += form.replace('element(rootHost,','element(content,')+"""
const wrap=element(rootHost,'div'), nav=element(wrap,'nav');
const list=element(nav,'button','記事'), edit=element(nav,'button','編集');
const toggle=element(wrap,'button'), content=element(wrap,'div');
theme.subscribe(id=>{wrap.dataset.theme=id===1?'dark':'light';toggle.textContent=id===1?'ライトに変更':'ダークに変更'});
toggle.onclick=theme.toggle;
list.onclick=()=>{if(!content.querySelector('ul')){content.replaceChildren();home(content)}};
edit.onclick=()=>{if(!content.querySelector('form')){content.replaceChildren();forms()}};
home(content);
"""
    (d/'main.mjs').write_text(code)
    (d/'index.html').write_text(HEADER+'<div id="app"></div><script type="module" src="./main.mjs"></script></body></html>')


def prepare(d,a,t):
    d.mkdir(parents=True)
    if t != 'naxus' and a not in ('A01','A03'):
        key = 'articles' if a == 'A04' else 'cities'
        (d/'data.json').write_text(json.dumps({key:json.loads((HERE/'data.json').read_text())[key]},ensure_ascii=False))
    if t in FRAMEWORKS:
        return setup(d,a,t,HEADER)
    {'angular':angular,'naxus':nx,'vanilla':vanilla}[t](d,a)
