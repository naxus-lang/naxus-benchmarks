// Supplemental S03 fixture. Six real articles; no fabricated large corpus.
async function searchRun(page,{targets,base,run,trace}){
  const browser=page.context().browser(),results=[];
  for(const target of targets){
    const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await c.newPage(),errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      await p.goto(base+'/'+run+'/br/A04/'+target+'/index.html');
      const field=p.locator('input[type=search]');
      await field.focus();
      await p.evaluate(trace=>{
        const input=document.querySelector('input[type=search]');
        const list=document.querySelector('ul');
        const results=[],frame=()=>new Promise(requestAnimationFrame);
        let current;
        input.addEventListener('input',e=>{
          const capture=performance.now();
          if(!e.isTrusted || current)throw Error('input');
          current=[e.timeStamp,capture,null];
          if(trace) performance.mark('nx-start-'+results.length);
        },true);
        function matches(){
          const i=results.length%3;
          const expected=[
            ['Store 入門','テンプレート'],
            ['テンプレート','Store 入門'],
            ['テンプレート','Store 入門','フォーム','ルーティング','依存性注入','コンポーネント']
          ][i];
          return input===document.activeElement && input.value===['Store 一覧','一覧 Store',''][i] &&
            [...document.querySelectorAll('li strong')].map(n=>n.textContent.trim()).join('|')===expected.join('|') &&
            document.querySelector('[role=status]').textContent.trim()==='検索結果 '+expected.length+' 件';
        }
        new MutationObserver(()=>{
          const dom=performance.now();
          if(current && !current[2] && matches()){
            current[2]=dom;
            if(trace) performance.mark('nx-dom-'+results.length);
          }
        }).observe(document.body,{childList:true,characterData:true,subtree:true});
        if(list.children.length!==6) throw Error('initial');
        window.record=async()=>{
          const end=performance.now()+4000;
          do{
            await frame();
            if(current?.[2] && matches()){
              results.push(current);
              current=null;
              return;
            }
          }while(performance.now()<end);
          throw Error('incomplete search '+results.length);
        };
        window.searchRows=results;
      },trace);
      const warm=6,count=trace?9:30;
      let stop;
      for(let i=0;i<warm+count;i++){
        await p.evaluate(()=>document.querySelector('input[type=search]').select());
        if(trace && i===warm) stop=await beginTrace(c,p);
        await p.waitForTimeout((run*5+i*7)%19);
        if(i%3===2) await p.keyboard.press('Backspace');
        else await p.keyboard.insertText(i%3===0?'Store 一覧':'一覧 Store');
        await p.evaluate(()=>window.record());
        if(errors.length)throw Error(errors.join(','));
        if(trace)await p.waitForTimeout(75);
      }
      if(trace)await p.waitForTimeout(150);
      const log=trace?await stop():null;
      const rows=await p.evaluate(()=>window.searchRows);
      if(rows.length!==warm+count)throw Error('missing search');
      results.push({target,id:'L08',rows,log,warm,run});
    }finally{await c.close()}
  }
  return {version:browser.version(),results};
}
