<script>
  import {s,set} from './state.svelte.js';
  import data from './data.json';
  const rows=$derived(data.cities.filter(c=>c.includes(s.query)));
</script>
<main id="search">
  <h1>都市名検索</h1>
  <label>都市名 <input bind:value={s.query}></label>
  <p>検索語「{s.query}」</p><p>検索結果 {rows.length} 件</p>
  {#if rows.length}
    <ul>{#each rows as city (city)}<li>{city}</li>{/each}</ul>
  {:else}
    <p>該当する都市はありません。</p>
  {/if}
  <button onclick={()=>set('query','')}>検索条件をクリア</button>
</main>
