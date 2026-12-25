// Separate test of removing rows from a live page. No screen switch.
async function shrink(page,{base,t,run}){
  const browser=page.context().browser();
  const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await c.newPage(),errors=[],samples=[];
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('requestfailed',r=>errors.push(r.url()));
    await p.goto(base+'/'+run+'/br/board/'+t+'/index.html');
    await p.locator('nav button').first().waitFor();
    const cd=await c.newCDPSession(p);
    await p.evaluate(()=>{
      const frame=()=>new Promise(requestAnimationFrame);
      const list=document.querySelector('ul');
      let refs=[];
      window.changeSize=async n=>{
        const buttons=Array.from(document.querySelectorAll('nav button'));
        if(n===6 && list.children.length===10000){
          refs=Array.from(list.children).slice(6).map(el=>new WeakRef(el));
        }
        buttons.find(el=>el.textContent.trim()==='N'+n).click();
        const deadline=performance.now()+8000;
        do{await frame()}while(list.children.length!==n && performance.now()<deadline);
        if(list.children.length!==n || list.lastElementChild.querySelector('strong').textContent.trim()!==String(n-1))throw Error('size');
        await frame();
      };
      window.checkRows=()=>refs.reduce((count,r)=>{
        const node=r.deref();
        if(node?.isConnected)throw Error('connected');
        return count+Number(!!node);
      },0);
    });
    for(const n of [6,10000,6,6,10000,6,6]){
      await p.evaluate(size=>window.changeSize(size),n);
      await p.waitForTimeout(200);
      for(let i=0;i<2;i++)await cd.send('HeapProfiler.collectGarbage');
      const heap=await cd.send('Runtime.getHeapUsage'),dom=await cd.send('Memory.getDOMCounters');
      const live=await p.evaluate(()=>window.checkRows());
      if(errors.length)throw Error(errors.join(','));
      samples.push({n,heap,dom,live});
    }
    return {version:browser.version(),results:[{t,run,samples}]};
  }finally{await c.close()}
}
