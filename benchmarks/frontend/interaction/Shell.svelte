<script>
  import {s} from './state.svelte.js';
  import Host from './Hosts.svelte';
</script>
<span id="witness">{s.selected}</span><button id="advance" onclick={()=>s.selected=3-s.selected}>更新</button>
<div id="app"><Host/></div>{#if s.dual}<div id="other"><Host/></div>{/if}
