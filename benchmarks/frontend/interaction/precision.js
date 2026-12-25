// Standalone instrument calibration. No framework or application timings.
async function calibrate(page, seed){
  const browser=page.context().browser();
  const context=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await context.newPage();
    const errors=[];
    p.on('pageerror',e=>errors.push(String(e)));
    await p.route('**/*',route=>route.fulfill({contentType:'text/html',body:
      '<!doctype html><meta charset="utf-8"><button style="width:160px;height:60px">click</button><input><output>0</output>'}));
    await p.goto('http://localhost/');
    const meta=await p.evaluate(()=>{
      const samples=[],events=[],frames=[],first=[];
      window.probe={samples,events,frames,first};
      function tick(t){frames.push(t);requestAnimationFrame(tick)}
      requestAnimationFrame(tick);
      function collect(entries,dest){
        for(const e of entries){
          const {name,startTime,processingStart,processingEnd,duration,interactionId,paintTime,presentationTime}=e;
          dest.push({name,startTime,processingStart,processingEnd,duration,interactionId,paintTime,presentationTime});
        }
      }
      if(!PerformanceObserver.supportedEntryTypes.includes('event')) throw Error('Event Timing unavailable');
      const observer=new PerformanceObserver(list=>collect(list.getEntries(),events));
      observer.observe({type:'event',durationThreshold:16});
      const once=new PerformanceObserver(list=>collect(list.getEntries(),first));
      once.observe({type:'first-input'});
      window.drain=()=>collect(observer.takeRecords(),events);
      const out=document.querySelector('output');
      new MutationObserver(()=>{
        const sample=samples.at(-1);
        sample.dom=performance.now();
        sample.value=out.textContent;
      }).observe(out,{childList:true});
      for(const name of ['pointerdown','pointerup','click','keydown','keyup','beforeinput','input']){
        document.addEventListener(name,e=>{
          const now=performance.now(),sample=samples.at(-1);
          sample.raw.push({name,stamp:e.timeStamp,now,trusted:e.isTrusted});
          if(name!==sample.target) return;
          if(sample.busy){
            const end=now+32;
            while(performance.now()<end){} // positive control only
          }
          out.textContent=String(samples.length);
          sample.handlerEnd=performance.now();
          requestAnimationFrame(()=>{sample.raf=performance.now()});
        },true);
      }
      let prior=performance.now();
      const deltas=[];
      for(let i=0;i<500000 && deltas.length<100;i++){
        const t=performance.now();
        if(t>prior) deltas.push(t-prior);
        prior=t;
      }
      return {deltas,visible:document.visibilityState,isolated:crossOriginIsolated,
        fields:Object.getOwnPropertyNames(PerformanceEventTiming.prototype)};
    });
    await p.locator('input').focus();
    for(let i=0;i<90;i++){
      const kind=['click','key','insert'][i%3];
      const busy=i>=60;
      if(kind!=='click') await p.locator('input').focus();
      await p.evaluate(({kind,busy})=>{
        window.probe.samples.push({kind,busy,target:kind==='click'?'click':'input',raw:[]});
      },{kind,busy});
      await p.waitForTimeout((seed+7*i)%23);
      if(kind==='click') await p.mouse.click(55,35);
      else if(kind==='key') await p.keyboard.press('a');
      else await p.keyboard.insertText('京');
      await p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))));
    }
    await p.waitForTimeout(300);
    const data=await p.evaluate(()=>{window.drain();return window.probe});
    return {browser:browser.version(),seed,meta,...data,errors};
  }finally{await context.close()}
}
