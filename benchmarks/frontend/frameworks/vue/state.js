import { defineStore } from 'pinia';
import initial from './initial.json';
export const useApp = defineStore('app', {
  state: () => ({...initial}),
  actions: { set(key,value){ this[key]=value; } }
});
