/* Compact menu for every single-choice <select>. The select stays the source of
 * truth, so forms, labels and change handlers keep working. Browsers without
 * the Popover API keep their own picker. Styles live here because the
 * standalone teacher pages share this file and allow no inline styles. */
(()=>{
 'use strict';
 if(window.studioSelectMenu||!HTMLElement.prototype.showPopover||!('adoptedStyleSheets' in document))return;
 window.studioSelectMenu=true;
 const sheet=new CSSStyleSheet();
 sheet.replaceSync(`
#studioSelectMenu{position:fixed;inset:auto;margin:0;box-sizing:border-box;padding:4px;overflow-y:auto;overscroll-behavior:contain;
 border:1px solid var(--studio-surface-border,#cbd0d7);border-radius:12px;background:var(--studio-surface,#fff);color:var(--studio-ui-ink,#1f2937);
 box-shadow:0 6px 20px rgb(31 41 55/.16);font:400 16px/1.35 var(--studio-ui-font,system-ui,sans-serif);text-align:start;letter-spacing:normal;outline:0}
#studioSelectMenu .select-menu-option{display:flex;align-items:center;gap:8px;box-sizing:border-box;min-height:44px;padding:6px 10px;margin:0;border-radius:8px;
 cursor:pointer;overflow-wrap:anywhere;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;outline:0}
#studioSelectMenu .select-menu-option>span{flex:1;min-width:0}
#studioSelectMenu svg{flex:none;width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#studioSelectMenu .select-menu-check{visibility:hidden}
#studioSelectMenu [aria-selected=true]{background:var(--studio-lavender-surface,#eee8f5);color:var(--studio-lavender-ink,#594578)}
#studioSelectMenu [aria-selected=true] .select-menu-check{visibility:visible}
#studioSelectMenu [aria-disabled=true]{color:var(--studio-ui-disabled,#65707d);cursor:default}
#studioSelectMenu .select-menu-group{padding:8px 10px 4px;font-size:14px;color:var(--studio-ui-muted,#404b57)}
@media(hover:hover){#studioSelectMenu .select-menu-option:not([aria-selected=true],[aria-disabled=true]):hover{background:#f3f4f6}}
#studioSelectMenu .select-menu-option:focus-visible{box-shadow:inset 0 0 0 2px var(--studio-ui-focus,#71559a)}
@media print{#studioSelectMenu{display:none}}`);
 document.adoptedStyleSheets=[...document.adoptedStyleSheets,sheet];

 const icons={
  check:'M5 12.5l4.5 4.5L19 7.5',
  lock:'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  people:'M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 19v-1a5 5 0 0 1 5-4h2a5 5 0 0 1 5 4v1M16 5.3a3 3 0 0 1 0 5.4M18 14.4a5 5 0 0 1 3 3.6v1',
  globe:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18'
 };
 // Focusing a select on iOS opens its picker, so leave the focus alone there.
 const ios=/iP(hone|ad|od)/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 let select=null,menu=null,rows=[],session=null,touch=null,typed='',typedAt=0;

 const element=(tag,cls,text)=>{
  const node=document.createElement(tag);node.className=cls;
  if(text!==undefined)node.textContent=text;
  return node;
 };
 function icon(name,cls){
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');if(cls)svg.setAttribute('class',cls);
  path.setAttribute('d',icons[name]);svg.append(path);return svg;
 }
 const usable=node=>node instanceof HTMLSelectElement&&!node.multiple&&node.size<2&&!node.matches(':disabled');
 const inMenu=node=>!!menu&&node instanceof Node&&menu.contains(node);

 function close(restore=false){
  if(!menu)return;
  const owner=select,panel=menu;
  session.abort();select=menu=session=null;rows=[];
  if(restore&&!ios&&owner.isConnected)owner.focus({preventScroll:true});
  panel.remove();
 }
 function fit(){
  if(!menu)return;
  const rect=select.getBoundingClientRect(),view=window.visualViewport;
  const area={left:view?.offsetLeft||0,top:view?.offsetTop||0,width:view?.width||innerWidth,height:view?.height||innerHeight};
  if(!select.isConnected||!rect.width||rect.bottom<=area.top||rect.top>=area.top+area.height){close();return}
  // Viewport rectangles include CSS zoom. Fixed coordinates use the menu's own units.
  const scale=menu.getBoundingClientRect().width/menu.offsetWidth||1,gap=4,edge=8;
  const left=rect.left/scale,right=rect.right/scale,top=rect.top/scale,bottom=rect.bottom/scale;
  const minX=area.left/scale+edge,maxX=(area.left+area.width)/scale-edge,minY=area.top/scale+edge,maxY=(area.top+area.height)/scale-edge;
  menu.style.maxWidth=Math.max(0,maxX-minX)+'px';
  menu.style.minWidth=Math.min(Math.max(right-left,select.dataset.menuIcons?168:96),maxX-minX)+'px';
  const above=top-gap-minY,below=maxY-bottom-gap,needed=menu.scrollHeight+2;
  const preferTop=select.dataset.menuSide==='top';
  const up=preferTop?above>=needed||above>=below:below<needed&&above>below;
  menu.style.maxHeight=Math.max(0,Math.min(up?above:below,420))+'px';
  const width=menu.offsetWidth,start=preferTop?right-width:left;
  menu.style.left=Math.max(minX,Math.min(start,maxX-width))+'px';
  menu.style.top=(up?top-gap-menu.offsetHeight:bottom+gap)+'px';
 }
 function open(owner){
  close();
  if(!usable(owner)||!owner.isConnected)return;
  select=owner;menu=element('div','');session=new AbortController();
  const {signal}=session;
  menu.id='studioSelectMenu';menu.popover='manual';menu.tabIndex=-1;menu.setAttribute('role','listbox');
  menu.setAttribute('aria-label',owner.getAttribute('aria-label')||owner.labels?.[0]&&[...owner.labels[0].childNodes].filter(node=>node!==owner&&!node.contains(owner)).map(node=>node.textContent).join(' ').trim()||'선택');
  const names=(owner.dataset.menuIcons||'').split(' ');
  function add(option,parent){
   if(option.hidden)return;
   const row=element('div','select-menu-option'),name=names[option.index];
   row.tabIndex=-1;row.setAttribute('role','option');row.setAttribute('aria-selected',String(option.selected));
   if(option.disabled||option.parentElement.disabled)row.setAttribute('aria-disabled','true');
   if(Object.hasOwn(icons,name))row.append(icon(name));
   row.append(element('span','',option.label),icon('check','select-menu-check'));
   parent.append(row);rows.push({row,option});
  }
  for(const child of owner.children){
   if(child instanceof HTMLOptGroupElement){
    if(child.hidden)continue;
    const group=element('div',''),title=element('div','select-menu-group',child.label);
    title.setAttribute('aria-hidden','true');group.setAttribute('role','group');group.setAttribute('aria-label',child.label);
    group.append(title);menu.append(group);for(const option of child.children)add(option,group);
   }else if(child instanceof HTMLOptionElement)add(child,menu);
  }
  if(!rows.length){select=menu=session=null;return}
  // Content outside a modal dialog is inert, so the menu joins the select's dialog.
  (owner.closest('dialog[open]')||document.body).append(menu);
  menu.showPopover();fit();if(!menu)return;
  const current=rows.find(item=>item.option.selected)||rows.find(item=>!item.row.hasAttribute('aria-disabled'));
  if(current){
   menu.scrollTop=current.row.offsetTop-(menu.clientHeight-current.row.offsetHeight)/2;
   current.row.focus({preventScroll:true});
  }
  addEventListener('resize',fit,{signal});
  visualViewport?.addEventListener('resize',fit,{signal});visualViewport?.addEventListener('scroll',fit,{signal});
  document.addEventListener('scroll',event=>{if(!inMenu(event.target))fit()},{signal,capture:true,passive:true});
  addEventListener('popstate',()=>close(),{signal});addEventListener('hashchange',()=>close(),{signal});
  // A refreshed list or a view change must not leave stale choices on screen.
  const changed=new MutationObserver(()=>close());changed.observe(owner,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled']});
  const moved=new MutationObserver(()=>fit());moved.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden','open']});
  signal.addEventListener('abort',()=>{changed.disconnect();moved.disconnect()});
  // The Android back gesture closes the menu before it leaves the page.
  if(typeof CloseWatcher==='function'){
   try{const watcher=new CloseWatcher();watcher.onclose=()=>close(true);signal.addEventListener('abort',()=>{watcher.onclose=null;watcher.destroy()})}catch{}
  }
 }
 function choose(row){
  const item=rows.find(item=>item.row===row),owner=select;
  if(!item||row.hasAttribute('aria-disabled'))return;
  const valid=owner.contains(item.option)&&usable(owner),changed=!item.option.selected;
  close(true);
  if(!valid||!changed)return;
  item.option.selected=true;
  owner.dispatchEvent(new Event('input',{bubbles:true,composed:true}));
  owner.dispatchEvent(new Event('change',{bubbles:true}));
 }
 function find(key){
  const now=Date.now();typed=now-typedAt>700?key:typed+key;typedAt=now;
  const at=rows.findIndex(item=>item.row===document.activeElement),query=[...typed].every(letter=>letter===typed[0])?typed[0]:typed;
  const order=rows.slice(at+(query.length===1?1:0)).concat(rows);
  order.find(item=>!item.row.hasAttribute('aria-disabled')&&item.option.label.trim().toLowerCase().startsWith(query.toLowerCase()))?.row.focus();
 }
 function menuKey(event){
  const active=rows.filter(item=>!item.row.hasAttribute('aria-disabled')).map(item=>item.row),at=active.indexOf(document.activeElement);
  const go=index=>active[Math.max(0,Math.min(active.length-1,index))]?.focus();
  const {key}=event;
  if(key==='Escape'){close(true)}
  else if(key==='Tab'){close(true);return}
  else if(key==='Enter'||(key===' '&&Date.now()-typedAt>700))choose(document.activeElement);
  else if(key==='ArrowDown')go(at+1);
  else if(key==='ArrowUp')go(at<0?active.length-1:at-1);
  else if(key==='Home'||key==='PageUp')go(key==='Home'?0:at-6);
  else if(key==='End'||key==='PageDown')go(key==='End'?active.length-1:at+6);
  else if(key.length===1&&!event.ctrlKey&&!event.metaKey&&!event.altKey)find(key);
  else return;
  event.preventDefault();
 }

 // Events inside the menu stop at the window. Panels that close on an outside
 // tap or focus change would otherwise treat the menu as outside their own area.
 for(const type of ['pointerdown','pointerup','mousedown','mouseup','click','touchstart','touchend','focusin','focusout','keydown','keyup'])
  addEventListener(type,event=>{
   if(!inMenu(event.target)){
    if(type==='focusout'&&inMenu(event.relatedTarget))event.stopImmediatePropagation();
    return;
   }
   event.stopImmediatePropagation();
   if(type==='mousedown')event.preventDefault();
   if(type==='click'){const row=event.target.closest('.select-menu-option');if(row)choose(row)}
   if(type==='keydown'&&!event.isComposing)menuKey(event);
  },{capture:true,passive:type==='touchstart'});

 addEventListener('pointerdown',event=>{if(menu&&event.target!==select)close()},true);
 addEventListener('focusin',event=>{if(menu&&event.target!==select)close()},true);
 addEventListener('mousedown',event=>{
  const owner=event.target;
  if(event.button!==0||!usable(owner))return;
  event.preventDefault();
  const again=select===owner;
  // Run after the select's own handler, which may save an editor selection.
  setTimeout(()=>again?close(true):open(owner));
 },true);
 // A tap must not reach the system picker. Swipes that start on a select still scroll.
 addEventListener('touchstart',event=>{
  const point=event.touches[0];
  touch=event.touches.length===1&&usable(event.target)?{owner:event.target,x:point.clientX,y:point.clientY}:null;
 },{capture:true,passive:true});
 addEventListener('touchmove',event=>{
  const point=event.touches[0];
  if(touch&&Math.hypot(point.clientX-touch.x,point.clientY-touch.y)>10)touch=null;
 },{capture:true,passive:true});
 addEventListener('touchcancel',()=>{touch=null},true);
 addEventListener('touchend',event=>{
  const owner=touch?.owner;touch=null;
  if(!owner||event.target!==owner||!event.cancelable)return;
  event.preventDefault();
  owner.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,cancelable:true,view:window}));
 },{capture:true,passive:false});
 addEventListener('click',event=>{
  if(!ios||!(event.target instanceof Element)||event.target.closest('button,a,input,select,textarea,summary'))return;
  const owner=event.target.closest('label')?.control;
  if(owner instanceof HTMLSelectElement&&usable(owner)){event.preventDefault();open(owner)}
 },true);
 addEventListener('keydown',event=>{
  if(event.defaultPrevented||event.isComposing||event.ctrlKey||event.metaKey||!usable(event.target)||![' ','Enter','ArrowDown','ArrowUp'].includes(event.key))return;
  event.preventDefault();open(event.target);
 },true);
})();
