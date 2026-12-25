import {createMemo,For} from 'solid-js';
import {s,set} from './state';
import {ranked,search} from './model';
import data from './data.json';
import Profile from './Profile.jsx';

export default function Home(){
  const rows = createMemo(()=>ranked(data.articles,s.query));
  return <div data-theme={s.light?'light':'dark'}>
    <nav><button onClick={()=>set('home',true)}>記事</button><button onClick={()=>set('home',false)}>編集</button></nav>
    <button onClick={()=>set('light',!s.light)}>{s.light?'ダークに変更':'ライトに変更'}</button>
    {s.home ? <section>
      <label>検索語 <input type="search" value={s.query} onInput={e=>search(set,e.target.value)}/></label>
      <button onClick={()=>set('query','')}>クリア</button>
      <p role="status">検索結果 {rows().length} 件</p>
      <ul><For each={rows()}>{row=><li><strong>{row[0]}</strong><span>{row[1]}</span><input aria-label="行メモ"/></li>}</For></ul>
    </section> : <Profile/>}
  </div>;
}
