// No retained element handles. Track only the outgoing list/form and one child each.
async function reclaim(page,{base,t,run,gc,idle}){
  const browser=page.context().browser();
  const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await c.newPage(),errors=[],samples=[];
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('requestfailed',r=>errors.push(r.url()));
    await p.goto(base+'/'+run+'/br/A04/'+t+'/index.html');
    await p.locator('li').first().waitFor();
    const cd=await c.newCDPSession(p);
    await p.evaluate(async()=>{
      const $=s=>document.querySelector(s);
      const frame=()=>new Promise(requestAnimationFrame);
      const wait=async test=>{
        const end=performance.now()+3000;
        do{await frame();if(test())return}while(performance.now()<end);
        throw Error('screen mismatch');
      };
      Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='ライトに変更').click();
      await wait(()=>$('[data-theme=light]'));
      const refs=[[],[],[],[]];
      window.live=()=>refs.map(arr=>[arr.length,arr.filter(ref=>ref.deref()).length]);
      window.cycle=async count=>{
        for(let i=0;i<count;i++){
          for(const edit of [true,false]){
            const keys=edit?['ul','input[type=search]']:['form','textarea'];
            const old=keys.map(s=>$(s));
            if(count>0)old.forEach((el,k)=>refs[(edit?0:2)+k].push(new WeakRef(el)));
            document.querySelectorAll('nav button')[Number(edit)].click();
            await wait(()=>old.every(el=>!el.isConnected) && $('[data-theme=light]') &&
              (edit? !$('li') && $('textarea')?.value==='初期値' && $('form input')?.value==='' :
              !$('form') && document.querySelectorAll('li').length===6 && $('input[type=search]')?.value===''));
          }
        }
      };
      await window.cycle(5);
      refs.forEach(arr=>arr.length=0);
      window.clearRefs=()=>refs.forEach(arr=>arr.length=0);
    });
    let last=0;
    for(const n of [0,10,50,100]){
      if(n)await p.evaluate(count=>window.cycle(count),n-last);
      last=n;
      await p.waitForTimeout(200);
      if(gc)for(let i=0;i<2;i++)await cd.send('HeapProfiler.collectGarbage');
      const heap=await cd.send('Runtime.getHeapUsage'),dom=await cd.send('Memory.getDOMCounters');
      const live=await p.evaluate(()=>window.live());
      if(!live.every(([count])=>count===n)||errors.length)throw Error('failed '+errors);
      samples.push({n,heap,dom,live});
    }
    const delayed=[];
    if(idle){
      for(const ms of [1800,8000,0]){
        if(ms)await p.waitForTimeout(ms);
        else for(let i=0;i<2;i++)await cd.send('HeapProfiler.collectGarbage');
        delayed.push({heap:await cd.send('Runtime.getHeapUsage'),dom:await cd.send('Memory.getDOMCounters'),
                      live:await p.evaluate(()=>window.live())});
      }
      if(errors.length)throw Error(errors.join(','));
    }
    let cleared;
    if(gc){
      await p.evaluate(()=>window.clearRefs());
      for(let i=0;i<2;i++)await cd.send('HeapProfiler.collectGarbage');
      cleared={heap:await cd.send('Runtime.getHeapUsage'),dom:await cd.send('Memory.getDOMCounters')};
    }
    return {version:browser.version(),results:[{t,run,gc,samples,cleared,delayed}]};
  }finally{await c.close()}
}
