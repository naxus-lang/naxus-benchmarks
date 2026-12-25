"""Production-only, JavaScript framework applications for M26.4.2."""
import json
import shutil

from build import HERE, replace

FIXTURES = HERE/'frameworks'
EXT = {'react':'jsx', 'vue':'vue', 'svelte':'svelte', 'solid':'jsx'}
FRAMEWORKS = tuple(EXT)
VITE = ['node','node_modules/vite/bin/vite.js','build']
PLUGINS = {
    'react': '',
    'vue': "import plugin from '@vitejs/plugin-vue';",
    'solid': "import plugin from 'vite-plugin-solid';",
    'svelte': "import {svelte as plugin} from '@sveltejs/vite-plugin-svelte';",
}


def setup(d,a,t,header):
    ext = EXT[t]
    components = {'A01':['Mini'],'A03':['Profile'],'A04':['Home'],
                  'U3':['City','Profile']}.get(a,['City'])
    state = a!='A01'
    files = set(components)
    if a in ('A04','U1','U2'):
        files.add('Profile')
    for name in files:
        shutil.copy(FIXTURES/t/(name+'.'+ext),d)
    if state:
        shutil.copy(FIXTURES/t/('state.svelte.js' if t=='svelte' else 'state.js'),d)
        initial = {} if a=='A03' else dict(query='')
        if a in ('A03','A04','U3'):
            initial.update(name='',city='',enabled=False,saved='',note='初期値')
        if a=='A04':
            initial.update(home=True,light=False)
        (d/'initial.json').write_text(json.dumps(initial,ensure_ascii=False))
    if 'Profile' in files:
        shutil.copy(FIXTURES/'model.js',d)
    (d/'node_modules').symlink_to(FIXTURES/'node_modules',target_is_directory=True)
    shutil.copy(FIXTURES/'package.json',d)
    plugins='[plugin()]' if PLUGINS[t] else '[]'
    (d/'vite.config.js').write_text(PLUGINS[t]+"""
export default {
  base:'./', plugins:"""+plugins+""",
  build:{rolldownOptions:{output:{entryFileNames:'main.js'}}}
};
""")
    imports=''.join(f"import {n} from './{n}.{ext}';\n" for n in components+(['Profile'] if a=='U2' else []))
    tags=''.join('<'+n+'/>' for n in components)
    entry='entry.jsx' if ext=='jsx' else 'entry.js'
    if t=='react':
        code="import React from 'react';\nimport {createRoot} from 'react-dom/client';\n"
        if state:
            code+="import {Provider} from 'react-redux';\nimport {store} from './state.js';\n"
            tags='<Provider store={store}>'+tags+'</Provider>'
        code+="createRoot(document.getElementById('app')).render("+tags+");"
    elif t=='solid':
        code="import {render} from 'solid-js/web';\nrender(()=><>"+tags+"</>, document.getElementById('app'));"
    elif t=='vue':
        code="import {createApp,h} from 'vue';\n"
        if state:
            code+="import {createPinia} from 'pinia';\n"
        code+="createApp({render:()=>["+','.join('h('+n+')' for n in components)+"]})"
        code+=(".use(createPinia())" if state else '')+".mount('#app');"
    else:
        code="import {mount} from 'svelte';\n"
        code+=''.join("mount("+n+",{target:document.getElementById('app')});\n" for n in components)
    (d/entry).write_text(imports+code)
    (d/'index.html').write_text(header+'<div id="app"></div><script type="module" src="./'+entry+'"></script></body></html>')


def change(d,a,t,step):
    if step not in ('B03','B04'):
        return
    ext=EXT[t]
    file={'A01':'Mini','A03':'Profile','A04':'Home'}.get(a,'City')
    f=d/(file+'.'+ext)
    if step=='B03':
        before,after={'Mini':('{{label}}','操作 {{label}}') if t=='vue' else
                      (('{label()}','操作 {label()}') if t=='solid' else ('{label}','操作 {label}')),
                      'Profile':('リセット','初期化'),'Home':('>記事<','>記事一覧<'),
                      'City':('都市名検索','都市名の検索')}[file]
        replace(f,before,after)
    elif file=='Profile':
        replace(d/'model.js','example && true','example && false')
    elif file=='Mini':
        replace(f,"'完了'","'終了'")
    else:
        replace(f,"set('query','')","set('query','Store')" if file=='Home' else "set('query','京')")
