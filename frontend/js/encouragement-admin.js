// My Progress encouragement. The owner writes every line; there is no built-in text.
window.studioEncouragementAdmin=(()=>{
 const panel=document.getElementById('encouragementAdmin');
 if(!panel)return;
 const form=panel.querySelector('form'),status=panel.querySelector('[role=status]'),endpoint='admin/learning/encouragements';
 const periods={today:'Today',this_week:'This Week',month:'This Month'};
 const states={recorded:'학습 기록이 있을 때',empty:'학습 기록이 없을 때'};
 const slots=[],save=submitButton('저장'),actions=make('div','encouragement-actions');
 let saved=null,busy=false;
 const allowed=()=>admin&&!student&&!config.review&&!local&&!window.studioStudentPreview;
 const active=()=>allowed()&&panel.open;
 for(const [period,title] of Object.entries(periods)){
  const group=make('fieldset');group.append(make('legend','',title));
  for(const [state,label] of Object.entries(states)){
   const slot=make('div','encouragement-slot'),preview=make('div','progress-encouragement'),inputs={};
   slot.append(make('strong','',label));
   for(const [lang,language] of [['en','English'],['ko','한국어']]){
    const input=inputs[lang]=make('textarea');
    input.rows=2;input.maxLength=160;input.lang=lang;input.placeholder=language;
    input.setAttribute('aria-label',title+' · '+label+' · '+language);
    input.oninput=()=>show();slot.append(input);
   }
   const show=()=>{
    const lines=encouragementLines({en:inputs.en.value.trim(),ko:inputs.ko.value.trim()});
    preview.replaceChildren(...(lines.length?lines:[make('p','tiny','표시 안 함')]));
   };
   slot.append(preview);group.append(slot);slots.push({period,state,inputs,show});
  }
  form.append(group);
 }
 actions.append(save);form.append(actions);
 const values=()=>{
  const items={};
  for(const {period,state,inputs} of slots)(items[period]??={})[state]={en:inputs.en.value,ko:inputs.ko.value};
  return items;
 };
 function fill(items){
  saved=items;
  for(const {period,state,inputs,show} of slots){
   for(const lang of ['en','ko'])inputs[lang].value=items[period]?.[state]?.[lang]||'';
   show();
  }
 }
 async function request(data){
  if(busy||!active())return;
  busy=true;save.disabled=true;setStudioNotice(status,data?'저장 중…':'불러오는 중…');
  try{
   const {items}=await studioJsonRequest(endpoint,data,undefined,{noStore:true});
   if(!allowed())return;
   fill(items);setStudioNotice(status,data?'격려 문구를 저장했어요.':'',data?'success':'info');
  }catch(error){if(allowed())setStudioNotice(status,error.message,'error')}
  finally{busy=false;save.disabled=!saved}
 }
 form.onsubmit=event=>{event.preventDefault();if(saved)void request({items:values(),previous:saved})};
 // Reopening the card keeps unsaved writing.
 panel.addEventListener('toggle',()=>{if(!saved)void request()});
 function sync(){
  panel.hidden=!allowed();
  if(panel.hidden){panel.open=false;fill({});saved=null;setStudioNotice(status)}
 }
 return {sync};
})();
