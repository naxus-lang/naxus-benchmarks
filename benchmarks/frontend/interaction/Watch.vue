<script setup>
import {useApp} from './state';
const s=useApp();
</script>
<template><span>{{s.light?'ダークに変更':'ライトに変更'}}</span></template>
