/* Match digits to nearby Korean/English text without changing stored content. */
(()=>{
 'use strict';
 const excluded='script,style,template,svg,canvas,math,input,textarea,select,option,pre,code,.rich-editor,.rich-render,[contenteditable="true"],[data-studio-number-run]';
 const attr='data-studio-number-font';
 const english=/[A-Za-z\u00c0-\u024f\u1e00-\u1eff]/;
 const korean=/[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]/;
 const letter=c=>korean.test(c)?'korean':english.test(c)?'english':'';
 function numberContext(s,start,end){
  let before=null,after=null;
  for(let i=start-1;i>=0;i--){if(/[\n·|]/.test(s[i]))break;const lang=letter(s[i]);if(lang){before={lang,d:start-i-1};break}}
  for(let i=end;i<s.length;i++){if(/[\n·|]/.test(s[i]))break;const lang=letter(s[i]);if(lang){after={lang,d:i-end};break}}
  if(!before&&!after)return 'korean';
  return !before?after.lang:!after?before.lang:after.d<=before.d?after.lang:before.lang;
 }
 function format(el){
  if(!el||el.nodeType!==1||el.closest(excluded)||el.childElementCount)return;
  const s=el.textContent||'';
  const runs=Array.from(s.matchAll(/[0-9]+(?:[.,:/–—-][0-9]+)*/g),m=>({start:m.index,end:m.index+m[0].length,lang:numberContext(s,m.index,m.index+m[0].length)}));
  if(!runs.length||!runs.some(r=>r.lang==='english')){el.removeAttribute(attr);return;}
  if(runs.every(r=>r.lang==='english')){el.setAttribute(attr,'english');return;}
  el.removeAttribute(attr);
  if(el.childNodes.length!==1||el.firstChild.nodeType!==3)return;
  const out=document.createDocumentFragment();let pos=0;
  for(const r of runs){if(r.lang!=='english')continue;out.append(document.createTextNode(s.slice(pos,r.start)));const span=document.createElement('span');span.setAttribute(attr,'english');span.setAttribute('data-studio-number-run','');span.textContent=s.slice(r.start,r.end);out.append(span);pos=r.end;}
  out.append(document.createTextNode(s.slice(pos)));el.replaceChildren(out);
 }
 function scan(el){if(!el||el.nodeType!==1||el.closest(excluded))return;format(el);for(const child of el.querySelectorAll('*')){if(!child.childElementCount)format(child)}}
 function init(){scan(document.body);const observer=new MutationObserver(records=>{const roots=new Set();for(const r of records){if(r.type==='characterData')roots.add(r.target.parentElement);else{roots.add(r.target);for(const node of r.addedNodes)if(node.nodeType===1)roots.add(node)}}for(const el of roots){if(!el?.isConnected)continue;/* Only walk added subtrees, not the entire page on every change. */if(el.childElementCount){el.removeAttribute(attr);for(const child of el.children)if(!child.childElementCount)format(child)}else format(el)}for(const r of records)if(r.type==='childList')for(const node of r.addedNodes)if(node.nodeType===1&&node.isConnected)scan(node);});observer.observe(document.body,{subtree:true,childList:true,characterData:true});}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();