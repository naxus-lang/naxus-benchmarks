import {createSignal,For} from 'solid-js';
import {createStore,reconcile} from 'solid-js/store';
import {s,set} from './state';
import {snapshot} from './model';

function Watch(){return <span>{s.light?'ダークに変更':'ライトに変更'}</span>}
export default function Board(){
  const [label,local]=createSignal('開始'), [count,watch]=createSignal(0);
  const [rows,update]=createStore([]);
  let size=0;
  function setup(n){size=n;apply(0)}
  function apply(op){update(reconcile(snapshot(size,op),{key:'id'}))}
  function change(){local(label()==='開始'?'完了':'開始')}
  function toggle(){set('light',!s.light)}
  return <><nav>CONTROLS</nav>
    <aside><For each={Array.from({length:count()},(_,i)=>i)}>{()=> <Watch/>}</For></aside>
    <ul><For each={rows}>{r=><li><strong>{r.id}</strong><span>{r.title}</span><input/></li>}</For></ul></>
}
