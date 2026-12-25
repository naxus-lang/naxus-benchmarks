<script setup>
import {ref} from 'vue';
import {useApp} from './state';
import Watcher from './Watcher.vue';
const s=useApp();
const home=ref(true);
</script>
<template>
  <div :data-theme="s.light?'light':'dark'">
    <nav><button @click="home=true">ホーム</button><button @click="home=false">紹介</button></nav>
    <button @click="s.light=!s.light">ライトに変更</button>
    <Watcher v-if="home"/>
  </div>
</template>
