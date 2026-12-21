// Admin-only editor. A preview never sends a watering request.
function mountGardenWaterEditor(host,{preview}){
 const endpoint='admin/garden/water-messages';
 const form=make('form'),fields=make('div','water-message-fields'),actions=make('div','water-message-actions');
 const status=make('p','tiny'),list=make('section'),settings=make('div','water-message-settings');
 status.id='gardenWaterStatus';status.setAttribute('role','status');
 list.id='gardenWaterList';
 const controller=new AbortController();
 const active=()=>!controller.signal.aborted&&form.isConnected&&qaIdentity()==='teacher';
 const clean=value=>value.trim().replace(/\s+/g,' ');
 const pair=({en,ko})=>({en,ko});
 const saved={
  add:'문구를 추가했어요.',update:'문구를 수정했어요.',delete:'문구를 삭제했어요.',
  enable:'표시 여부를 저장했어요.',frequency:'표시 빈도를 저장했어요.',
  move:'문구 순서를 바꿨어요.',order:'표시 순서를 저장했어요.'
 };
 let busy=false,editing=null,draft=null,items=[],savedOrder='random';
 function field(name,title){
  const label=make('label','',title),input=make('textarea');
  input.name=name;input.lang=name;input.rows=2;input.maxLength=160;input.required=true;
  input.oninput=()=>input.setCustomValidity('');
  label.append(input);fields.append(label);
  return input;
 }
 const english=field('en','영어 문구'),korean=field('ko','한국어 번역');
 const values=()=>({en:clean(english.value),ko:clean(korean.value)});
 function valid(){
  const {en,ko}=values();
  english.setCustomValidity(/[a-z]/i.test(en)?'':'영어 문구를 입력해 주세요.');
  korean.setCustomValidity(/[가-힣]/.test(ko)?'':'한국어 번역을 입력해 주세요.');
  return form.reportValidity();
 }
 const submit=submitButton('추가');
 const cancel=button('취소','secondary',()=>{endEdit();setStudioNotice(status);english.focus()});
 const sample=button('미리보기','secondary',()=>{
  if(!active()||!valid())return;
  const {en,ko}=values();preview(en,ko);
 });
 const reload=button('목록 다시 보기','secondary',()=>request());
 cancel.hidden=reload.hidden=true;
 actions.append(cancel,sample,submit);
 form.append(fields,actions);
 form.onsubmit=event=>{
  event.preventDefault();
  if(busy||!active()||!valid())return;
  const data=editing?{action:'update',id:editing.id,previous:pair(editing)}:{action:'add'};
  request({...data,...values()});
 };
 function fill(item){
  english.value=item?.en||'';korean.value=item?.ko||'';
  for(const input of [english,korean])input.setCustomValidity('');
 }
 function edit(item){
  if(!active()||busy)return;
  if(editing){
   if(editing.id===item.id){english.focus();return}
   if((english.value!==editing.en||korean.value!==editing.ko)&&!confirm('수정 중인 내용을 버리고 다른 문구를 열까요?'))return;
  }else draft={en:english.value,ko:korean.value};
  editing=item;fill(item);cancel.hidden=false;submit.textContent='수정 저장';
  setStudioNotice(status);english.focus();
 }
 function endEdit(){
  fill(draft);editing=draft=null;cancel.hidden=true;submit.textContent='추가';
 }
 function choice(title,options,value,onchange){
  const label=make('label','water-message-choice',title),select=make('select');
  select.append(...options.map(([key,text])=>new Option(text,key)));
  select.value=value;select.onchange=()=>onchange(select.value);
  label.append(select);
  return label;
 }
 const order=choice('표시 순서',[['random','무작위'],['sequence','목록 순서대로']],'random',
  value=>request({action:'order',order:value}));
 const orderSelect=order.querySelector('select');
 // Uses the saved settings and the same rule as members, in the administrator's own turn.
 settings.append(order,button('다음 문구 미리보기','secondary',()=>request({action:'preview'})));
 // Rows are redrawn after each save. Name the controls so keyboard focus can return.
 function named(control,name){control.dataset.control=name;return control}
 function row(item,index){
  const line=make('div','water-message-row'),copy=make('div','water-message-copy');
  const options=make('div','water-message-options'),tools=make('div','water-message-actions');
  const en=make('div','',item.en),ko=make('div','',item.ko);
  line.dataset.id=item.id;line.classList.toggle('is-off',!item.enabled);
  en.lang='en';ko.lang='ko';copy.append(en,ko);
  const show=make('label','water-message-toggle'),check=named(make('input'),'enable');
  check.type='checkbox';check.checked=item.enabled;
  check.onchange=()=>request({action:'enable',id:item.id,enabled:check.checked});
  show.append(check,'표시');
  const frequency=choice('빈도',[['1','보통'],['2','자주 (2배)'],['3','아주 자주 (3배)']],String(item.frequency),
   value=>request({action:'frequency',id:item.id,frequency:Number(value)}));
  named(frequency.querySelector('select'),'frequency');
  options.append(show,frequency);
  if(savedOrder==='sequence')for(const [direction,arrow,title,edge] of [
   ['up','↑','위로 옮기기',index===0],['down','↓','아래로 옮기기',index===items.length-1]
  ]){
   const move=named(button(arrow,'secondary',()=>request({action:'move',id:item.id,direction})),direction);
   move.setAttribute('aria-label',title);move.dataset.edge=String(edge);
   options.append(move);
  }
  tools.append(
   named(button('미리보기','secondary',()=>{if(active())preview(item.en,item.ko)}),'preview'),
   named(button('수정','secondary',()=>edit(item)),'edit'),
   named(button('삭제','secondary danger',()=>{
    if(!busy&&active()&&confirm('이 문구를 삭제할까요?\n\n'+item.en+'\n'+item.ko)){
     request({action:'delete',id:item.id,previous:pair(item)});
    }
   }),'delete')
  );
  line.append(copy,options,tools);
  return line;
 }
 function render(){
  const shown=items.filter(item=>item.enabled).length;
  list.replaceChildren(make('h4','','문구 '+items.length+'개 · 표시 '+shown+'개'),...items.map(row));
 }
 function lock(locked){
  busy=locked;
  host.setAttribute('aria-busy',String(locked));
  for(const control of host.querySelectorAll('textarea,button,input,select')){
   control.disabled=locked||control.dataset.edge==='true';
  }
 }
 function focused(){
  const control=document.activeElement,line=control?.closest?.('.water-message-row');
  if(!host.contains(control))return ()=>{};
  if(!line)return ()=>{if(control.isConnected)control.focus({preventScroll:true})};
  const id=line.dataset.id,name=control.dataset.control;
  return ()=>{
   if(!items.some(item=>item.id===id))return orderSelect.focus({preventScroll:true});
   const next=list.querySelector('[data-id="'+id+'"]');
   const same=next?.querySelector('[data-control="'+name+'"]');
   // The first and last rows have one inactive arrow.
   (same?.disabled?next.querySelector('[data-control=up]:enabled,[data-control=down]:enabled'):same)?.focus({preventScroll:true});
  };
 }
 async function request(data){
  if(!active()||busy)return;
  const restore=focused(),action=data?.action,known=new Set(items.map(item=>item.id));
  let message;
  lock(true);reload.hidden=true;
  setStudioNotice(status,action==='preview'?'':data?'저장 중…':'문구를 불러오는 중…');
  try{
   const result=await studioJsonRequest(endpoint,data,undefined,{noStore:true,signal:controller.signal});
   if(!active())return;
   if(!Array.isArray(result.items)||(data&&result.ok!==true))throw Error('저장된 문구 목록을 확인하지 못했어요.');
   items=result.items;savedOrder=result.order;message=result.message;
   if(['add','update'].includes(action)||(action==='delete'&&editing?.id===data.id))endEdit();
   if(editing&&!items.some(item=>item.id===editing.id&&item.en===editing.en&&item.ko===editing.ko)){
    setStudioNotice(status,'다른 창에서 문구가 변경됐어요. 작성한 내용을 복사한 후 취소를 누르고 최신 문구를 열어 주세요.','error');
   }else setStudioNotice(status,saved[action]||'',saved[action]?'success':'info');
  }catch(error){
   if(!active())return;
   setStudioNotice(status,error.message,'error');
   reload.hidden=!!data&&error.httpStatus===400;
  }finally{
   if(active()){
    // After a failure this also returns a changed switch or menu to its saved value.
    orderSelect.value=savedOrder;render();lock(false);restore();
    if(action==='add'&&known.size){
     const added=items.find(item=>!known.has(item.id));
     if(added)list.querySelector('[data-id="'+added.id+'"]').scrollIntoView({block:'center'});
    }
   }
  }
  if(message&&active())preview(...message);
 }
 host.replaceChildren(
  make('p','tiny','표시로 켠 문구가 모두 한 번씩 나온 뒤에 다시 시작해요. 자주로 정한 문구는 그 뒤에 더 나와요.'),
  settings,form,status,reload,list);
 request();
 function dispose(){
  controller.abort();
  if(form.parentNode===host){host.replaceChildren();host.removeAttribute('aria-busy')}
 }
 dispose.refresh=()=>request();
 return dispose;
}
