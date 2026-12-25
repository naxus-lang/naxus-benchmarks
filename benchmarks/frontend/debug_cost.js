// Measurement HTML only. No CLI evaluation. Both launches share this driver.
(async()=>{
  const frame=()=>new Promise(requestAnimationFrame);
  const $=s=>document.querySelector(s);
  while(document.querySelectorAll('li').length!==6)await frame();
  const nav=document.querySelectorAll('nav button');
  const attached=typeof globalThis[Symbol.for('naxus.components')]?.state==='function';
  const rows=[];
  let current;
  const observer=new MutationObserver(()=>{
    const end=performance.now();
    if(current && (current.edit?!!$('form')&&!$('li') : !$('form')&&document.querySelectorAll('li').length===6)){
      rows.push([current.edit,current.trusted,Math.round((end-current.start)*1000)]);
      current=null;
    }
  });
  document.addEventListener('click',e=>{
    if(current || ![nav[0],nav[1]].includes(e.target))throw Error('input');
    current={start:performance.now(),edit:e.target===nav[1],trusted:e.isTrusted};
  },true);
  observer.observe($('#app'),{subtree:true,childList:true});
  async function report(){
    const data=[attached,navigator.userAgent,innerWidth,innerHeight,rows];
    const res=await fetch('API_ORIGIN/TOKEN/'+encodeURIComponent(JSON.stringify(data)));
    if(!res.ok)throw Error('collector');
    if(data[4].length===160)rows.length=0;
  }
  if(COMMANDS){
    await report();
    while(rows.length<80)await frame();
  }else{
    for(let i=0;i<160;i++){
      await frame();
      nav[1-i%2].click();
      await frame();
      if(current || rows.length!==i+1)throw Error('DOM');
    }
  }
  await report();
})().catch(e=>fetch("API_ORIGIN/TOKEN/error-"+encodeURIComponent(String(e))));
