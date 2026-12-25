// No sample array or weak reference is stored in the target page.
async function endurance(page,{base,t,run,paced,points}){
  const browser=page.context().browser();
  const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await c.newPage(),errors=[],samples=[];
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('requestfailed',r=>errors.push(r.url()));
    await p.goto(base+'/'+run+'/br/A04/'+t+'/index.html');
    await p.locator('li').first().waitFor();
    const cd=await c.newCDPSession(p);
    await p.evaluate(async paced=>{
      const $=s=>document.querySelector(s);
      const frame=()=>new Promise(requestAnimationFrame);
      const channel=new MessageChannel();
      let ready;
      channel.port1.onmessage=()=>{const f=ready;ready=null;f()};
      const task=()=>new Promise(resolve=>{ready=resolve;channel.port2.postMessage(0)});
      Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='ライトに変更').click();
      for(let i=0;i<60&&!$('[data-theme=light]');i++)await frame();
      const nav=document.querySelectorAll('nav button');
      window.cycle=async n=>{
        for(let i=0;i<n;i++){
          for(const edit of [true,false]){
            const old=$(edit?'ul':'form');
            if(!old)throw Error('old');
            nav[Number(edit)].click();
            await (paced?frame():task());
            for(let j=0;j<60&&old.isConnected;j++)await frame();
            if(old.isConnected || !$('[data-theme=light]') || (edit?
              $('li') || $('textarea')?.value!=='初期値' || $('form input')?.value!=='' :
              $('form') || document.querySelectorAll('li').length!==6 || $('input[type=search]')?.value!==''))throw Error('transition');
          }
        }
        await frame();await frame();
      };
      await window.cycle(5);
    },paced);
    let last=0;
    const start=Date.now();
    for(const n of points){
      await p.evaluate(count=>window.cycle(count),n-last);
      last=n;
      await p.waitForTimeout(200);
      const before=await cd.send('Runtime.getHeapUsage');
      for(let i=0;i<2;i++)await cd.send('HeapProfiler.collectGarbage');
      const heap=await cd.send('Runtime.getHeapUsage'),dom=await cd.send('Memory.getDOMCounters');
      if(errors.length)throw Error(errors.join(','));
      samples.push({n,before,heap,dom,elapsed:Date.now()-start});
    }
    return {version:browser.version(),results:[{t,run,paced,samples}]};
  }finally{await c.close()}
}
