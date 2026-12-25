"""Diagnostic A04 copies only. No logging or test subscriptions in timing builds."""
from interaction_app import fixture
from build import replace
from startup_vite import EXT


def naxus(d):
    (d/'features/sequence.nx').write_text('''class Sequence {
  private last: int;
  next(): int { this.last = this.last + 1; return this.last; }
}
''')
    for name in ('search','profile'):
        file=d/f'features/{name}/{name}-component.nx'
        replace(file,'import { Store }',"""import { Sequence } from '../sequence.nx';
import { AppearanceState } from '../appearance/appearance-state.nx';
import { Store }""")
        replace(file,'constructor(','''owner: int = 0;
  receive(light: boolean): void {
    if (light) { console.log(1000 + this.owner * 10 + 2); }
    else { console.log(1000 + this.owner * 10 + 1); }
  }
  constructor(private seq: Sequence, private shared: Store<AppearanceState>, ''')
        if name=='profile':
            replace(file,'  save(value:', '  onInit(): void {}\n  save(value:')
        replace(file,'onInit(): void {','''onInit(): void {
    this.owner = this.seq.next();
    this.shared.select(AppearanceState.isLight).subscribe(this, light => this.receive(light));
  ''')


def angular(d):
    (d/'angular/listener.ts').write_text("""import {inject} from '@angular/core';
import {takeUntilDestroyed} from '@angular/core/rxjs-interop';
import {Store} from '@ngxs/store';
import {AppState} from './state';
let serial=0;
export function listen(){
  const id=++serial;
  inject(Store).select(AppState.light).pipe(takeUntilDestroyed()).subscribe(
    light=>console.log(1000+id*10+(light?2:1)));
}
""")
    for file,cls in [('main','Home'),('profile','Profile')]:
        f=d/f'angular/{file}.ts'
        replace(f,'@Component({\n',"import {listen} from './listener';\n@Component({\n")
        replace(f,'class '+cls+' {','class '+cls+' {\n  constructor(){listen();}')


def vanilla(d):
    file=d/'main.mjs'
    replace(file,'const theme = state(1);','''const theme = state(1);
let serial=0,release;
function listen(){
  const id=++serial;
  release=theme.subscribe(value=>console.log(1000+id*10+value));
}''')
    for name in ('home(main)','forms()'):
        replace(file,'function '+name+' {','function '+name+' {\n  listen();')
    for name in ('home(content)','forms()'):
        replace(file,'content.replaceChildren();'+name,'release();content.replaceChildren();'+name)


WATCH={
'react':"""import React,{useEffect} from 'react';
import {store} from './state';
let serial=0;
export default function Listener(){
  useEffect(()=>{
    const id=++serial;
    let last;
    function notify(){
      const v=store.getState().light;
      if(last!==v) console.log(1000+id*10+(v?2:1));
      last=v;
    }
    notify();
    return store.subscribe(notify);
  },[]);
  return null;
}
""",
'solid':"""import {createEffect} from 'solid-js';
import {s} from './state';
let serial=0;
export default function Listener(){
  const id=++serial;
  createEffect(()=>console.log(1000+id*10+(s.light?2:1)));
  return null;
}
""",
'vue':"""<script>let serial=0;</script>
<script setup>
import {watch} from 'vue';
import {useApp} from './state';
const s=useApp(),id=++serial;
watch(()=>s.light,v=>console.log(1000+id*10+(v?2:1)),{immediate:true});
</script>
<template><span hidden></span></template>
""",
'svelte':"""<script module>let serial=0;</script>
<script>
import {s} from './state.svelte.js';
const id=++serial;
$effect(()=>{console.log(1000+id*10+(s.light?2:1))});
</script>
"""
}


def diagnostic(d,a,t):
    fixture(d,a,t)
    if t not in WATCH:
        return {'naxus':naxus,'angular':angular,'vanilla':vanilla}[t](d)
    ext=EXT[t]
    (d/('Listener.'+ext)).write_text(WATCH[t])
    for screen in ('Home','Profile'):
        f=d/(screen+'.'+ext)
        source=f.read_text()
        pos=source.index('import ')
        tag='<section' if screen=='Home' else '<main'
        end=source.index('>',source.index(tag))+1
        f.write_text(source[:pos]+f"import Listener from './Listener.{ext}';\n"+source[pos:end]+
                     '<Listener/>'+source[end:])
