<script>let owner=0;</script>
<script setup>
import {ref,watch} from 'vue';
import {useApp} from './state';
import {ranked} from './model';
import data from './data.json';
const s=useApp(), q=ref(''), id=++owner;
watch(()=>s.selected,v=>console.log(1000+id*10+v),{immediate:true});
</script>
<template>
  <input type="search" v-model="q"/>
  <ul><li v-for="[name] in ranked(data.articles,q)" :key="name">{{name}}</li></ul>
  <div class="choices"><button :disabled="s.selected===1">関数</button>
    <button :disabled="s.selected===2" @click="s.selected=2">クラス</button></div>
</template>
