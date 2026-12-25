// Same-origin local harness. No browser automation privileges or product changes.
async function regression(config){
  // CLI open takes an initial snapshot. Create the first fixture only after it finishes.
  while(await (await fetch('ready')).text()!=='ok')await new Promise(r=>setTimeout(r,50));
  const {order,base,mode}=config;
  const large=mode==='large';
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
  await send({phase:'environment',ua:navigator.userAgent,entries:PerformanceObserver.supportedEntryTypes,
    resolution:tick-initial,moveBefore:typeof Element.prototype.moveBefore,locale:navigator.language,
    presentation:typeof PerformanceEventTiming==='function' && 'presentationTime' in PerformanceEventTiming.prototype,
    viewport:[innerWidth,innerHeight],devicePixelRatio});
  let el;
  async function test(t,app,run){
    const verify=run<0,steps=[],rows=[],errors=[];
    el=document.createElement('iframe');
    el.width=1280;el.height=800;
    const ready=new Promise(resolve=>el.onload=resolve);
    el.src=base+app+'/'+t+'/index.html';
    document.body.append(el);
    await Promise.race([ready,new Promise((_,fail)=>setTimeout(()=>fail(Error('load')),20000))]);
    if(verify)await send({phase:"loaded",t,app,visibility:document.visibilityState});
    const w=el.contentWindow,d=w.document;
    w.addEventListener('error',e=>errors.push(e.message));
    const $=s=>d.querySelector(s),all=s=>Array.from(d.querySelectorAll(s));
    const btn=name=>all('button').find(b=>b.textContent.trim()===name);
    const wait=async (fn,label)=>{
      const limit=performance.now()+15000;
      do{await frame();if(fn())return}while(performance.now()<limit);
      throw Error(label);
    };
    await wait(()=>$('nav button')&&(app==='board'||$('li')),'initial');
    check(w.innerWidth===1280 && w.innerHeight===800,'viewport');
    const action=async (name,fn,key,record=false)=>{
      const b=btn(name);
      check(b,'missing '+name);
      let observed=null;
      const observer=new w.MutationObserver(()=>{
        const now=w.performance.now();
        if(observed===null&&fn())observed=now;
      });
      observer.observe($('#app'),{subtree:true,childList:true,characterData:true,attributes:true});
      await frame();
      check(!fn(),'already '+key);
      const visible=d.visibilityState;
      const at=w.performance.now();
      b.click();
      await wait(()=>observed!==null,'no mutation '+key);
      observer.disconnect();
      await frame();
      check(fn()&&!errors.length,'unstable '+key+' '+errors);
      if(verify)steps.push(key);
      if(record)rows.push([key,observed-at,visible,d.visibilityState]);
    };
    if(app==='board'){
      if(!large){
      const button=$('nav button');
      const local=async i=>action(i%2?'完了':'開始',()=>button.textContent.trim()===(i%2?'開始':'完了'),'I01',!verify&&i>=2);
      for(let i=0;i<(verify?4:8);i++)await local(i);
      for(const n of [1,10,100]){
        btn('W'+n).click();
        const ok=light=>{
          const a=all('aside span');
          return a.length===n&&a.every(e=>e.textContent.trim()===(light?'ダークに変更':'ライトに変更'));
        };
        await wait(()=>ok(false),'watch init');
        for(let i=0;i<(verify?2:8);i++)await action('toggle',()=>ok(i%2===0),'W'+n,!verify&&i>=2);
      }
      }
      const list=$('ul'),nodes=list.children;
      const id=i=>nodes[i]?.querySelector('strong').textContent.trim();
      const title=i=>nodes[i]?.querySelector('span').textContent.trim();
      for(const n of (large?[10000]:verify?[6,100,1000]:[1000])){
        if(verify)await send({phase:"size",t,app,n});
        const mid=n/2;
        for(const op of (large?[4,6]:verify?[1,2,3,4,5,6,7]:[4,7,6])){
          const key='L0'+op+'-'+n;
          for(let i=0;i<(verify?1:n===10000?2:6);i++){
            btn('N'+n).click();
            await wait(()=>nodes.length===n&&id(0)==='0'&&id(n-1)===String(n-1)&&id(mid)===String(mid)&&title(mid)==='A'&&title(0)==='A','reset');
            if(op===4)nodes[mid].scrollIntoView({block:'center'});else w.scrollTo(0,0);
            await frame();
            if(verify)w.before=Array.from(nodes,(li,j)=>{
              const input=li.querySelector('input');input.value='memo'+j;return [li,input];
            });
            const expected=()=>[null,()=>nodes.length===n+1&&id(n)===String(n),()=>nodes.length===n+1&&id(0)===String(n),
              ()=>nodes.length===n-1&&id(mid)===String(mid+1),()=>title(mid)==='B',
              ()=>id(0)===String(n-1)&&id(1)==='1'&&id(n-1)==='0',
              ()=>id(0)===String(n-1)&&id(1)===String(n-2)&&id(n-1)==='0',
              ()=>title(0)==='B'&&title(n-10)==='B'||n===6&&title(0)==='B'][op]();
            await action('L0'+op,expected,key,!verify&&i>0);
            if(verify){
              const result=oracle(d,w,{n,op});
              check(!result,key+' '+result);
              w.before=null;
            }
          }
        }
      }
    }else{
      btn('ライトに変更').click();
      await wait(()=>$('[data-theme=light]'),'theme');
      const fill=(e,v)=>{
        Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value').set.call(e,v);
        e.dispatchEvent(new w.Event('input',{bubbles:true}));
      };
      for(const dirty of [false,true]){
        const suffix=dirty?'-dirty':'-clean';
        for(let i=0;i<(verify?3:8);i++){
          if(dirty){
            fill($('input[type=search]'),'Store 一覧');
            await wait(()=>all('li').length===2,'search');
            fill($('li input'),'memo');await frame();
            check($('li input').value==='memo','memo');
          }
          const old=$('ul');
          await action('編集',()=>!old.isConnected&&!$('li')&&$('[data-theme=light] form input')?.value===''&&$('select')?.value===''&&
            !$('input[type=checkbox]').checked&&$('textarea').value==='初期値'&&$('button[type=submit]').disabled,'T01'+suffix,!verify&&i>=2);
          if(dirty){
            btn('読み込み').click();
            await wait(()=>$('form input').value==='東京'&&!$('button[type=submit]').disabled,'load');
            fill($('textarea'),'dirty');await frame();check($('textarea').value==='dirty','dirty');
          }
          const form=$('form');
          await action('記事',()=>!form.isConnected&&!$('form')&&all('[data-theme=light] li').length===6&&$('input[type=search]')?.value===''&&
            all('li input').every(e=>!e.value),'T02'+suffix,!verify&&i>=2);
        }
      }
    }
    return {phase:verify?'check':'time',t,app,run,steps,rows};
  }
  const good=new Set();
  for(const run of [-1,0,1,2]){
    const seq=run===1?[...order].reverse():run===2?order.slice(3).concat(order.slice(0,3)):order;
    for(const t of seq)for(const app of (large?['board']:['board','A04'])){
      if(run>=0&&!good.has(t+app))continue;
      try{
        const result=await test(t,app,run);
        await send(result);
        if(run<0)good.add(t+app);
      }catch(e){await send({phase:'failure',error:String(e),t,app,run});good.delete(t+app)}
      finally{el?.remove()}
    }
  }
  await send({phase:'done'});
  status.textContent='Naxus M26.4.4　測定終了';
}
