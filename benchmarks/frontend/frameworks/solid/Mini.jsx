import {createSignal} from 'solid-js';
export default function Mini(){
  const [label,setLabel] = createSignal('開始');
  return <button onClick={()=>setLabel('完了')}>{label()}</button>;
}
