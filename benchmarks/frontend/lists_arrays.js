// Additional isolated builder drill. The original active size is set by the app.
// Batch calls to reduce quantization. Keep allocations observable via last + checksum.
async function builders(page,{base,targets,sizes,run}){
  const browser=page.context().browser(),rows=[];
  for(const t of targets){
    const context=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await context.newPage(),errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      await p.goto(base+'/batch'+run+'/br/board/'+t+'/index.html');
      for(const n of sizes){
        await p.locator('nav').getByText('N'+n,{exact:true}).click();
        await p.waitForFunction(n=>document.querySelector('ul')?.children.length===n,n);
        const values=await p.evaluate(({n,run})=>{
          const make=window.listMake;
          const reps=Math.max(12,Math.ceil(120000/n));
          const result=[];
          for(let j=0;j<7;j++){
            const op=1+(j+run*2)%7;
            const expected=n+(op===1||op===2?1:op===3?-1:0);
            const calls=[];
            for(let i=0;i<6;i++){
              let checksum=0,rows;
              const start=performance.now();
              for(let k=0;k<reps;k++){
                rows=make(n,op);
                checksum+=rows.length;
              }
              const elapsed=performance.now()-start;
              window.lastSnapshot=rows;
              if(checksum!==reps*expected) throw Error('array count');
              for(let i=0;i<expected;i++){
                const row=rows[i];
                const id=Number(row.id??row[0]),title=row.title??row[1];
                let key=i;
                if(op===2) key=i?i-1:n;
                if(op===3 && i>=n/2) key++;
                if(op===6 || (op===5 && (i===0 || i===n-1))) key=n-1-i;
                const changed=(op===4 && i===n/2) || (op===7 && i%10===0);
                if(id!==key || title!==(changed?'B':'A')) throw Error('array value '+[op,i]);
              }
              if(i) calls.push(elapsed/reps);
            }
            result.push({op,n,reps,calls});
          }
          return result;
        },{n,run});
        if(errors.length) throw Error(errors.join(','));
        rows.push(...values.map(x=>({...x,run,t})));
      }
    }finally{await context.close()}
  }
  return {browser:browser.version(),rows};
}
