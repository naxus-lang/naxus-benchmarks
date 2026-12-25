<script>
  import {s,set} from './state.svelte.js';
  import {valid,load,save} from './model';
</script>
<main id="profile">
  <form onsubmit={e=>save(e,s,set)}>
    <label>氏名 <input required minlength="2" maxlength="50" bind:value={s.name}></label>
    <label>都道府県 <select required bind:value={s.city}>
      <option value="">選択してください</option><option value="13">東京都</option><option value="27">大阪府</option>
    </select></label>
    <label><input type="checkbox" bind:checked={s.enabled}>有効</label>
    {#if !valid(s)}<p>氏名を2〜50文字で入力し、都道府県を選択してください。</p>{/if}
    <button type="submit" disabled={!valid(s)}>保存</button>
    <button type="button" onclick={()=>load(set,false)}>リセット</button>
    <button type="button" onclick={()=>load(set,true)}>読み込み</button>
  </form>
  <p>保存済み {s.saved}</p><label>メモ <textarea bind:value={s.note}></textarea></label>
</main>
