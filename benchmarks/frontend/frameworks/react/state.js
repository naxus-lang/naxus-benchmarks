import { configureStore, createSlice } from '@reduxjs/toolkit';
import { useSelector } from 'react-redux';
import initialState from './initial.json';

const slice = createSlice({
  name:'app', initialState,
  reducers:{ write(state, {payload:[key,value]}) { state[key] = value; } }
});
export const store = configureStore({reducer:slice.reducer});
export const set = (key,value) => store.dispatch(slice.actions.write([key,value]));
export const useApp = () => useSelector(state => state);
