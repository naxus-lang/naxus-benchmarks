<script setup>
import {ref} from 'vue';
const label=ref('開始');
</script>
<template><button @click="label='完了'">{{label}}</button></template>
