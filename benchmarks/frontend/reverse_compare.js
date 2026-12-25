async function regression({base}){
  const status=document.querySelector('p');
  const frame=()=>new Promise(requestAnimationFrame);
  const send=async x=>{
    status.textContent=x.error||[x.phase,x.t,x.run].join(' ');
    const res=await fetch(base+'record',{method:'POST',body:JSON.stringify(x)});
    if(!res.ok)throw Error('record '+res.status);
  };
  const check=(ok,key)=>{if(!ok)throw Error(key)};
  const initial=performance.now();
  let tick=initial;
  while(tick===initial)tick=performance.now();
  while(await (await fetch(base+'ready')).text()!=='ok')await new Promise(r=>setTimeout(r,50));
  const safari=navigator.vendor==='Apple Computer, Inc.' && /Version\/[\d.]+ Safari\//.test(navigator.userAgent);
  const native=typeof Element.prototype.moveBefore==='function';
  const block=Number(location.hash.slice(1)||0);
  if(!block)await send({phase:'environment',repeats,safari,ua:navigator.userAgent,native,tick:tick-initial});
  async function test(t,forced,n,focus,op,run=-1,i=0){
    const diag=run<0,meta={t,forced,n,focus,op,run,i};
    const el=document.createElement('iframe');el.width=1280;el.height=800;
    try{
      const ready=new Promise(r=>el.onload=r);
      el.src=base+t+'/index.html';document.body.append(el);await ready;
      const w=el.contentWindow,d=w.document,errors=[];
      w.addEventListener('error',e=>errors.push(e.message));
      const btn=s=>Array.from(d.querySelectorAll('nav button')).find(x=>x.textContent.trim()===s);
      const wait=async fn=>{for(let j=0;j<180;j++){if(fn())return;await frame()}throw Error('timeout '+errors)};
      await wait(()=>btn('N'+n));btn('N'+n).click();
      const list=d.querySelector('ul'),nodes=list.children;
      await wait(()=>nodes.length===n);
      const b=btn('L0'+op),now=()=>w.performance.now();
      if(forced)Object.defineProperty(list,'moveBefore',{value:undefined,configurable:true});
      const method=list.moveBefore?'moveBefore':'insertBefore';
      let extra=0,peak=0,pending=0,input,blur=0,events=[],calls=[],refs,ids;
      if(diag){
        refs=w.before=Array.from(nodes,(li,j)=>{
          const field=li.querySelector('input');field.value='memo'+j;return [li,field]});
        ids=new Map(refs.map(([li],j)=>[li,j]));
        check(!oracle(d,w,{n,op:0}),'init');
        const orig=list[method],rm=list.removeChild;list.removeChild=function(x){extra++;peak=Math.max(peak,++pending);return rm.call(this,x)};
        list[method]=function(x,y){if(!x.isConnected)pending--;calls.push(ids.get(x));return orig.call(this,x,y)};
      }
      if(focus>=0){
          input=nodes[focus].querySelector('input');input.focus({preventScroll:true});
          input.addEventListener('blur',()=>blur++);
          for(const name of ['compositionstart','compositionupdate','compositionend'])input.addEventListener(name,e=>events.push(e.type));
          input.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));
          input.value='変換ちゅう';
          input.dispatchEvent(new w.CompositionEvent('compositionupdate',{data:input.value,bubbles:true}));
          input.setSelectionRange(1,4,'forward');
          check(d.activeElement===input&&input.selectionStart===1&&input.selectionEnd===4,'start focus');
      }
      await frame();await frame();
      let observed=null,removed=0,added=0,lost=false;
      const mo=new w.MutationObserver(rs=>{
        const at=now();
        if(observed===null&&nodes.length===n&&nodes[0].querySelector('strong').textContent===String(n-1)&&nodes[n-1].querySelector('strong').textContent==='0')observed=at;
        if(diag)for(const r of rs)if(r.target===list){
          removed+=r.removedNodes.length;added+=r.addedNodes.length;
          if(input&&Array.from(r.removedNodes).includes(refs[focus][0]))lost=true;
        }
      });
      mo.observe(d.querySelector('#app'),{subtree:true,childList:true,characterData:true,attributes:true});
      check(d.visibilityState==='visible','hidden start');
      const start=now();b.click();const sync=now()-start;
      await wait(()=>observed!==null);mo.disconnect();await frame();
      check(d.visibilityState==='visible'&&!errors.length,'hidden/error '+errors);
      if(input){
        check(d.activeElement===input&&!blur&&input.value==='変換ちゅう'&&input.selectionStart===1&&input.selectionEnd===4&&events.length===2,'focus/selection/IME '+JSON.stringify({blur,active:d.activeElement===input,window:d.hasFocus(),start:input.selectionStart,end:input.selectionEnd,events,value:input.value}));
        if(method==='insertBefore')check(!lost&&!calls.includes(focus),'focus moved');
        input.dispatchEvent(new w.CompositionEvent('compositionend',{data:'変換中',bubbles:true}));
        check(events.length===3,'compositionend');
        input.value='memo'+focus;
      }
      if(diag){
        const error=oracle(d,w,{n,op});check(!error,error);
        if(op===6)check(calls.length===n-1&&new Set(calls).size===n-1,'moves '+calls.length);
        if(op===6&&focus>=0)check(extra===(t==='product'&&safari&&method==='insertBefore'?n-1-focus:0),'deferred');
        if(op===6&&focus<0)check(calls.every((v,j)=>v===(method==='insertBefore'&&t==='product'&&safari?n-1-j:j+1)),'sequence');
        if(method==='insertBefore')check(!pending&&added===removed&&added===calls.length,'records');
      }else check(Array.from(nodes).every((li,j)=>li.querySelector('strong').textContent===String(n-1-j)),'order');
      await send({phase:diag?'check':'sample',...meta,method,extra,peak,pending,ms:observed-start,sync,blur,events,lost,added,removed,count:calls.length,first:calls.slice(0,4),last:calls.slice(-4)});
    }catch(e){await send({phase:'failure',...meta,error:String(e)+' '+e.stack});throw e}finally{el.remove()}
  }
  try{
    const paths=native?[false,true]:[false];
    if(!block)for(const forced of paths)for(const t of ['base','product']){
      for(const j of [-1,0,50,99])await test(t,forced,100,j,6);
      await test(t,forced,100,50,5);
      if(native||t==='product')for(const j of [-1,5000])await test(t,forced,10000,j,6);
    }
    // A long synchronous Safari update can suppress the following focus test.
    // Recreate the document between pairs, keeping both builds in each pair.
    if(safari&&!native){
      const run=Math.floor(block/2),focus=block%2?-1:5000;
      for(const t of run%2?['base','product']:['product','base'])
        await test(t,false,10000,focus,6,run);
      if(block<5){
        await new Promise(r=>setTimeout(r,1000));
        location.replace(base+'?pair='+(block+1)+'#'+(block+1));
        return;
      }
    }else for(let run=0;run<3;run++)for(const forced of paths){
      for(let i=0;i<(native?repeats:1);i++)for(const t of (run+i)%2?['product','base']:['base','product']){
        for(const j of [-1,5000])await test(t,forced,10000,j,6,run,i);
      }
    }
  }catch(e){status.textContent=String(e)}
  await send({phase:'done'});
}
