// Dedicated Chrome process, one page. Collect only timing/graphics metadata.
async function beginTrace(context,p){
  const cdp=await context.newCDPSession(p);
  const events=[],counts={};
  const ua=await p.evaluate(()=>navigator.userAgent);
  cdp.on('Tracing.dataCollected',({value})=>{
    for(const e of value){
      const name=e.name;
      counts[name]=(counts[name]||0)+1;
      if(/^(nx-|EventTiming$|Paint$|DrawFrame$|Display::FrameDisplayed$|AnimationFrame::Presentation$|AnimationFrame$|PipelineReporter$)/.test(name)){
        if(name==='PipelineReporter' && e.ph==='b' &&
           e.args.frame_reporter?.state!=='STATE_PRESENTED_ALL') continue;
        if(name==='AnimationFrame' && !['b','e'].includes(e.ph)) continue;
        const {pid,tid,ph,ts,id,id2,args}=e;
        events.push({name,pid,tid,ph,ts,id:id||id2?.local,args});
      }
    }
  });
  await cdp.send('Tracing.start',{
    categories:'devtools.timeline,blink.user_timing,benchmark,cc,viz,input,latencyInfo,graphics.pipeline,disabled-by-default-devtools.timeline.frame',
    transferMode:'ReportEvents',options:'record-until-full'
  });
  return async()=>{
    const complete=new Promise(ok=>cdp.once('Tracing.tracingComplete',ok));
    await cdp.send('Tracing.end');
    const status=await complete;
    await cdp.detach();
    if(status.dataLossOccurred) throw Error('incomplete Chrome trace');
    return {events,counts,ua,status};
  };
}
