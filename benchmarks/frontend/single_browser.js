// Only the measurement harness uses Playwright. All timestamps are page-relative.
function instrument({id,trace}){
  const $=q=>document.querySelector(q);
  const click=id.startsWith('I0') && !['I04','I05'].includes(id);
  const target=click?document.querySelectorAll('nav button')[id==='I01'?0:1]:
    $(id==='I04'?'#search input':'form input');
  const watchers=Number(id.split('-')[1]||0);
  const events=[],rows=[];
  let current=null;
  const values=()=>[...document.querySelectorAll('aside span')].map(n=>n.textContent.trim());
  function correct(on){
    if(id==='I01') return target.textContent.trim()===(on?'完了':'開始');
    if(click){
      const all=values();
      return all.length===watchers && all.every(v=>v===(on?'ダークに変更':'ライトに変更'));
    }
    const expected=id==='I04'?(on?'京':''):(on?'東京':'東');
    if(document.activeElement!==target || target.value!==expected ||
       target.selectionStart!==expected.length || target.selectionEnd!==expected.length) return false;
    if(id==='I04'){
      const names=[...document.querySelectorAll('#search li')].map(el=>el.textContent.trim());
      const ps=[...document.querySelectorAll('#search p')].map(el=>el.textContent.trim());
      return names.join(',')===(on?'東京,京都':'東京,京都,大阪') &&
        ps.includes('検索語「'+expected+'」') && ps.includes('検索結果 '+names.length+' 件');
    }
    const invalid=$('form p');
    return $('select').value==='13' && $('button[type=submit]').disabled===!on &&
      !!(invalid && !invalid.hidden)===!on;
  }
  const collect=entries=>{
    for(const e of entries) if(e.name===(click?'click':'input'))
      events.push([e.startTime,e.processingStart,e.processingEnd,e.duration,e.interactionId]);
  };
  const po=new PerformanceObserver(list=>collect(list.getEntries()));
  po.observe({type:'event',durationThreshold:16});
  document.addEventListener(click?'click':'input',e=>{
    const capture=performance.now();
    if(!e.isTrusted || e.target!==target || current) throw Error('unexpected input '+id);
    current={start:e.timeStamp,capture,dom:null};
    if(trace) performance.mark('nx-start-'+rows.length);
  },true);
  const mo=new MutationObserver(()=>{
    const observed=performance.now();
    if(current && current.dom===null && correct(rows.length%2===0)){
      current.dom=observed;
      if(trace) performance.mark('nx-dom-'+rows.length);
    }
  });
  mo.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true});
  if(!correct(false) || document.visibilityState!=='visible') throw Error('initial state '+id);
  window.finishInput=async()=>{
    const deadline=performance.now()+3000;
    do {
      await new Promise(requestAnimationFrame);
      if(current?.dom!=null){
        if(!correct(rows.length%2===0) || document.visibilityState!=='visible' ||
           !(current.start<=current.capture && current.capture<=current.dom)) throw Error('invalid state '+id);
        rows.push(current);
        current=null;
        return;
      }
    }while(performance.now()<deadline);
    throw Error('missing DOM '+id+' '+rows.length+' '+JSON.stringify(current));
  };
  window.getInputs=()=>{
    collect(po.takeRecords());
    return rows.map(({start,capture,dom})=>{
      const matches=events.filter(e=>Math.abs(e[0]-start)<0.11);
      return [start,capture,dom,matches.length===1?matches[0]:null,matches.length];
    });
  };
}

async function measure(page, config){
  const {base,plans,trace,seed}=config;
  const browser=page.context().browser(),results=[];
  for(const {id,key,target,warm,count} of plans){
    const context=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
    try{
      const p=await context.newPage(),errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      p.on('requestfailed',r=>errors.push(r.url()));
      p.setDefaultTimeout(6000);
      await p.goto(base+'/'+id+'-'+seed+'/br/'+key+'/index.html');
      const n=Number(id.split('-')[1]||0);
      let pos;
      if(id==='I04') await p.locator('#search input').focus();
      else if(id==='I05'){
        await p.locator('select').selectOption('13');
        await p.locator('form input').first().fill('東');
      }else{
        if(n) await p.locator('nav').getByText('W'+n,{exact:true}).click();
        const box=await p.locator('nav button').nth(id==='I01'?0:1).boundingBox();
        pos=[box.x+box.width/2,box.y+box.height/2];
        await p.mouse.move(...pos);
      }
      await p.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true)))));
      await p.evaluate(instrument,{id,trace});
      let stop;
      for(let i=0;i<warm+count;i++){
        if(trace && i===warm) stop=await beginTrace(context,p);
        // Vary input phase without adding artificial work inside an event.
        await p.waitForTimeout((seed+7*i)%19);
        if(pos) await p.mouse.click(...pos);
        else if(i%2) await p.keyboard.press('Backspace');
        else await p.keyboard.insertText('京');
        await p.evaluate(()=>window.finishInput());
        if(errors.length) throw Error(errors.join(','));
        if(trace && i>=warm) await p.waitForTimeout(75);
      }
      await p.waitForTimeout(180);
      const log=trace?await stop():null;
      const rows=await p.evaluate(()=>window.getInputs());
      if(rows.length!==warm+count || errors.length) throw Error(id+' '+errors.join(','));
      results.push({id,target,warm,rows,log});
    }finally{await context.close()}
  }
  return {version:browser.version(),results};
}
