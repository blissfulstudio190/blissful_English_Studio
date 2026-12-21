// Admin-only editor. A preview never sends a watering request.
function mountGardenWaterEditor(host,{defaults,preview}){
 const endpoint='admin/garden/water-messages';
 const form=make('form'),fields=make('div','water-message-fields'),actions=make('div','water-message-actions');
 const status=make('p','tiny'),custom=make('section'),builtIn=make('details');
 status.id='gardenWaterStatus';status.setAttribute('role','status');
 custom.id='gardenWaterCustom';builtIn.id='gardenWaterDefaults';
 const controller=new AbortController();
 const active=()=>!controller.signal.aborted&&form.isConnected&&qaIdentity()==='teacher';
 const clean=value=>value.trim().replace(/\s+/g,' ');
 const pair=({en,ko})=>({en,ko});
 let busy=false,editing=null,draft=null;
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
 function row(item){
  const line=make('div','water-message-row'),copy=make('div','water-message-copy'),tools=make('div','water-message-actions');
  const en=make('div','',item.en),ko=make('div','',item.ko);
  en.lang='en';ko.lang='ko';copy.append(en,ko);
  tools.append(button('미리보기','secondary',()=>{if(active())preview(item.en,item.ko)}));
  if(item.id){
   tools.append(button('수정','secondary',()=>edit(item)),button('삭제','secondary danger',()=>{
    if(!busy&&active()&&confirm('이 문구를 삭제할까요?\n\n'+item.en+'\n'+item.ko)){
     request({action:'delete',id:item.id,previous:pair(item)});
    }
   }));
  }
  line.append(copy,tools);
  return line;
 }
 function lock(locked){
  busy=locked;
  host.setAttribute('aria-busy',String(locked));
  for(const control of host.querySelectorAll('textarea,button'))control.disabled=locked;
 }
 async function request(data){
  if(!active()||busy)return;
  lock(true);reload.hidden=true;
  setStudioNotice(status,data?'저장 중…':'문구를 불러오는 중…');
  try{
   const result=await studioJsonRequest(endpoint,data,undefined,{noStore:true,signal:controller.signal});
   if(!active())return;
   if(!Array.isArray(result.items)||(data&&result.ok!==true))throw Error('저장된 문구 목록을 확인하지 못했어요.');
   const rows=result.items;
   custom.replaceChildren(make('h4','','추가한 문구 '+rows.length+'개'),...rows.map(row));
   if(data){
    if(data.action!=='delete'||editing?.id===data.id)endEdit();
    setStudioNotice(status,{add:'문구를 추가했어요.',update:'문구를 수정했어요.',delete:'문구를 삭제했어요.'}[data.action],'success');
   }else if(editing&&!rows.some(item=>item.id===editing.id&&item.en===editing.en&&item.ko===editing.ko)){
    setStudioNotice(status,'다른 창에서 문구가 변경됐어요. 작성한 내용을 복사한 후 취소를 누르고 최신 문구를 열어 주세요.','error');
   }else setStudioNotice(status);
  }catch(error){
   if(!active())return;
   setStudioNotice(status,error.message,'error');
   reload.hidden=!!data&&error.httpStatus===400;
  }finally{if(active())lock(false)}
 }
 builtIn.append(make('summary','','기본 문구 '+defaults.length+'개'),...defaults.map(([en,ko])=>row({en,ko})));
 host.replaceChildren(make('p','tiny','물을 주면 아래 문구 중 하나가 무작위로 나와요.'),form,status,reload,custom,builtIn);
 request();
 function dispose(){
  controller.abort();
  if(form.parentNode===host){host.replaceChildren();host.removeAttribute('aria-busy')}
 }
 dispose.refresh=()=>request();
 return dispose;
}
