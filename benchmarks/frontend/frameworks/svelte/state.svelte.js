import initial from './initial.json';
export const s = $state({...initial});
export function set(key,value){ s[key]=value; }
