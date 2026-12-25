// Materialize one complete snapshot per operation from the fixed baseline.
export function snapshot(n,op){
  const rows=[];
  if(op===2) rows.push({id:n,title:'A'});
  for(let i=0;i<n;i++){
    if(op===3 && i===n/2) continue;
    let id=i;
    if(op===6 || (op===5 && (i===0 || i===n-1))) id=n-1-i;
    const changed=(op===4 && i===n/2) || (op===7 && i%10===0);
    rows.push({id,title:changed?'B':'A'});
  }
  if(op===1) rows.push({id:n,title:'A'});
  return rows;
}
