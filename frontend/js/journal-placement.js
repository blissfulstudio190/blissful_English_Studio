// Journal decoration geometry. No Studio identity, booking, API or storage dependencies.
// Legacy v1 (x,y,pixels,angle) remains readable. V2 uses per-mille paper coordinates,
// long-edge per-mille width, angle, aspect ratio (width/height * 1000), layer.
const journalDecorSelector='[data-journal-photo],[data-journal-sticker]';
function journalGeometry(value){
 if(!/^\d{1,4},\d{1,4},\d{1,4},\d{1,3}(?:,\d{1,5},\d{1,2})?$/.test(value||''))return null;
 const [x,y,size,angle,ratio,layer]=value.split(',').map(Number);
 if(x>1000||y>1000||angle>=360)return null;
 if(ratio===undefined)return size>=44&&size<=120?{x,y,size,angle,ratio:1000,layer:1,legacy:true}:null;
 if(size<50||size>900||ratio<200||ratio>5000||layer<1||layer>33)return null;
 return {x,y,size,angle,ratio,layer,legacy:false};
}
function journalPlacement(el,value){
 const g=journalGeometry(value);if(!g||(el.hasAttribute('data-journal-photo')?g.legacy:g.ratio!==1000))return false;
 el.dataset.journalPlacement=value;
 const aspect=g.ratio/1000,w=Math.min(1,aspect),h=Math.min(1,1/aspect);
 const rad=g.angle*Math.PI/180,c=Math.abs(Math.cos(rad)),s=Math.abs(Math.sin(rad));
 const limit=el.hasAttribute('data-journal-photo')?220:120;
 const length=g.legacy?g.size+'px':'min('+g.size/10+'cqw, '+limit+'px)';
 const product=n=>'calc('+length+' * '+Number(n.toFixed(6))+')';
 const axis=(n,edge)=>'clamp('+edge+', '+n/10+'%, calc(100% - '+edge+'))';
 Object.assign(el.style,{width:product(w),height:product(h),left:axis(g.x,product((w*c+h*s)/2)),
  top:axis(g.y,product((w*s+h*c)/2)),transform:'translate(-50%, -50%) rotate('+g.angle+'deg)',zIndex:String(g.layer)});
 return true;
}
function clearJournalPlacement(el){
 delete el.dataset.journalPlacement;
 for(const key of ['width','height','left','top','transform','z-index'])el.style.removeProperty(key);
 if(!el.getAttribute('style'))el.removeAttribute('style');
}
function journalDecorationGeometry(mark,ed){
 const existing=journalGeometry(mark.dataset.journalPlacement);
 if(existing&&!existing.legacy)return existing;
 const photo=mark.hasAttribute('data-journal-photo');
 const ratio=photo?Math.round(1000*(mark.naturalWidth||1)/(mark.naturalHeight||1)):1000;
 const size=existing?Math.round(existing.size*1000/Math.max(1,ed.clientWidth)):photo?400:180;
 return {size:Math.max(50,Math.min(900,size)),angle:existing?.angle||0,ratio:Math.max(200,Math.min(5000,ratio)),layer:existing?.layer||1};
}
function journalDecorationCenter(mark,ed){
 const box=mark.getBoundingClientRect(),area=ed.getBoundingClientRect();
 return [box.left+box.width/2-area.left-ed.clientLeft,box.top+box.height/2-area.top-ed.clientTop];
}
function placeJournalDecoration(mark,ed,x,y,g){
 const unit=n=>Math.max(0,Math.min(1000,Math.round(1000*n)));
 return journalPlacement(mark,[unit(x/Math.max(1,ed.clientWidth)),unit(y/Math.max(1,ed.clientHeight)),
  g.size,(g.angle+360)%360,g.ratio,g.layer].join(','));
}
// Preserve relative stacking for all other objects. No dependency on the editor UI.
function reorderJournalDecoration(mark,ed,toFront){
 const others=[...ed.querySelectorAll('[data-journal-placement]')].filter(el=>el!==mark)
   .sort((a,b)=>journalDecorationGeometry(a,ed).layer-journalDecorationGeometry(b,ed).layer);
 const ordered=toFront?[...others,mark]:[mark,...others];
 for(const [i,item] of ordered.entries()){
  const g=journalDecorationGeometry(item,ed),prev=journalGeometry(item.dataset.journalPlacement);
  const layer=Math.min(33,i+1);
  if(prev)journalPlacement(item,[prev.x,prev.y,g.size,g.angle,g.ratio,layer].join(','));
  else placeJournalDecoration(item,ed,...journalDecorationCenter(item,ed),{...g,layer});
 }
}
// Pointer capture lets touch/mouse drag outside a mark without stealing text selections.
// The host chooses when to persist (only after a committed gesture).
function bindJournalDecorationDrag(ed,{enabled,select,change}){
 let drag=null;
 ed.addEventListener('pointerdown',e=>{
  const mark=e.target.closest(journalDecorSelector);
  if(!mark||!enabled()||!e.isPrimary||e.button!==0||drag)return;
  e.preventDefault();
  const rect=mark.getBoundingClientRect();
  drag={id:e.pointerId,mark,x:e.clientX,y:e.clientY,dx:rect.left+rect.width/2-e.clientX,
   dy:rect.top+rect.height/2-e.clientY,original:mark.dataset.journalPlacement,g:journalDecorationGeometry(mark,ed)};
  mark.setPointerCapture(e.pointerId);
 });
 ed.addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId||!enabled())return;
  if(!drag.moved&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return;
  drag.moved=true;
  const area=ed.getBoundingClientRect();
  placeJournalDecoration(drag.mark,ed,e.clientX+drag.dx-area.left-ed.clientLeft,
   e.clientY+drag.dy-area.top-ed.clientTop,drag.g);
 });
 function finish(e){
  if(drag?.id!==e.pointerId)return;
  const {mark,moved,original}=drag;drag=null;
  if(e.type==='pointerup'&&enabled()){select(mark);if(moved)change()}
  else if(moved){if(original)journalPlacement(mark,original);else clearJournalPlacement(mark)}
 }
 for(const event of ['pointerup','pointercancel','lostpointercapture'])ed.addEventListener(event,finish);
 ed.addEventListener('keydown',e=>{
  const mark=e.target.closest(journalDecorSelector),delta={ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,-10],ArrowDown:[0,10]}[e.key];
  if(!mark||!delta||!enabled())return;
  e.preventDefault();
  const [x,y]=journalDecorationCenter(mark,ed);
  placeJournalDecoration(mark,ed,x+delta[0],y+delta[1],journalDecorationGeometry(mark,ed));select(mark);change();
 });
}
