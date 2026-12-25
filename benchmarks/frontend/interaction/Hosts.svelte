<script module>let owner=0;</script>
<script>
  import {s} from './state.svelte.js';
  import {ranked} from './model';
  import data from './data.json';
  let home=$state(true), q=$state('');
  $effect(()=>{
    if(!home) return;
    const id=++owner;
    $effect(()=>{console.log(1000+id*10+s.selected)});
  });
</script>
<div data-theme={s.light?'light':'dark'}>
  <nav><button onclick={()=>home=true}>ホーム</button><button onclick={()=>{home=false;q=''}}>紹介</button></nav>
  <button onclick={()=>s.light=!s.light}>ライトに変更</button>
  {#if home}
    <input type="search" bind:value={q}/>
    <ul>{#each ranked(data.articles,q) as [name] (name)}<li>{name}</li>{/each}</ul>
    <div class="choices"><button disabled={s.selected===1}>関数</button>
      <button disabled={s.selected===2} onclick={()=>s.selected=2}>クラス</button></div>
  {/if}
</div>
