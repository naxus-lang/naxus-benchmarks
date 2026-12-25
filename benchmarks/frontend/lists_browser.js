// Full node identities are verified before timing. In this run observe only the
// list, and inspect endpoints + touched positions after taking the timestamp.
async function installList({n,trace}){
  const buttons=[...document.querySelectorAll('nav button')];
  const find=s=>buttons.find(b=>b.textContent.trim()===s);
  const baseline=find('N'+n);
  const list=document.querySelector('ul');
  const frame=()=>new Promise(requestAnimationFrame);
  const mid=n/2;
  let current=null,armed=null;
  const samples=[];
  document.documentElement.style.overflowAnchor='none';
  list.style.marginBottom='60vh';
  const nodes=list.children;
  const id=i=>nodes[i]?.querySelector('strong')?.textContent.trim();
  const title=i=>nodes[i]?.querySelector('span')?.textContent.trim();
  function matches(op){
    switch(op){
      case 0:return nodes.length===n && id(0)==='0' && id(n-1)===String(n-1) &&
        id(mid)===String(mid) && title(mid)==='A' && title(0)==='A';
      case 1:return nodes.length===n+1 && id(n)===String(n);
      case 2:return nodes.length===n+1 && id(0)===String(n) && id(1)==='0';
      case 3:return nodes.length===n-1 && id(mid)===String(mid+1);
      case 4:return nodes.length===n && title(mid)==='B';
      case 5:return nodes.length===n && id(0)===String(n-1) && id(1)==='1' && id(n-1)==='0';
      case 6:return nodes.length===n && id(0)===String(n-1) && id(1)===String(n-2) && id(n-1)==='0';
      case 7:return nodes.length===n && title(0)==='B' && title(Math.floor((n-1)/10)*10)==='B';
    }
  }
  async function wait(test,label){
    const end=performance.now()+30000;
    do{await frame();if(test())return}while(performance.now()<end);
    throw Error(label+' n='+n+' index='+samples.length+' '+JSON.stringify(current));
  }
  baseline.click();
  await wait(()=>matches(0),'initial');
  const observer=new MutationObserver(()=>{
    const at=performance.now();
    if(current && current.dom===null && matches(current.op)){
      current.dom=at;
      if(trace) performance.mark('nx-dom-'+samples.length);
    }
  });
  document.addEventListener('click',e=>{
    const capture=performance.now();
    if(!e.isTrusted)return;
    if(current || !armed || e.target!==armed.button) throw Error('unexpected click');
    current={op:armed.op,start:e.timeStamp,capture,dom:null};
    if(trace) performance.mark('nx-start-'+samples.length);
  },true);
  window.armList=async({op,ready})=>{
    if(samples.length){
      baseline.click();
      await wait(()=>matches(0),'restore');
    }
    const button=find('L0'+op);
    const anchor=op===1?n-1:op===3||op===4?mid:0;
    const node=nodes[anchor];
    if(anchor===0) scrollTo(0,0);
    else node.scrollIntoView({block:'center'});
    const prepared=ready?window.listMake(n,op):null;
    window.listProbe={prepared,calls:0};
    armed={button,op};
    await frame();
    const a=node.getBoundingClientRect(), b=button.getBoundingClientRect();
    const x=b.x+b.width/2,y=b.y+b.height/2;
    if(a.top<b.bottom || a.bottom>innerHeight || document.elementFromPoint(x,y)!==button)
      throw Error('viewport '+n+'/'+op+' '+[a.top,a.bottom,b.bottom]);
    observer.observe(list,{childList:true,characterData:true,subtree:true});
    return [x,y];
  };
  window.recordList=async()=>{
    await wait(()=>current?.dom!=null,'dom');
    observer.disconnect();
    const {op,start,capture,dom}=current;
    const {begin,generated,assigned,calls,prepared}=window.listProbe;
    const anchor=op===1?n:op===3||op===4?mid:0;
    const rect=nodes[anchor].getBoundingClientRect();
    const visible=rect.top>=armed.button.getBoundingClientRect().bottom && rect.bottom<=innerHeight;
    if(!matches(op) || !visible || calls!==1 || document.visibilityState!=='visible' ||
      !(start<=capture && capture<=begin && begin<=generated && generated<=assigned && assigned<=dom))
      throw Error('result '+JSON.stringify({n,op,start,capture,begin,generated,assigned,dom,calls,visible}));
    samples.push([start,capture,dom,op,!!prepared,begin,generated,assigned]);
    current=armed=window.listProbe=null;
  };
  window.listSamples=samples;
}

async function listRun(page,{base,plans,trace}){
  const browser=page.context().browser(),results=[];
  for(const plan of plans){
    const {n,t,run,ops,warm}=plan;
    const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await c.newPage(),errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      p.on('requestfailed',r=>errors.push(r.url()));
      await p.goto(base+'/'+run+'-'+n+'/br/board/'+t+'/index.html');
      await p.locator('nav button').first().waitFor();
      await p.evaluate(installList,{n,trace});
      let stop;
      for(let i=0;i<ops.length;i++){
        if(trace && i===warm) stop=await beginTrace(c,p);
        const [op,ready]=ops[i];
        const pos=await p.evaluate(v=>window.armList(v),{op,ready});
        await p.waitForTimeout((7*i+run*5)%19);
        await p.mouse.click(...pos);
        await p.evaluate(()=>window.recordList());
        if(errors.length) throw Error(errors.join(','));
        if(trace && i>=warm) await p.waitForTimeout(75);
      }
      if(trace) await p.waitForTimeout(150);
      const log=trace?await stop():null;
      const rows=await p.evaluate(()=>window.listSamples);
      if(errors.length || rows.length!==ops.length)throw Error('incomplete '+errors);
      results.push({id:'lists',target:t,n,run,warm,rows,log});
    }finally{await c.close()}
  }
  return {version:browser.version(),results};
}
