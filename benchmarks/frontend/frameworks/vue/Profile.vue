<script setup>
import {useApp} from './state';
import {valid,load,save} from './model';
const s=useApp();
</script>
<template>
  <main id="profile">
    <form @submit="save($event,s,s.set)">
      <label>氏名 <input required minlength="2" maxlength="50" v-model="s.name"></label>
      <label>都道府県 <select required v-model="s.city">
        <option value="">選択してください</option><option value="13">東京都</option><option value="27">大阪府</option>
      </select></label>
      <label><input type="checkbox" v-model="s.enabled">有効</label>
      <p v-if="!valid(s)">氏名を2〜50文字で入力し、都道府県を選択してください。</p>
      <button type="submit" :disabled="!valid(s)">保存</button>
      <button type="button" @click="load(s.set,false)">リセット</button>
      <button type="button" @click="load(s.set,true)">読み込み</button>
    </form>
    <p>保存済み {{s.saved}}</p><label>メモ <textarea v-model="s.note"></textarea></label>
  </main>
</template>
