import React,{useState} from 'react';
import {useSelector} from 'react-redux';
import {store,set} from './state';
import {snapshot} from './model';

function Watch(){
  const light=useSelector(s=>s.light);
  return <span>{light?'ダークに変更':'ライトに変更'}</span>
}
export default function Board(){
  const [label,local]=useState('開始'), [count,watch]=useState(0);
  const [rows,update]=useState([]), [size,resize]=useState(0);
  function setup(n){resize(n);update(snapshot(n,0))}
  function apply(op){update(snapshot(size,op))}
  function change(){local(label==='開始'?'完了':'開始')}
  function toggle(){set('light',!store.getState().light)}
  return <><nav>CONTROLS</nav>
    <aside>{Array.from({length:count},(_,i)=><Watch key={i}/>)}</aside>
    <ul>{rows.map(r=><li key={r.id}><strong>{r.id}</strong><span>{r.title}</span><input/></li>)}</ul></>
}
