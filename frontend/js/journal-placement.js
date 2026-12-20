// Journal decoration geometry. No Studio identity, booking, API or storage dependencies.
// Legacy v1 (x,y,pixels,angle) remains readable. V2 uses per-mille paper coordinates,
// long-edge per-mille width, angle, aspect ratio (width/height * 1000), layer.
const journalDecorSelector='[data-journal-photo],[data-journal-sticker]';
const journalStickerPacks={
 static:[['bear','포근한 곰'],['rabbit','토끼'],['cat','고양이'],['flower','꽃'],['tea','티타임'],['heart','하트']],
 motion:[['bounce','폴짝 토끼'],['wave','손 흔드는 곰'],['love','두근두근'],['sparkle','반짝 꽃'],['dance','춤추는 고양이'],['sleep','따뜻한 차']]
};
const journalStickerLabels=new Map(Object.values(journalStickerPacks).flat());
const journalStickerMin=44,journalStickerMax=120;
function journalSticker(id,placement,size){
 if(!journalStickerLabels.has(id))return null;
 const mark=document.createElement('span');
 mark.dataset.journalSticker=id;
 mark.contentEditable='false';
 mark.setAttribute('role','img');
 mark.setAttribute('aria-label',journalStickerLabels.get(id));
 if(!journalPlacement(mark,placement)&&/^\d{2,3}$/.test(size)&&+size>=journalStickerMin&&+size<=journalStickerMax){
  setInlineStickerSize(mark,+size);
 }
 return mark;
}
function setInlineStickerSize(mark,pixels){
 mark.dataset.journalSize=String(pixels);
 mark.style.width=mark.style.height=pixels+'px';
}
// cqw is relative to the paper's content box, excluding the editor padding.
function journalPaperWidth(ed){
 const css=getComputedStyle(ed);
 return Math.max(1,ed.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight));
}
function journalRelativeSize(pixels,ed){
 return Math.max(50,Math.min(900,Math.round(1000*pixels/journalPaperWidth(ed))));
}
// Inline stickers stay in the text flow. Floating ones keep their center, angle and layer.
function resizeJournalSticker(mark,ed,pixels){
 const size=Math.max(journalStickerMin,Math.min(journalStickerMax,Math.round(pixels)));
 const g=journalGeometry(mark.dataset.journalPlacement);
 if(!g){setInlineStickerSize(mark,size);return}
 journalPlacement(mark,[g.x,g.y,journalRelativeSize(size,ed),g.angle,1000,g.layer].join(','));
}
// Prefer the bottom right. A sticker against the paper edge needs an inward corner.
function positionStickerHandle(mark,ed,handle){
 const [cx,cy]=journalDecorationCenter(mark,ed);
 const placement=journalGeometry(mark.dataset.journalPlacement);
 const angle=placement?.angle||0;
 const radius=mark.offsetWidth/Math.SQRT2;
 const clearance=placement?22:12;
 let best=-Infinity;
 for(const turn of [0,90,270,180]){
  const rad=(angle+45+turn)*Math.PI/180;
  const x=cx+radius*Math.cos(rad),y=cy+radius*Math.sin(rad);
  const space=Math.min(x,y,ed.clientWidth-x,ed.clientHeight-y);
  if(space<=best)continue;
  best=space;
  handle.style.left=turn===0||turn===270?'100%':'0';
  handle.style.top=turn===0||turn===90?'100%':'0';
  handle.style.transform='translate(-50%, -50%) rotate('+turn+'deg)';
  handle.dataset.turn=String(turn);
  if(space>=clearance-.5)break;
 }
}
function journalGeometry(value){
 if(!/^\d{1,4},\d{1,4},\d{1,4},\d{1,3}(?:,\d{1,5},\d{1,2})?$/.test(value||''))return null;
 const [x,y,size,angle,ratio,layer]=value.split(',').map(Number);
 if(x>1000||y>1000||angle>=360)return null;
 if(ratio===undefined)return size>=journalStickerMin&&size<=journalStickerMax?{x,y,size,angle,ratio:1000,layer:1,legacy:true}:null;
 if(size<50||size>900||ratio<200||ratio>5000||layer<1||layer>33)return null;
 return {x,y,size,angle,ratio,layer,legacy:false};
}
function journalPlacement(el,value){
 const g=journalGeometry(value);if(!g||(el.hasAttribute('data-journal-photo')?g.legacy:g.ratio!==1000))return false;
 delete el.dataset.journalSize;
 el.dataset.journalPlacement=value;
 const aspect=g.ratio/1000,w=Math.min(1,aspect),h=Math.min(1,1/aspect);
 const rad=g.angle*Math.PI/180,c=Math.abs(Math.cos(rad)),s=Math.abs(Math.sin(rad));
 const limit=el.hasAttribute('data-journal-photo')?220:journalStickerMax;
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
 const size=photo?400:journalRelativeSize(mark.offsetWidth,ed);
 return {size,angle:existing?.angle||0,ratio:Math.max(200,Math.min(5000,ratio)),layer:existing?.layer||1};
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
   dy:rect.top+rect.height/2-e.clientY,original:mark.dataset.journalPlacement,g:journalDecorationGeometry(mark,ed),
   size:mark.dataset.journalSize,startWidth:mark.offsetWidth,corner:e.target.closest('.journal-sticker-resize')?.dataset.turn};
  mark.setPointerCapture(e.pointerId);
 });
 ed.addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId||!enabled())return;
  if(!drag.moved&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return;
  drag.moved=true;
  if(drag.corner!==undefined){
   // Project movement onto the selected corner, including after rotation.
   const rad=(drag.g.angle+Number(drag.corner))*Math.PI/180,dx=e.clientX-drag.x,dy=e.clientY-drag.y;
   const delta=(dx+dy)*Math.cos(rad)+(dy-dx)*Math.sin(rad);
   resizeJournalSticker(drag.mark,ed,drag.startWidth+delta*(drag.original?1:.5));
   return;
  }
  const area=ed.getBoundingClientRect();
  placeJournalDecoration(drag.mark,ed,e.clientX+drag.dx-area.left-ed.clientLeft,
   e.clientY+drag.dy-area.top-ed.clientTop,drag.g);
 });
 function finish(e){
  if(drag?.id!==e.pointerId)return;
  const {mark,moved,original,size}=drag;drag=null;
  if(e.type==='pointerup'&&enabled()){
   select(mark);
   if(moved&&(mark.dataset.journalPlacement!==original||mark.dataset.journalSize!==size))change();
  }else if(moved){
   if(original)journalPlacement(mark,original);
   else{
    clearJournalPlacement(mark);
    delete mark.dataset.journalSize;
    if(size)setInlineStickerSize(mark,+size);
   }
  }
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
