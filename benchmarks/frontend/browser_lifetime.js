// Diagnostic copies only. Compare each notification prefix with the expected owner.
async function regression({base,order}){
  // CLI open takes an initial snapshot. Create the first fixture only after it finishes.
  while(await (await fetch('ready')).text()!=='ok')await new Promise(r=>setTimeout(r,50));
  async function send(x){
    const res=await fetch(base+'record',{method:'POST',body:JSON.stringify(x)});
    if(!res.ok)throw Error('record');
  }
  await send({phase:'environment',ua:navigator.userAgent});
  const frame=()=>new Promise(requestAnimationFrame);
  for(const t of order){
    const el=document.createElement('iframe');
    el.width=1280;el.height=800;
    const expected=[];
    try{
      const loaded=new Promise(ok=>el.onload=ok);
      el.src=base+'probe/'+t+'/index.html';
      document.body.append(el);
      await loaded;
      const w=el.contentWindow,d=w.document;
      const $=s=>d.querySelector(s);
      const button=name=>Array.from(d.querySelectorAll('button')).find(e=>e.textContent.trim()===name);
      const assert=(ok,label)=>{if(!ok)throw Error(label)};
      let light=false;
      async function verify(i){
        expected.push(String(1000+i*10+(light?2:1)));
        for(let j=0;j<120;j++){
          await frame();
          if(w.deliveries.length>=expected.length)break;
        }
        await frame();await frame();
        assert(d.visibilityState==='visible'&&$('[data-theme]')?.dataset.theme===(light?'light':'dark'),'theme or visibility');
        assert(JSON.stringify(w.deliveries)===JSON.stringify(expected),'subscription '+i);
      }
      for(let i=1;i<=21;i++){
        await verify(i);
        const input=$(i%2?'input[type=search]':'textarea');
        assert(input,'screen '+i);
        input.focus({preventScroll:true});
        input.setSelectionRange(0,0);
        button(light?'ダークに変更':'ライトに変更').click();
        light=!light;
        await verify(i);
        assert(d.activeElement===input&&input.selectionStart===0&&input.selectionEnd===0,'focus '+i);
        if(i!==21){
          button(i%2?'編集':'記事').click();
          for(let j=0;j<120&&input.isConnected;j++)await frame();
          assert(!input.isConnected,'detach '+i);
        }
      }
      await send({phase:'check',t,notifications:w.deliveries,focus:21,detached:20});
    }catch(e){
      await send({phase:'failure',t,error:String(e),expected,actual:el.contentWindow.deliveries});
    }finally{el.remove()}
  }
  await send({phase:'done'});
  document.querySelector('p').textContent='Naxus M26.4.4　購読検査終了';
}
