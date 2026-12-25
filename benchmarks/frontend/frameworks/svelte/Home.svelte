<script>
  import {s,set} from './state.svelte.js';
  import {ranked,search} from './model';
  import data from './data.json';
  import Profile from './Profile.svelte';
  const rows=$derived(ranked(data.articles,s.query));
</script>
<div data-theme={s.light?'light':'dark'}>
  <nav><button onclick={()=>s.home=true}>記事</button><button onclick={()=>s.home=false}>編集</button></nav>
  <button onclick={()=>s.light=!s.light}>{s.light?'ダークに変更':'ライトに変更'}</button>
  {#if s.home}
    <section>
      <label>検索語 <input type="search" value={s.query} oninput={e=>search(set,e.target.value)}></label>
      <button onclick={()=>set('query','')}>クリア</button>
      <p role="status">検索結果 {rows.length} 件</p>
      <ul>{#each rows as row (row[0])}<li><strong>{row[0]}</strong><span>{row[1]}</span><input aria-label="行メモ"></li>{/each}</ul>
    </section>
  {:else}
    <Profile/>
  {/if}
</div>
