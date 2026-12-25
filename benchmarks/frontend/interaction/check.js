// This driver runs in playwright-cli. Only the DOM oracle runs in the page.
async function check(page, files, test, sizes){
  const browser=page.context().browser();
  const context=await browser.newContext({viewport:{width:1280,height:800},locale:'ja-JP',serviceWorkers:'block'});
  const p=await context.newPage(), errors=[], steps=[];
  p.setDefaultTimeout(15000);
  p.on('pageerror', e=>errors.push(String(e)));
  await p.route('**/*',route=>{
    const url=new URL(route.request().url());
    const key=url.pathname.slice(1)||'index.html';
    if(url.origin==='http://localhost' && Object.hasOwn(files,key)) return route.fulfill({path:files[key]});
    errors.push(url.href);
    return route.abort();
  });
  async function press(text){
    const scope=test==='board'?p.locator('nav'):p;
    await scope.getByText(text,{exact:true}).click();
  }
  async function assertView(label,fn,args){
    await p.evaluate(()=>new Promise(requestAnimationFrame));
    for(let i=0;i<2;i++){
      await p.evaluate(()=>new Promise(requestAnimationFrame));
      const result=await p.evaluate(fn,args);
      if(result || errors.length) throw Error(label+' '+(result||errors.join(',')));
    }
    steps.push(label);
  }
  function rows({n,op}){
    const ids=Array.from({length:n},(_,i)=>i);
    if(op===1) ids.push(n);
    if(op===2) ids.unshift(n);
    if(op===3) ids.splice(n/2,1);
    if(op===5) [ids[0],ids[n-1]]=[n-1,0];
    if(op===6) ids.reverse();
    const nodes=document.querySelectorAll('li');
    if(nodes.length!==ids.length) return 'length '+nodes.length;
    for(let i=0;i<ids.length;i++){
      const li=nodes[i],id=ids[i],field=li.querySelector('input');
      const changed=op===4 && id===n/2 || op===7 && id%10===0;
      if(li.querySelector('strong').textContent.trim()!==String(id) ||
        li.querySelector('span').textContent.trim()!==(changed?'B':'A')) return 'row '+i;
      if(op && id<n && (window.before[id][0]!==li || window.before[id][1]!==field ||
        field.value!=='memo'+id)) return 'lost identity/value '+id;
      if(op && id===n && field.value!=='') return 'new row inherited memo';
    }
    if(op===3 && window.before[n/2][0].isConnected) return 'deleted row still mounted';
  }
  try {
    await p.goto('http://localhost/');
    if(test==='board'){
      for(let i=0;i<4;i++){
        await press(i%2?'完了':'開始');
        await assertView('I01/'+i, value=>document.querySelector('button').textContent.trim()!==value?'label':null,i%2?'開始':'完了');
      }
      for(const n of [1,10,100]){
        await press('W'+n);
        for(let i=0;i<3;i++){
          if(i) await press('toggle');
          await assertView((n===1?'I02':'I03')+'/'+n+'/'+i,([n,i])=>{
            const nodes=[...document.querySelectorAll('aside span')];
            if(nodes.length!==n || nodes.some(el=>el.textContent.trim()!==(i===1?'ダークに変更':'ライトに変更'))) return 'watchers '+nodes.length;
          },[n,i]);
        }
      }
      for(const n of sizes){
        for(let op=1;op<=7;op++){
          await press('N'+n);
          await assertView('baseline/'+n+'/'+op,rows,{n,op:0});
          await p.evaluate(()=>{window.before=Array.from(document.querySelectorAll('li'),(li,i)=>{
            const input=li.querySelector('input');
            input.value='memo'+i;
            return [li,input];
          })});
          await press('L0'+op);
          await assertView('L0'+op+'/'+n,rows,{n,op});
        }
      }
    }else{
      await press('ライトに変更');
      for(let i=0;i<10;i++){
        await p.locator('input[type=search]').fill('Store 一覧');
        await p.waitForFunction(()=>document.querySelectorAll('li').length===2);
        await p.locator('li input').first().fill('memo');
        await assertView('T03/search/'+i,()=>{
          if(document.querySelectorAll('li').length!==2 || document.querySelector('li input').value!=='memo') return 'search';
        });
        await p.evaluate(()=>{window.old=document.querySelector('li input')});
        await press('編集');
        await assertView('T01/'+i,()=>{
          if(!window.old || window.old.isConnected || document.querySelector('li') ||
            document.querySelector('[data-theme=light] form input')?.value!=='' || document.querySelector('select').value!=='' || document.querySelector('form input[type=checkbox]').checked || document.querySelector('textarea').value!=='初期値' || !document.querySelector('button[type=submit]').disabled) return 'edit';
        });
        await press('読み込み');
        await p.locator('textarea').fill('dirty');
        await assertView('T03/form/'+i,()=>{
          if(document.querySelector('form input').value!=='東京' || document.querySelector('button[type=submit]').disabled || document.querySelector('textarea').value!=='dirty') return 'form';
        });
        await p.evaluate(()=>{window.old=document.querySelector('form')});
        await press('記事');
        await assertView('T02/'+i,()=>{
          if(!window.old || window.old.isConnected || document.querySelector('form') ||
            document.querySelectorAll('[data-theme=light] li').length!==6 ||
            document.querySelector('input[type=search]').value!=='' ||
            [...document.querySelectorAll('li input')].some(e=>e.value)) return 'list';
        });
      }
    }
    return {browser:browser.version(),steps,status:'PASS'};
  }catch(e){return {browser:browser.version(),steps,status:'FAIL',error:String(e),errors}}
  finally{await context.close()}
}
