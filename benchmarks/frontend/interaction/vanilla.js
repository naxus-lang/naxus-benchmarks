import {snapshot} from './model.js';
const root=document.querySelector('#app');
root.innerHTML='<nav>CONTROLS</nav><aside></aside><ul></ul>';
const list=root.querySelector('ul'), aside=root.querySelector('aside');
let size=0,light=false;
const subscribers=new Set();
function watch(n){
  subscribers.clear();
  aside.replaceChildren();
  for(let i=0;i<n;i++){
    const field=document.createElement('span');
    aside.append(field);
    const render=()=>field.textContent=light?'ダークに変更':'ライトに変更';
    subscribers.add(render);
    render();
  }
}
function toggle(){light=!light;subscribers.forEach(render=>render())}
function change(){const b=root.querySelector('button'); b.textContent=b.textContent==='開始'?'完了':'開始'}
function setup(n){size=n;apply(0)}
let previous=new Map();
function apply(op){
  const next=new Map();
  let cursor=list.firstChild;
  for(const row of snapshot(size,op)){
    let li=previous.get(row.id);
    if(!li){
      li=document.createElement('li');
      li.innerHTML='<strong></strong><span></span><input>';
      li.firstChild.textContent=row.id;
    }
    if(li.children[1].textContent!==row.title) li.children[1].textContent=row.title;
    if(li!==cursor) list.insertBefore(li,cursor);
    cursor=li.nextSibling;
    next.set(row.id,li);
  }
  for(const [id,node] of previous) if(!next.has(id)) node.remove();
  previous=next;
}
const actions={change,toggle,setup,apply,watch};
for(const b of root.querySelectorAll('button')){
  const [action,n]=b.dataset.action.split(':');
  b.onclick=()=>actions[action](Number(n));
}
