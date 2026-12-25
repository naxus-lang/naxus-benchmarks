<script setup>
import {computed} from 'vue';
import {useApp} from './state';
import {ranked,search} from './model';
import data from './data.json';
import Profile from './Profile.vue';
const s=useApp();
const rows=computed(()=>ranked(data.articles,s.query));
</script>
<template>
  <div :data-theme="s.light?'light':'dark'">
    <nav><button @click="s.home=true">記事</button><button @click="s.home=false">編集</button></nav>
    <button @click="s.light=!s.light">{{s.light?'ダークに変更':'ライトに変更'}}</button>
    <section v-if="s.home">
      <label>検索語 <input type="search" :value="s.query" @input="search(s.set,$event.target.value)"></label>
      <button @click="s.set('query','')">クリア</button>
      <p role="status">検索結果 {{rows.length}} 件</p>
      <ul><li v-for="row in rows" :key="row[0]"><strong>{{row[0]}}</strong><span>{{row[1]}}</span><input aria-label="行メモ"></li></ul>
    </section>
    <Profile v-else/>
  </div>
</template>
