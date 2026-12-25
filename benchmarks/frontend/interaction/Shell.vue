<script setup>
import {useApp} from './state';
import Host from './Hosts.vue';
const s=useApp();
</script>
<template>
  <span id="witness">{{s.selected}}</span><button id="advance" @click="s.selected=3-s.selected">更新</button>
  <div id="app"><Host/></div><div v-if="s.dual" id="other"><Host/></div>
</template>
