import {createEffect,createSignal,For,Show} from 'solid-js';
import {s,set} from './state';
import {ranked} from './model';
import data from './data.json';

let owner=0;
function Home(){
  const id=++owner;
  const [q,query]=createSignal('');
  createEffect(()=>console.log(1000+id*10+s.selected));
  return <section>
    <input type="search" value={q()} onInput={e=>query(e.target.value)}/>
    <ul><For each={ranked(data.articles,q())}>{row=><li>{row[0]}</li>}</For></ul>
    <div class="choices"><button disabled={s.selected===1}>関数</button>
      <button disabled={s.selected===2} onClick={()=>set('selected',2)}>クラス</button></div>
  </section>
}
function Host(){
  const [home,show]=createSignal(true);
  return <div data-theme={s.light?'light':'dark'}>
    <nav><button onClick={()=>show(true)}>ホーム</button><button onClick={()=>show(false)}>紹介</button></nav>
    <button onClick={()=>set('light',!s.light)}>ライトに変更</button>
    <Show when={home()}><Home/></Show>
  </div>
}
export default function App(){
  return <><span id="witness">{s.selected}</span><button id="advance" onClick={()=>set('selected',3-s.selected)}>更新</button>
    <div id="app"><Host/></div><Show when={s.dual}><div id="other"><Host/></div></Show></>
}
