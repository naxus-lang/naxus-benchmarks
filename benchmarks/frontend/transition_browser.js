// Playwright driver. The same page-side predicates qualify both directions,
// with no subscription logging, layout reads or trace markers in normal timing.
function installTransition({articles,trace}){
  const $=s=>document.querySelector(s);
  const all=s=>Array.from(document.querySelectorAll(s));
  const root=$('[data-theme]');
  const nav=all('nav button');
  const samples=[];
  const frame=()=>new Promise(requestAnimationFrame);
  function correct(edit,theme){
    if(!root.isConnected || root.dataset.theme!==theme ||
       !all('button').some(b=>b.textContent.trim()===(theme==='light'?'ダークに変更':'ライトに変更'))) return false;
    if(edit){
      const warning=$('form p');
      return !$('li') && !$('input[type=search]') && all('form').length===1 &&
        $('form input')?.value==='' && $('select')?.value==='' &&
        $('input[type=checkbox]')?.checked===false && $('button[type=submit]')?.disabled===true &&
        !!warning && !warning.hidden && $('textarea')?.value==='初期値' &&
        $('form + p')?.textContent.trim()==='保存済み';
    }
    const rows=all('li');
    return !$('form') && !$('textarea') && $('input[type=search]')?.value==='' &&
      $('[role=status]')?.textContent.trim()==='検索結果 6 件' && rows.length===articles.length &&
      rows.every((li,i)=>li.querySelector('strong')?.textContent.trim()===articles[i][0] &&
        li.querySelector('span')?.textContent.trim()===articles[i][1] && li.querySelector('input')?.value==='');
  }
  function prepared(edit){
    return edit ? all('li').length===2 && $('input[type=search]')?.value==='Store 一覧' &&
      $('li strong')?.textContent.trim()==='Store 入門' && $('li input')?.value==='memo' :
      $('form input')?.value==='東京' && $('select')?.value==='13' &&
      $('form input[type=checkbox]')?.checked && $('button[type=submit]')?.disabled===false &&
      $('textarea')?.value==='dirty';
  }
  let old,armed,current;
  const gone=()=>old.every(node=>!node.isConnected);
  const watch=new MutationObserver(()=>{
    const now=performance.now();
    if(current && current.dom===null && gone() && correct(armed.edit,armed.theme)){
      current.dom=now;
      if(trace) performance.mark('nx-dom-'+samples.length);
    }
  });
  document.addEventListener('click',e=>{
    const capture=performance.now();
    if(!armed)return;
    if(current || !e.isTrusted || e.target!==armed.button)throw Error('unexpected navigation input');
    current={start:e.timeStamp,capture,dom:null};
    if(trace) performance.mark('nx-start-'+samples.length);
  },true);
  window.armTransition=({edit,theme,dirty})=>{
    if(armed || document.visibilityState!=='visible' || root.dataset.theme!==theme ||
       !(dirty?prepared(edit):correct(!edit,theme))) throw Error('precondition '+JSON.stringify({edit,theme,dirty}));
    old=all(edit?'input[type=search],ul,li,li input':'form,form input,textarea,select');
    if(!old.length)throw Error('missing old screen');
    armed={edit,theme,button:nav[Number(edit)]};
    watch.observe(root,{childList:true,subtree:true,characterData:true,attributes:true});
  };
  window.finishTransition=async()=>{
    const timeout=performance.now()+4000;
    do{
      await frame();
      if(current?.dom!=null){
        const {start,capture,dom}=current;
        if(!gone() || !correct(armed.edit,armed.theme) || document.activeElement!==armed.button ||
            !(start<=capture && capture<=dom) || document.visibilityState!=='visible')
          throw Error('unstable transition '+samples.length);
        watch.disconnect();
        samples.push([start,capture,dom,armed.edit?'T01':'T02',armed.theme]);
        current=armed=old=null;
        return;
      }
    }while(performance.now()<timeout);
    throw Error('transition timeout '+samples.length+' '+JSON.stringify(current)+' '+document.body.innerText.slice(0,300));
  };
  window.transitionRows=samples;
}

async function transitions(page,{base,target,kind,run,mode,warm,count,articles}){
  const browser=page.context().browser(),trace=mode==='trace',check=mode==='check',probe=kind==='probe';
  const dirty=kind!=='clean';
  const c=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  try{
    const p=await c.newPage(),errors=[],steps=[],expected=[];
    p.setDefaultTimeout(6000);
    p.on('pageerror',e=>errors.push(String(e)));
    p.on('requestfailed',r=>errors.push(r.url()));
    if(check)await p.addInitScript(()=>{
      window.deliveries=[];
      console.log=(...args)=>window.deliveries.push(args.join(' '));
    });
    await p.goto(base+'/'+kind+'-'+run+'/br/'+(probe?'probe':'A04')+'/'+target+'/index.html');
    await p.waitForFunction(()=>document.querySelectorAll('li').length===6);
    await p.evaluate(installTransition,{articles,trace});
    let theme='dark',owner=1;
    const stable=()=>p.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true)))));
    async function verify(label){
      if(probe)expected.push(String(1000+owner*10+(theme==='light'?2:1)));
      await stable();
      const actual=await p.evaluate(()=>[document.querySelector('[data-theme]').dataset.theme,window.deliveries]);
      if(actual[0]!==theme || JSON.stringify(expected)!==JSON.stringify(actual[1]))
        throw Error(label+' expected '+JSON.stringify([theme,expected])+' got '+JSON.stringify(actual));
      steps.push(label);
    }
    async function toggle(){
      await p.getByText(theme==='dark'?'ライトに変更':'ダークに変更',{exact:true}).click();
      theme=theme==='dark'?'light':'dark';
      await p.locator('[data-theme='+theme+']').waitFor();
      if(check)await verify('notify '+owner);
    }
    if(check)await verify('initial');
    if(check || run%2===0)await toggle();
    await stable();
    const buttons=await p.locator('nav button').evaluateAll(nodes=>nodes.map(el=>{
      const b=el.getBoundingClientRect();
      return [b.x+b.width/2,b.y+b.height/2];
    }));
    let stop;
    for(let i=0;i<2*(warm+count);i++){
      const edit=i%2===0;
      if(trace && i===2*warm)stop=await beginTrace(c,p);
      if(dirty){
        if(edit){
          await p.locator('input[type=search]').fill('Store 一覧');
          await p.waitForFunction(()=>document.querySelectorAll('li').length===2 &&
            document.querySelector('li strong')?.textContent.trim()==='Store 入門');
          await p.locator('li input').first().fill('memo');
        }else{
          await p.evaluate(()=>Array.from(document.querySelectorAll('form button')).find(b=>b.textContent.trim()==='読み込み').click());
          await p.waitForFunction(()=>document.querySelector('button[type=submit]')?.disabled===false);
          await p.locator('textarea').fill('dirty');
        }
        await stable();
      }
      await p.evaluate(v=>window.armTransition(v),{edit,theme,dirty});
      await p.waitForTimeout((i*7+run*5)%19);
      await p.mouse.click(...buttons[Number(edit)]);
      await p.evaluate(()=>window.finishTransition());
      if(check){
        owner++;
        await verify('mount '+owner);
        await toggle();
      }
      if(trace && i>=2*warm)await p.waitForTimeout(75);
      if(errors.length)throw Error(errors.join(','));
    }
    if(trace)await p.waitForTimeout(180);
    const log=trace?await stop():null;
    const rows=await p.evaluate(()=>window.transitionRows);
    if(rows.length!==2*(warm+count) || errors.length)throw Error('incomplete '+errors);
    return {browser:browser.version(),id:'transition',target,kind,run,warm:2*warm,rows,log,steps,
      deliveries:check?await p.evaluate(()=>window.deliveries):[]};
  }finally{await c.close()}
}
