<script>
  import {s,set} from './state.svelte.js';
  import {snapshot} from './model';
  import Watch from './Watch.svelte';
  let label=$state('開始'), count=$state(0), rows=$state.raw([]), size=0;
  function setup(n){size=n;apply(0)}
  function apply(op){rows=snapshot(size,op)}
  function watch(n){count=n}
  function change(){label=label==='開始'?'完了':'開始'}
  function toggle(){set('light',!s.light)}
</script>
<nav>CONTROLS</nav>
<aside>{#each Array(count) as _,i (i)}<Watch/>{/each}</aside>
<ul>{#each rows as r (r.id)}<li><strong>{r.id}</strong><span>{r.title}</span><input/></li>{/each}</ul>
