'use strict';
(()=>{
 const by=id=>document.getElementById(id),manage=by('manage'),login=by('login');
 const node=(tag,text='')=>{const el=document.createElement(tag);el.textContent=text;return el;};
 const say=(message,error=false)=>{by('status').textContent=message;by('status').dataset.error=String(error);};
 const api=async(path,data)=>{
  const response=await fetch('/api/'+path,{method:data?'POST':'GET',credentials:'same-origin',cache:'no-store',
   headers:{'X-Booking-Request':'1','Content-Type':'application/json'},body:data?JSON.stringify(data):undefined});
  const value=await response.json();
  if(!response.ok){
   if(response.status===401&&login)reset();
   throw Error(value.error||'권한을 확인해 주세요.');
  }
  return value;
 };
 const error=e=>say(e.message||'요청을 완료하지 못했습니다.',true);
 const fields=form=>Object.fromEntries(new FormData(form));
 let epoch=0;
 function reset(){
  ++epoch;by('classroom').hidden=true;by('work').replaceChildren();by('students').replaceChildren();
  by('logout').hidden=true;login.hidden=false;login.reset();
 }
 function paint(directory,selected=''){
  const picker=by('account');
  picker.replaceChildren(new Option('새 계정',''));
  for(const a of directory.accounts)picker.add(new Option(a.login+(a.enabled?'':' · 중지됨'),a.login));
  picker.value=selected;
  picker.onchange=()=>{
   const account=directory.accounts.find(a=>a.login===picker.value);
   by('lead').checked=!!account&&directory.lead===account.login;
   by('lead').defaultChecked=by('lead').checked;
   by('newName').hidden=!!account;manage.elements.login.disabled=!!account;
   manage.elements.password.value='';
   for(const b of manage.querySelectorAll('button'))b.hidden=account?b.value==='create'||(!account.enabled&&b.value==='disable'):b.value!=='create';
   const chosen=new Set(account?.owners);
   by('people').replaceChildren();
   for(const s of directory.students){
    const label=node('label'),input=node('input');
    input.type='checkbox';input.name='owners';input.value=s.id;input.checked=chosen.has(s.id);
    label.append(input,document.createTextNode(s.name+' · '+String(s.id).slice(-5)));by('people').append(label);
   }
  };
  picker.onchange();
 }
 async function change(e){
  e.preventDefault();
  const action=e.submitter?.value;
  if(!action)return;
  const data={action,login:by('account').value||manage.elements.login.value.trim()};
  if(['create','reset'].includes(action))data.password=manage.elements.password.value;
  if(['create','assign'].includes(action)){
   data.owners=new FormData(manage).getAll('owners');
   if(by('lead').checked!==by('lead').defaultChecked){
    data.lead=by('lead').checked;
    if(data.lead&&!confirm(data.login+' 계정에 담당 학생의 모의고사 원본 접근 권한을 부여할까요?'))return;
   }
  }
  if(['disable','reset'].includes(action)&&!confirm('현재 수업용 로그인이 종료됩니다. 계속할까요?'))return;
  e.submitter.disabled=true;
  try{
   const directory=await api('admin/instructors',data);
   manage.reset();paint(directory,data.login.toLowerCase());say('저장했습니다.');
  }catch(e){error(e);}finally{e.submitter.disabled=false;}
 }
 function group(title,open=false){
  const d=node('details');d.open=open;d.append(node('summary',title));by('work').append(d);return d;
 }
 function lessonForm(meetings,owner,seq){
  if(!meetings.length)return;
  const box=group('새 수업 일지'),form=node('form'),picker=node('select');
  picker.name='booking';picker.required=true;picker.add(new Option('수업을 선택하세요',''));
  picker.setAttribute('aria-label','수업 날짜');
  for(const b of meetings)picker.add(new Option(b.date+' · '+b.start,b.id));
  form.append(picker);
  for(const [name,title,max] of [['title','제목',160],['hw_previous','지난 과제',4000],['text','수업 내용',8000],['hw_today','오늘 과제',4000]]){
   const label=node('label',title),field=node(name==='title'?'input':'textarea');
   field.name=name;field.maxLength=max;field.required=name==='text';field.rows=name==='text'?8:2;
   label.append(field);form.append(label);
  }
  const save=node('button','학생에게 일지 저장'),status=node('p');status.setAttribute('role','status');
  form.append(save,status);box.append(form);
  form.oninput=()=>{form.dataset.dirty='1';};
  form.onsubmit=async e=>{
   e.preventDefault();if(seq!==epoch||save.disabled)return;
   const data={...fields(form),owner,action:'note'};
   save.disabled=true;by('students').disabled=true;
   try{
    const detail=await api('instructor/classroom',data);
    if(seq===epoch){render(detail,owner,seq);say('일지를 저장했습니다.');}
   }catch(e){status.textContent=e.message;}finally{save.disabled=false;by('students').disabled=false;}
  };
 }
 function render(detail,owner,seq){
  by('work').replaceChildren();
  const taken=new Set(detail.items.filter(i=>i.kind==='note').map(i=>i.booking));
  const {goal,level,balances}=detail.profile;
  const profile=group('학습 현황',true);
  profile.append(node('p','레벨 · '+(level&&level!=='unassessed'?level:'미평가')),
   node('p','학습 목표 · '+(goal||'미등록')),
   node('p','남은 수강권 · '+(balances.map(b=>b.minutes+'분 '+b.remaining+'회').join(' / ')||'없음')));
  const schedule=group('수업 일정 및 출석 · '+detail.meetings.length);
  for(const m of detail.meetings)schedule.append(node('p',m.date+' · '+m.start+' · '+m.minutes+'분 · '+m.state));
  lessonForm(detail.meetings.filter(m=>m.writable&&!taken.has(m.id)),owner,seq);
  for(const [kind,label] of [['note','수업 일지'],['lesson_material','수업 자료']]){
   const rows=detail.items.filter(i=>i.kind===kind),box=group(label+' · '+rows.length,kind==='note');
   for(const r of rows){
    const item=node('article');item.append(node('h2',[r.lesson_date,r.title].filter(Boolean).join(' · ')));
    if(r.hw_previous)item.append(node('p','지난 과제 · '+r.hw_previous));
    if(r.text)item.append(node('p',r.text));
    if(r.hw_today)item.append(node('p','오늘 과제 · '+r.hw_today));
    if(r.attached){
     const files=[{id:''},...(r.more||[])];
     for(const [index,file] of files.entries()){
      const link=node('a','첨부 파일 받기'+(files.length>1?' '+(index+1):''));
      link.href='/api/instructor/attachment?'+new URLSearchParams({owner,id:r.id,...(file.id?{file:file.id}:{})});
      link.download='';if(index)item.append(' · ');item.append(link);
     }
    }
    box.append(item);
   }
  }
  const box=group('모의고사 결과 · '+detail.rows.length);
  const valid=()=>seq===epoch&&box.isConnected;
  const review=import('/static/speaking-review.js').then(view=>({
   view,ports:view.bridge(owner,valid,{teacher:true})
  })).catch(()=>null);
  for(const exam of ['opic','toss']){
   const history=detail.rows.filter(r=>r.exam===exam);
   if(!history.length)continue;
   const compare=node('div');compare.append(node('h2',exam==='opic'?'OPIc':'TOEIC Speaking'));box.append(compare);
   review.then(kit=>{
    if(!valid()||!kit)return;
    const {view,ports}=kit;
    void view.overview(compare,exam,history,ports);
    view.compare(compare,history,detail.reviewAnswers?ports:null);
   });
  }
  for(const r of detail.rows){
   const item=node('article');
   item.append(node('h2',new Date(r.created*1000).toLocaleDateString('ko-KR')+' · '+(r.exam==='opic'?'OPIc':'TOEIC Speaking')+' · 목표 '+(r.goal||'미정')));
   if(r.band)item.append(node('p','텍스트 기준 예상 범위 · '+r.band+' (비공식)'));
   item.append(node('p','녹음 '+r.tasks.filter(t=>t.recorded).length+'/'+r.tasks.length+'문항'));
   if(detail.reviewAnswers&&r.archived)review.then(kit=>{
    if(seq===epoch&&item.isConnected){
     if(kit)kit.view.answerView(item,owner,r,valid,kit.ports,detail.rows);
     else item.append(node('p','답변을 불러올 수 없습니다.'));
    }
   });
   for(const t of r.tasks)if(t.issues.length)item.append(node('p',t.task+' · '+t.issues.join(', ')));
   box.append(item);
  }
 }
 async function classroom(){
  const data=await api('instructor/classroom');
  say(data.login+' · 수업용 계정');login.hidden=true;login.reset();by('logout').hidden=false;by('classroom').hidden=false;
  const select=by('students');select.replaceChildren(new Option(data.students.length?'학생 선택':'담당 학생이 없습니다.',''));
  for(const s of data.students)select.add(new Option(s.name+' · '+String(s.id).slice(-5),s.id));
  let previous='';
  select.onchange=async()=>{
   if(document.querySelector('[data-dirty]')&&!confirm('작성 중인 내용을 닫을까요?')){select.value=previous;return;}
   previous=select.value;const owner=select.value,seq=++epoch;
   by('work').replaceChildren();say('');
   if(!owner)return;
   try{
    const result=await api('instructor/classroom?owner='+encodeURIComponent(owner));
    if(seq===epoch)render(result,owner,seq);
   }catch(e){if(seq===epoch)error(e);}
  };
 }
 window.addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
 window.addEventListener('beforeunload',e=>{if(document.querySelector('[data-dirty]')){e.preventDefault();e.returnValue=true;}});
 if(manage){
  manage.onsubmit=change;api('admin/instructors').then(data=>paint(data)).catch(error);
 }else{
  login.onsubmit=async e=>{
   e.preventDefault();try{await api('instructor/login',fields(login));await classroom();}catch(e){error(e);}
  };
  by('logout').onclick=async()=>{
   if(document.querySelector('[data-dirty]')&&!confirm('작성 중인 내용을 닫고 로그아웃할까요?'))return;
   try{await api('instructor/classroom',{action:'logout'});reset();say('로그아웃했습니다.');}catch(e){error(e);}
  };
  classroom().catch(e=>{if(login.hidden){reset();error(e);}});
 }
})();
