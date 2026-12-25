import React,{useEffect,useState} from 'react';
import {useApp,set,store} from './state';
import {ranked} from './model';
import data from './data.json';

let owner=0;
function Home(){
  const {selected}=useApp();
  const [q,query]=useState('');
  useEffect(()=>{
    const id=++owner;
    let previous;
    function notify(){
      const value=store.getState().selected;
      if(value!==previous) console.log(1000+id*10+value);
      previous=value;
    }
    notify();
    return store.subscribe(notify);
  },[]);
  return <section>
    <input type="search" value={q} onInput={e=>query(e.target.value)}/>
    <ul>{ranked(data.articles,q).map(([name])=><li key={name}>{name}</li>)}</ul>
    <div className="choices"><button disabled={selected===1}>関数</button>
      <button disabled={selected===2} onClick={()=>set('selected',2)}>クラス</button></div>
  </section>
}
function Host(){
  const [home,show]=useState(true);
  const {light}=useApp();
  return <div data-theme={light?'light':'dark'}>
    <nav><button onClick={()=>show(true)}>ホーム</button><button onClick={()=>show(false)}>紹介</button></nav>
    <button onClick={()=>set('light',!light)}>ライトに変更</button>
    {home && <Home/>}
  </div>
}
export default function App(){
  const {selected,dual}=useApp();
  return <><span id="witness">{selected}</span><button id="advance" onClick={()=>set('selected',3-selected)}>更新</button>
    <div id="app"><Host/></div>{dual && <div id="other"><Host/></div>}</>
}
