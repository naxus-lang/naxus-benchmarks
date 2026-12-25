<script setup>
import {ref} from 'vue';
import {useApp} from './state';
import {snapshot} from './model';
import Watch from './Watch.vue';
const s=useApp(),label=ref('開始'),count=ref(0),rows=ref([]);
let size=0;
function setup(n){size=n;apply(0)}
function apply(op){rows.value=snapshot(size,op)}
function watch(n){count.value=n}
function change(){label.value=label.value==='開始'?'完了':'開始'}
function toggle(){s.set('light',!s.light)}
</script>
<template>
  <nav>CONTROLS</nav>
  <aside><Watch v-for="i in count" :key="i"/></aside>
  <ul><li v-for="r in rows" :key="r.id"><strong>{{r.id}}</strong><span>{{r.title}}</span><input/></li></ul>
</template>
