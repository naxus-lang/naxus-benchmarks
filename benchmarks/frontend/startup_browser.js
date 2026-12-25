// Only the automation process loads this source. Page timestamps use the navigation time origin.
async function sample(page,base,plans,mode){
  const browser=page.context().browser(), rows=[];
  for(const {key,run,enc} of plans){
    const a=key.split('/')[0], url=base+'/'+run+'/'+enc+'/'+key+'/index.html';
    const ctx=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await ctx.newPage(), errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      p.on('response',r=>{if(!r.ok()||!r.url().startsWith(base+'/'))errors.push(r.url())});
      await p.addInitScript(({a,probe})=>{
        const info=window.startup={};
        const $=s=>document.querySelector(s);
        const ready=()=>{
          const form=()=>$('form button[type=submit]')?.disabled && $('textarea')?.value==='初期値';
          if(a==='A01')return $('button')?.textContent.trim()==='開始';
          if(a==='A03')return form();
          if(a==='A04')return document.querySelectorAll('li').length===6 && $('[data-theme=dark]') && $('li input') && $('input[type=search]');
          return document.querySelectorAll('#search li').length===3 && $('#search button') && (a!=='U3'||form());
        };
        const watcher=new MutationObserver(()=>{
          if(!info.first && document.body?.textContent.trim())info.first=performance.now();
          if(!info.dom && ready()){
            info.dom=performance.now();
            if(!probe){watcher.disconnect();return}
            info.attempt=performance.now();
            if(a==='A01')$('button').click();
            else if(a==='A03')$('form button:last-of-type').click();
            else {
              const q=$(a==='A04'?'input[type=search]':'#search input');
              q.value=a==='A04'?'Store 一覧':'京';
              q.dispatchEvent(new Event('input',{bubbles:true}));
            }
          }
          if(probe && info.attempt && (a==='A01'?$('button').textContent.trim()==='完了':
              a==='A03'?$('form input').value==='東京' && !$('form button[type=submit]').disabled:
              document.querySelectorAll('li').length===2)){
            info.response=performance.now(); watcher.disconnect();
          }
        });
        watcher.observe(document,{subtree:true,childList:true,characterData:true,attributes:true});
      },{a,probe:mode==='probe'});
      for(const warm of [false,true]){
        if(warm)await p.goto('about:blank');
        await p.goto(url,{waitUntil:'load',timeout:8000});
        await p.waitForFunction(probe=>window.startup.dom && (!probe||window.startup.response) &&
          performance.getEntriesByName('first-contentful-paint').length,mode==='probe',{timeout:4000});
        const row=await p.evaluate(()=>{
          const n=performance.getEntriesByType('navigation')[0];
          const resources=[n,...performance.getEntriesByType('resource')].map(r=>({
            file:r.name.split('/').pop(),start:r.startTime,end:r.responseEnd,encoded:r.encodedBodySize,decoded:r.decodedBodySize,transfer:r.transferSize
          }));
          return {...window.startup,html:n.responseEnd,last:Math.max(...resources.map(r=>r.end)),
            dcl:n.domContentLoadedEventEnd,fcp:performance.getEntriesByName('first-contentful-paint')[0].startTime,resources};
        });
        if(errors.length)throw Error(errors.join(','));
        rows.push({run,key,enc,warm,...row});
        if(mode==='audit'){
          if(a==='A04'){
            await p.locator('nav button').last().click();
            await p.locator('form').waitFor();
            await p.locator('nav button').first().click();
            await p.locator('li').first().waitFor();
          }
          row.audit=await p.evaluate(async()=>{
            const records=[performance.getEntriesByType('navigation')[0],...performance.getEntriesByType('resource')];
            return Promise.all(records.map(async e=>{
              const b=await (await fetch(e.name)).arrayBuffer();
              const digest=await crypto.subtle.digest('SHA-256',b);
              return [e.name.split('/').pop(),Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('')];
            }));
          });
          rows.at(-1).audit=row.audit;
          break;
        }
      }
    } catch(e){throw Error(run+' '+key+' '+String(e))} finally {await ctx.close()}
  }
  return {version:browser.version(),rows};
}
