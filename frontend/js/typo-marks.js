// Red lines under English typos in the journal, topic and note editors, on every device.
// The browser's own spelling check stays on for its right-click suggestions, but many devices
// have no English dictionary, and none marks text that was already there. The word list is a
// file of this site. Nothing that is written leaves the browser, and the text itself is never changed.
window.StudioTypoMarks=(()=>{
 'use strict';
 const list='/static/spelling/en-01edea2cc126.txt';
 const noteForms=':is(#noteForm,#inlineNoteForm,#materialNoteForm,#studentNoteForm)';
 const editors=noteForms+' .rich-editor,'+noteForms+' textarea,'+noteForms+' input[name="title"],#diaryTopicManager textarea,#studentJournalPage .diary-rich-editor';
 const blocks=/^(?:P|DIV|LI|UL|OL|H[1-6]|BLOCKQUOTE|TABLE|TBODY|TR|TD|TH|BR|IMG)$/;
 const name='studio-typo',watched=new Map(),supported=()=>!!window.CSS?.highlights&&typeof Highlight==='function';
 let words=null,loading=null,painting=0;
 function unpack(text){
  const found=new Set();let previous='';
  for(const line of text.split('\n')){previous=previous.slice(0,parseInt(line[0],36))+line.slice(1);found.add(previous)}
  return found;
 }
 function load(){
  return loading??=fetch(list).then(r=>{if(!r.ok)throw Error('word list');return r.text()}).then(text=>{words=unpack(text)})
   .catch(()=>{setTimeout(()=>{loading=null},30000)});
 }
 // One slip away from a real word: a missing, extra, wrong or swapped letter.
 function nearWord(word){
  const letters='abcdefghijklmnopqrstuvwxyz';
  for(let i=0;i<=word.length;i++){
   const a=word.slice(0,i),b=word.slice(i);
   if(b&&words.has(a+b.slice(1))||b.length>1&&words.has(a+b[1]+b[0]+b.slice(2)))return true;
   for(const c of letters)if(words.has(a+c+b)||b&&words.has(a+c+b.slice(1)))return true;
  }
  return false;
 }
 function correct(word){
  const plain=word.replace(/’/g,"'").replace(/'s$|'$/i,''),lower=plain.toLowerCase();
  if(plain.length<3||words.has(plain))return true;
  if(plain===plain.toUpperCase())return true;
  // Names are not typos. A capitalized word counts only when it is one slip from a real word.
  if(plain[0]!==lower[0])return words.has(lower)||plain.slice(1)!==lower.slice(1)||plain.length<5||!nearWord(lower);
  return false;
 }
 /* Start and end of every typo in plain text. `caret` leaves the word being typed alone. */
 function find(text,caret=-1){
  if(!words)return [];
  const skip=[...text.matchAll(/\S*(?:@|:\/\/|www\.|[a-z]\.(?:com|net|org|kr|io|be|tv)\b)\S*/gi)].map(m=>[m.index,m.index+m[0].length]),found=[];
  for(const m of text.matchAll(/[A-Za-z\u00c0-\u024f]+(?:['’][A-Za-z]+)*/g)){
   const from=m.index,to=from+m[0].length;
   if(caret===to||/[\d_#/\\]/.test(text[from-1]||'')||/[\d_/\\]/.test(text[to]||'')||skip.some(([a,b])=>from<b&&to>a))continue;
   if(!correct(m[0]))found.push([from,to]);
  }
  return found;
 }
 const isField=el=>el.tagName==='TEXTAREA'||el.tagName==='INPUT';
 // Formatting may split a word over several text nodes, so read the whole block as one text.
 function readRich(root){
  const nodes=[];let text='';
  const walk=parent=>{for(const node of parent.childNodes){
   if(node.nodeType===3){nodes.push([node,text.length]);text+=node.data}
   else if(node.nodeType===1){
    const block=blocks.test(node.tagName);
    if(block)text+='\n';
    if(node.isContentEditable!==false)walk(node);
    if(block)text+='\n';
   }
  }};
  walk(root);
  const at=(offset,end)=>{
   for(let i=nodes.length-1;i>=0;i--){const [node,start]=nodes[i];if(end?start<offset:start<=offset)return [node,Math.min(offset-start,node.length)]}
  };
  return {text,nodes,range:(from,to)=>{const range=document.createRange();range.setStart(...at(from,false));range.setEnd(...at(to,true));return range}};
 }
 function caretIn(el,rich){
  if(document.activeElement!==el)return -1;
  if(isField(el))return el.selectionStart===el.selectionEnd?el.selectionStart:-1;
  const s=getSelection();if(!s.isCollapsed)return -1;
  const hit=rich.nodes.find(([node])=>node===s.anchorNode);
  return hit?hit[1]+s.anchorOffset:-1;
 }
 // A field cannot carry marks itself. An invisible copy of its text lies on top and shows only the lines.
 function place(el,state){
  const copy=state.copy,style=getComputedStyle(el);
  for(const key of ['fontFamily','fontSize','fontWeight','fontStyle','lineHeight','letterSpacing','wordSpacing','textAlign','textIndent','textTransform','direction',
   'paddingTop','paddingRight','paddingBottom','paddingLeft','borderTopWidth','borderRightWidth','borderBottomWidth','borderLeftWidth'])copy.style[key]=style[key];
  copy.style.left=el.offsetLeft+'px';copy.style.top=el.offsetTop+'px';copy.style.width=el.offsetWidth+'px';copy.style.height=el.offsetHeight+'px';
  if(el.tagName==='INPUT'){copy.style.whiteSpace='pre';copy.style.lineHeight=el.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)+'px'}
  copy.hidden=!el.offsetWidth;copy.scrollTop=el.scrollTop;copy.scrollLeft=el.scrollLeft;
 }
 function paint(){
  cancelAnimationFrame(painting);
  painting=requestAnimationFrame(()=>{
   const ranges=[];
   for(const [el,state] of watched)if(el.isConnected)ranges.push(...state.ranges);else drop(el,state);
   if(ranges.length)CSS.highlights.set(name,new Highlight(...ranges));else CSS.highlights.delete(name);
  });
 }
 function drop(el,state){clearTimeout(state.timer);state.watch?.disconnect();state.copy?.remove();seen?.unobserve(el);sizes?.unobserve(el);watched.delete(el)}
 function check(el,typing=false){
  const state=watched.get(el);if(!state||!words||!el.isConnected)return;
  if(isField(el)){
   const text=el.value;state.text=text;
   if(!state.copy){
    state.copy=make('div','typo-copy');state.copy.setAttribute('aria-hidden','true');el.after(state.copy);
    el.addEventListener('scroll',()=>place(el,state),{passive:true});sizes?.observe(el);if(el.offsetParent)sizes?.observe(el.offsetParent);
   }
   // The last empty line needs a character to keep its height.
   state.copy.textContent=text+'\u200b';place(el,state);
   const node=state.copy.firstChild;
   state.ranges=find(text,typing?caretIn(el):-1).map(([from,to])=>{const range=document.createRange();range.setStart(node,from);range.setEnd(node,to);return range});
  }else{
   const rich=readRich(el);
   state.ranges=find(rich.text,typing?caretIn(el,rich):-1).map(([from,to])=>rich.range(from,to));
  }
  el.classList.add('typo-marked');paint();
 }
 function schedule(el){
  const state=watched.get(el);if(!state?.visible)return;
  clearTimeout(state.timer);
  // Mark finished words soon, and the word at the caret after a pause.
  state.timer=setTimeout(()=>{check(el,true);state.timer=setTimeout(()=>{state.timer=0;check(el)},1200)},250);
 }
 const seen=typeof IntersectionObserver==='function'?new IntersectionObserver(entries=>{
  for(const entry of entries){
   const state=watched.get(entry.target);if(!state)continue;
   state.visible=entry.isIntersecting;
   if(state.visible)void load().then(()=>check(entry.target));
  }
 },{rootMargin:'300px 0px'}):null;
 const sizes=typeof ResizeObserver==='function'?new ResizeObserver(()=>{for(const [el,state] of watched)if(state.copy&&el.isConnected)place(el,state)}):null;
 function watch(el){
  if(!supported()||!seen||watched.has(el)||!el.matches(editors))return;
  const state={ranges:[],visible:false,timer:0};watched.set(el,state);
  el.addEventListener('input',()=>schedule(el));
  el.addEventListener('blur',()=>{if(state.visible)check(el)});
  if(!isField(el)){state.watch=new MutationObserver(()=>schedule(el));state.watch.observe(el,{childList:true,characterData:true,subtree:true})}
  seen.observe(el);
 }
 // Opening another note or draft fills a field without an input event.
 setInterval(()=>{
  if(document.hidden)return;
  for(const [el,state] of watched)if(!el.isConnected){drop(el,state);paint()}else if(state.visible&&isField(el)&&words&&state.text!==el.value&&!state.timer)check(el);
 },1500);
 const scan=root=>{if(root.matches?.(editors))watch(root);root.querySelectorAll?.(editors).forEach(watch)};
 scan(document);
 new MutationObserver(records=>{for(const r of records)for(const node of r.addedNodes)if(node.nodeType===1&&!node.classList.contains('typo-copy'))scan(node)}).observe(document.body,{childList:true,subtree:true});
 return Object.freeze({find,unpack,use:set=>{words=set}});
})();
