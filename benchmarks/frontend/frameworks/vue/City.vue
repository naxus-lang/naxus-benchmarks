<script setup>
import {computed} from 'vue';
import {useApp} from './state';
import data from './data.json';
const s=useApp();
const rows=computed(()=>data.cities.filter(c=>c.includes(s.query)));
</script>
<template>
  <main id="search">
    <h1>都市名検索</h1>
    <label>都市名 <input v-model="s.query"></label>
    <p>検索語「{{s.query}}」</p><p>検索結果 {{rows.length}} 件</p>
    <ul v-if="rows.length"><li v-for="city in rows" :key="city">{{city}}</li></ul>
    <p v-else>該当する都市はありません。</p>
    <button @click="s.set('query','')">検索条件をクリア</button>
  </main>
</template>
