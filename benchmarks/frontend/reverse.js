// Isolate the browser operation on an already populated list. Leave setup,
// reset, diff order, scheduling and all application files untouched.
async function reverseRun(page,{base,t,run}){
  const browser=page.context().browser();
  const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await c.newPage(),errors=[];
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('requestfailed',r=>errors.push(r.url()));
    await p.goto(base+'/'+run+'/br/board/'+t+'/index.html');
    await p.locator('nav button').first().waitFor();
    await p.evaluate(installList,{n:10000,trace:true});
    const checks=await p.evaluate(async t=>{
      const list=document.querySelector('ul');
      const buttons=Array.from(document.querySelectorAll('nav button'));
      const click=name=>buttons.find(b=>b.textContent.trim()===name).click();
      const frame=()=>new Promise(requestAnimationFrame);
      const own=t==='naxus'?'moveBefore':'insertBefore';
      const other=own==='moveBefore'?'insertBefore':'moveBefore';
      const native={moveBefore:list.moveBefore,insertBefore:list.insertBefore};
      const select=mode=>{
        delete list[own];
        if(mode!=='original')Object.defineProperty(list,own,{
          configurable:true,value:native[mode==='same'?own:other]});
      };

      const checks=[];
      for(const mode of ['original','same','cross']){
        const rows=Array.from(list.children),inputs=rows.map(li=>li.querySelector('input'));
        inputs[5000].value='memo';
        inputs[5000].focus({preventScroll:true});
        if(document.activeElement!==inputs[5000])throw Error('focus setup');
        select(mode);
        const target=list[own];
        let count=0;
        // This wrapper is removed before tracing.
        Object.defineProperty(list,own,{configurable:true,value:function(node,before){
          if(this!==list||node.parentNode!==list||node.localName!=='li')throw Error('unexpected move');
          count++;
          return target.call(this,node,before);
        }});
        click('L06');
        await frame();await frame();
        const ordered=Array.from(list.children);
        if(count!==9999||ordered.length!==10000||inputs[5000].value!=='memo'||
           !ordered.every((li,i)=>li===rows[9999-i] && li.querySelector('input')===inputs[9999-i] &&
             li.querySelector('strong').textContent.trim()===String(9999-i) && li.querySelector('span').textContent.trim()==='A'))
          throw Error('identity '+mode+' '+count);
        inputs[5000].value='';
        checks.push({mode,count,api:target.name,focus:document.activeElement===inputs[5000]});
        inputs[5000].blur();
        select('original');
        click('N10000');
        await frame();await frame();
        if(!rows.every((li,i)=>list.children[i]===li))throw Error('reset');
      }
      return checks;
    },t);
    // Focus/identity diagnostics change subsequent mutation latency in Chrome.
    // Reload a fresh document before acquiring any timings.
    await p.reload();
    await p.locator('nav button').first().waitFor();
    await p.evaluate(installList,{n:10000,trace:true});
    await p.evaluate(t=>{
      const list=document.querySelector('ul');
      const own=t==='naxus'?'moveBefore':'insertBefore';
      const other=own==='moveBefore'?'insertBefore':'moveBefore';
      const native={moveBefore:list.moveBefore,insertBefore:list.insertBefore};
      window.swapAPI=mode=>{
        delete list[own];
        if(mode!=='original')Object.defineProperty(list,own,{
          configurable:true,value:native[mode==='same'?own:other]});
      };
    },t);
    const warm=3,modes=[];
    let stop;
    for(let i=0;i<21;i++){
      if(i===warm)stop=await beginTrace(c,p);
      const j=Math.floor(i/3);
      const mode=['original','same','cross'][(run+j+(j%2?2-i%3:i%3))%3];
      modes.push(mode);
      const pos=await p.evaluate(()=>window.armList({op:6,ready:false}));
      await p.evaluate(mode=>window.swapAPI(mode),mode);
      await p.waitForTimeout((7*i+run*5)%19);
      await p.mouse.click(...pos);
      await p.evaluate(()=>window.recordList());
      await p.evaluate(()=>window.swapAPI('original'));
      await p.waitForTimeout(75);
      if(errors.length)throw Error(errors.join(','));
    }
    const log=await stop(),rows=await p.evaluate(()=>window.listSamples);
    if(errors.length||rows.length!==modes.length)throw Error('incomplete');
    return {version:browser.version(),results:[{id:'lists',target:t,n:10000,run,warm,rows,modes,checks,log}]};
  }finally{await c.close()}
}
