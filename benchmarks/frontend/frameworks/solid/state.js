import { createStore } from 'solid-js/store';
import initial from './initial.json';
export const [s,set] = createStore(initial);
