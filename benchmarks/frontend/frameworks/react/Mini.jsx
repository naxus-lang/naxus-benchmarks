import React, {useState} from 'react';
export default function Mini(){
  const [label,setLabel] = useState('開始');
  return <button onClick={()=>setLabel('完了')}>{label}</button>;
}
