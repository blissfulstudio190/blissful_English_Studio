// Add a passage to the practice notebook from any reading screen. Each screen hands over the
// chosen text and its source; this module owns the two choices, the request and the notice.
window.studioPractice=(()=>{
 const permitted=()=>!!qaIdentity()&&studioLearningInteractive()&&!window.studioSelectedStudentPreview&&!window.studioMockExam&&!local&&!publicPage;
 const request=(data,query='')=>learningApi('shadow-practice'+query,data);
 // Phrases and sentences only: one word belongs in the vocabulary notebook.
 const fits=text=>permitted()&&/\s/.test(String(text||'').trim())&&text.length<=6000&&documentShadowRanges(text).length>0;
 function close(host){
  host.querySelector(':scope > .practice-add-choice')?.remove();host.classList.remove('practice-choosing');
 }
 // The choices take the place of the buttons that were just used, so they cover nothing more.
 function choose(host,{text,title='',origin={}},done){
  if(!fits(text))return false;
  close(host);
  const identity=qaIdentity(),from=currentStudioView,box=make('div','practice-add-choice'),status=make('p','tiny');
  const controls=[['추가만 하기','secondary',false],['추가하고 바로 연습','primary',true]].map(([label,cls,now])=>button(label,cls,()=>save(now)));
  const current=()=>box.isConnected&&identity===qaIdentity()&&permitted();
  async function save(now){
   if(!current()||controls[0].disabled)return;
   for(const control of controls)control.disabled=true;
   status.textContent='저장 중…';
   try{
    const {id,saved}=await request({action:'add',account:identity,text,source_title:title.slice(0,255),...origin});
    if(identity!==qaIdentity())return;
    close(host);done?.();
    if(now&&currentStudioView===from)view('shadowPracticePage',false,{practiceFrom:from,practiceId:id});
    else savedNotice(saved?'이미 연습장에 있습니다':'연습장에 추가되었습니다');
   }catch(error){
    if(current()){status.textContent=error.message;for(const control of controls)control.disabled=false}
   }
  }
  box.setAttribute('role','group');box.setAttribute('aria-label','쉐도잉 연습장에 추가');status.setAttribute('role','status');
  box.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close(host);host.querySelector('[data-notebook-action=practice]')?.focus({preventScroll:true})}};
  box.append(...controls,status);host.classList.add('practice-choosing');host.append(box);
  controls[0].focus({preventScroll:true});return true;
 }
 return Object.freeze({permitted,request,fits,choose,close});
})();
