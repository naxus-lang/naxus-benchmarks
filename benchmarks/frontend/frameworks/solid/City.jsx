import {createMemo,For} from 'solid-js';
import {s,set} from './state';
import data from './data.json';

export default function City(){
  const rows = createMemo(()=>data.cities.filter(city => city.includes(s.query)));
  return <main id="search">
    <h1>都市名検索</h1>
    <label>都市名 <input value={s.query} onInput={e=>set('query',e.target.value)}/></label>
    <p>検索語「{s.query}」</p><p>検索結果 {rows().length} 件</p>
    {rows().length ? <ul><For each={rows()}>{city=><li>{city}</li>}</For></ul> : <p>該当する都市はありません。</p>}
    <button onClick={()=>set('query','')}>検索条件をクリア</button>
  </main>;
}
