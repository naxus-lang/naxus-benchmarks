import React from 'react';
import {useApp,set} from './state';
import {valid,save,load} from './model';

export default function Profile(){
  const s = useApp();
  return <main id="profile">
    <form onSubmit={e=>save(e,s,set)}>
      <label>氏名 <input required minLength="2" maxLength="50" value={s.name} onInput={e=>set('name',e.target.value)}/></label>
      <label>都道府県 <select required value={s.city} onChange={e=>set('city',e.target.value)}>
        <option value="">選択してください</option><option value="13">東京都</option><option value="27">大阪府</option>
      </select></label>
      <label><input type="checkbox" checked={s.enabled} onChange={e=>set('enabled',e.target.checked)}/>有効</label>
      {!valid(s) && <p>氏名を2〜50文字で入力し、都道府県を選択してください。</p>}
      <button type="submit" disabled={!valid(s)}>保存</button>
      <button type="button" onClick={()=>load(set,false)}>リセット</button>
      <button type="button" onClick={()=>load(set,true)}>読み込み</button>
    </form>
    <p>保存済み {s.saved}</p><label>メモ <textarea value={s.note} onInput={e=>set('note',e.target.value)}/></label>
  </main>;
}
