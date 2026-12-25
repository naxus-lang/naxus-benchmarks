// Separate from the synthetic cross-browser test. Match only trusted clicks.
async function trusted(page,{base,t,trace,run}){
  const browser=page.context().browser(),results=[];
  for(const app of ['board','A04']){
    const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await c.newPage(),errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      await p.goto(base+'/'+run+'/br/'+app+'/'+t+'/index.html');
      await p.locator('nav button').first().waitFor();
      const capability=await p.evaluate(async app=>{
        const frame=()=>new Promise(requestAnimationFrame);
        const $=s=>document.querySelector(s);
        const buttons=Array.from(document.querySelectorAll('nav button'));
        const btn=text=>buttons.find(b=>b.textContent.trim()===text);
        const wait=async fn=>{
          const end=performance.now()+15000;
          do{await frame();if(fn())return}while(performance.now()<end);
          throw Error('timeout');
        };
        const events=[];
        let po;
        if(PerformanceObserver.supportedEntryTypes.includes('event')){
          po=new PerformanceObserver(list=>{
            for(const e of list.getEntries())if(e.name==='click')events.push({
              start:e.startTime,processingStart:e.processingStart,processingEnd:e.processingEnd,
              duration:e.duration,presentation:e.presentationTime??null,paint:e.paintTime??null});
          });
          po.observe({type:'event',durationThreshold:16});
        }
        if(app==='board'){
          btn('W100').click();
          await wait(()=>document.querySelectorAll('aside span').length===100);
          const nav=$('nav');
          nav.style.cssText='position:sticky;top:0;z-index:2;background:white';
        }
        let current,watch;
        const rows=[],cases=[];
        document.addEventListener('click',e=>{
          if(!e.isTrusted)return;
          if(!current || current.button!==e.target || current.start!==undefined)throw Error('click mismatch');
          current.start=e.timeStamp;
          current.capture=performance.now();
          if(current.trace)performance.mark('nx-start-'+rows.length);
        },true);
        window.arm=async({key,trace})=>{
          let button,valid;
          const list=$('ul');
          if(key==='W100'){
            button=btn('toggle');
            const expected=$('aside span').textContent.trim()==='ライトに変更'?'ダークに変更':'ライトに変更';
            valid=()=>{const a=document.querySelectorAll('aside span');return a.length===100&&Array.from(a).every(x=>x.textContent.trim()===expected)};
          }else if(key.startsWith('L')){
            const [op,size]=key.split('-'),n=Number(size);
            const nodes=list.children;
            const id=i=>nodes[i]?.querySelector('strong').textContent.trim();
            const label=()=>nodes[n/2]?.querySelector('span').textContent.trim();
            btn('N'+size).click();
            await wait(()=>nodes.length===n&&id(0)==='0'&&id(n-1)===String(n-1)&&label()==='A');
            if(op==='L04')nodes[n/2].scrollIntoView({block:'center'});else scrollTo(0,0);
            button=btn(op);
            valid=()=>nodes.length===n&&(op==='L04'?label()==='B':id(0)===String(n-1)&&id(1)===String(n-2)&&id(n-1)==='0');
          }else{
            const edit=key==='T01',old=edit?list:$('form');
            button=buttons[Number(edit)];
            valid=()=>!old.isConnected&&!!$('[data-theme=dark]')&&(edit?
              !$('li')&&$('textarea')?.value==='初期値'&&$('form input')?.value==='' :
              !$('form')&&document.querySelectorAll('li').length===6&&$('input[type=search]')?.value==='');
          }
          await frame();await frame();
          const b=button.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
          if(valid()||document.elementFromPoint(x,y)!==button||document.visibilityState!=='visible')throw Error('precondition '+key);
          current={key,trace,button,valid};
          watch=new MutationObserver(()=>{
            const now=performance.now();
            if(current.start!==undefined&&current.dom===undefined&&valid()){
              current.dom=now;
              if(trace)performance.mark('nx-dom-'+rows.length);
            }
          });
          watch.observe($('#app'),{subtree:true,childList:true,characterData:true,attributes:true});
          return [x,y];
        };
        window.finish=async()=>{
          await wait(()=>current.dom!==undefined);
          watch.disconnect();
          await frame();
          const {key,start,capture,dom,valid}=current;
          if(!valid()||document.visibilityState!=='visible')throw Error('unstable '+key);
          rows.push([start,capture,dom]);cases.push(key);current=null;
        };
        window.observations=()=>({rows,cases,events});
        return {ua:navigator.userAgent,event:!!po,method:typeof Element.prototype.moveBefore};
      },app);
      const ops=app==='board'?['W100','L04-1000','L06-1000','L04-10000','L06-10000']:['T01','T02'];
      let stop;
      for(let i=0;i<4*ops.length;i++){
        if(trace&&i===ops.length)stop=await beginTrace(c,p);
        const pos=await p.evaluate(x=>window.arm(x),{key:ops[i%ops.length],trace});
        await p.waitForTimeout((i*7+run*3)%19);
        await p.mouse.click(...pos);
        await p.evaluate(()=>window.finish());
        if(trace)await p.waitForTimeout(75);
        if(errors.length)throw Error(errors.join(','));
      }
      await p.waitForTimeout(200);
      const log=trace?await stop():null;
      results.push({id:'trusted',app,t,run,warm:ops.length,capability,log,...await p.evaluate(()=>window.observations())});
    }finally{await c.close()}
  }
  return {version:browser.version(),results};
}
