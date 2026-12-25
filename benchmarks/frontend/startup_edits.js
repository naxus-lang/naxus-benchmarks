// Separate functional inspection of the two edited bundles, outside all build timers.
async function edits(page,fixtures){
  const rows=[];
  for(const [key,files] of Object.entries(fixtures)){
    const [phase,a,t]=key.split('/');
    const context=await page.context().browser().newContext({serviceWorkers:'block'});
    try{
      const p=await context.newPage(), errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      await p.route('**/*',route=>{
        const url=route.request().url(), path=url.replace('http://localhost/','');
        return Object.hasOwn(files,path)?route.fulfill({path:files[path]}):route.abort();
      });
      await p.goto('http://localhost/index.html');
      const form=a==='A03', article=a==='A04', mini=a==='A01';
      const label=mini?'操作 開始':form?'初期化':article?'記事一覧':'都市名の検索';
      await p.getByText(label,{exact:true}).first().waitFor({timeout:3500});
      if(phase==='B04'){
        const action=mini?label:form?'読み込み':article?'クリア':'検索条件をクリア';
        await p.getByText(action,{exact:true}).first().click();
        await p.waitForFunction(a=>{
          const $=s=>document.querySelector(s);
          if(a==='A01')return $('button').textContent.trim()==='操作 終了';
          if(a==='A03')return $('form input').value==='東京'&&!$('input[type=checkbox]').checked;
          return $(a==='A04'?'input[type=search]':'#search input').value===(a==='A04'?'Store':'京') &&
            document.querySelectorAll('li').length===2;
        },a,{timeout:3500});
      }
      if(errors.length)throw Error(errors.join(','));
      rows.push(key);
    }catch(e){throw Error(key+' '+e)}finally{await context.close()}
  }
  return rows;
}
