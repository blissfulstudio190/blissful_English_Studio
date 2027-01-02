/* Sandboxed student preview. Data is an authorized read-only snapshot or synthetic fixture. */
(function(){
 window.studioStudentPreview=true;
 const boot=JSON.parse(document.getElementById('studioBootstrap').textContent);
 const me=boot.me,owner=me.student.id,ts=Date.now()/1000,snapshot=boot.preview;
 window.studioSelectedStudentPreview=!!snapshot;
 window.studioVisitorSample=boot.visitor===true;
 const copy=x=>JSON.parse(JSON.stringify(x));
 const unavailable=()=>{throw Error('미리보기에서 지원하지 않는 동작이에요. 실제 요청은 전송되지 않았어요.')};
 // Opaque sandbox documents cannot update production history or browser storage.
 try{history.pushState=()=>{};history.replaceState=()=>{}}catch{}
 document.addEventListener('click',e=>{
   const target=e.target.closest?.('#studentLogout,#teacherLogout,#installApp,a[href]');
   if(!target||target.matches('[data-leave-sample]'))return;
   if(target.matches('a[href]')&&(target.getAttribute('href')||'').startsWith('#'))return;
   e.preventDefault();e.stopImmediatePropagation();
   if(!snapshot&&target.id==='studentLogout')studioSampleSignOut();
   if(!snapshot&&target.id==='installApp')studioToast('앱 설치는 실제 사이트에서만 가능해요.');
 },true);
 document.addEventListener('DOMContentLoaded',()=>{
   if(!snapshot)return;
   const bar=document.createElement('div');bar.className='student-preview-banner';
   bar.textContent='학생 화면 · '+me.student.name+' · 읽기 전용 (개인 기록 및 첨부 파일 제외)';
   document.body.prepend(bar);
 },{once:true});

 // A snapshot can only read its authorized, pre-filtered data. It never loads sample services.
 function readSnapshot(key,q){
   switch(key){
    case 'student/passes':return {orders:snapshot.orders,manual_receipts:[],bank_test_allowed:false};
    case 'student/history':return {records:snapshot.records,events:[]};
    case 'slots':return {date:q.get('date'),slots:[]};
    case 'studio/workspace':return {items:snapshot.notes,students:[],adjustments:[],code:''};
    case 'studio/garden':return snapshot.garden;
    case 'studio/materials':{
      const rows=snapshot.materials||[],id=q.get('id');
      if(id){const item=rows.find(r=>r.id===id);if(!item)return unavailable();return copy({item,annotations:[],student_notes:[]})}
      const query=(q.get('q')||'').toLowerCase().trim(),lesson=q.get('lesson'),filtered=rows.filter(r=>(!lesson||r.lesson_id===lesson)&&[r.title,r.text,r.lesson_date].join(' ').toLowerCase().includes(query));
      const target=filtered.findIndex(r=>r.id===q.get('target'));
      const {items,page,total:pages}=studioListPage(filtered,target>=0?Math.floor(target/10)+1:q.get('page'),10);
      return copy({items,page,pages,total:filtered.length});
    }
    case 'learning/overview':return snapshot.overview;
    case 'student/diary':return {items:[],today:'',ai_enabled:false};
    case 'student/diary/topic':return {topic:null};
    case 'diary/community':return {items:[],topic:null,page:1,pages:1,total:0,has_more:false};
    case 'diary/community/comments':return {items:[],comments:[]};
    case 'board':case 'daily-beatitudes':return {posts:[]};
    case 'studio/notification-center':return {items:[],unread:0};
    case 'student/speech-voice':return {voice:me.student.speech_voice||''};
    case 'student/reader/usage':return {voice_enabled:false,document_enabled:false,voice_limit:0,document_limit:0};
    case 'studio/pronunciation':return {enabled:false};
    case 'student/certificates':return {orders:[]};
    case 'studio/lesson-reviews':return {items:[],options:[],reviews:[]};
    case 'studio/reviews':case 'student/diary/recordings':return {items:[]};
    case 'studio/direct-messages':case 'studio/direct-message':case 'studio/contact':
      return {items:[],messages:[],unread:0,threads:[]};
    default:return unavailable();
   }
 }
 function sampleSession(){
  window.studioSampleSession=true;
  studioSampleShell();
  const dateAt=offset=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date(Date.now()+offset*86400000));
  const today=dateAt(0),order={id:'sample-order',display_number:'SAMPLE-001',student_id:owner,duration:50,quantity:4,remaining:2,amount:190000,status:'paid',created:ts-604800,paid_at:ts-604800,expires_at:ts+3024000,payment_method:'bank',payment_detail:'Bank transfer',payment_live:1};
  const completed={id:'sample-lesson-1',student_id:owner,date:dateAt(-3),start:'14:00',end:'14:50',duration:50,amount:47500,focus:'Daily conversation',status:'paid',pass_order:order.id,lesson_mode:'in_person',lesson_location:'샘플 수업 장소',meeting_url:''};
  const upcoming={...completed,id:'sample-lesson-2',date:dateAt(3),start:'15:00',end:'15:50'};
  const notes=[{id:'sample-note',owner,kind:'note',booking:completed.id,title:'Sample lesson notes',text:'Today we practiced talking about our daily routines.',hw_previous:'Read the passage aloud.',hw_today:'Write about your day.',created:ts-259200},
  {id:'sample-vocab',owner,kind:'vocab',expression:'look forward to',meaning:'기대하다',created:ts-259200}];
  const prior=dateAt(-1),entries=[{day:prior,entry_id:prior+'~sample',free_topic:true,completed:false,
   visibility:'private',custom_title:'On the way home',topic_title:'On the way home',updated:new Date((ts-86400)*1000).toISOString(),
   original:'On my way home, I heard a familiar song.',recording_count:0,corrected:'',feedback:''}];
  // The preview runtime loads before the shared topic factory. Resolve it only on demand.
  const topic=()=>({...studioJoyTopic(),day:today,source:'teacher'});
  const [note,vocab]=notes;
  const review={id:vocab.id,expression:vocab.expression,meaning:vocab.meaning,stage:0,review_stage:0,next_review:today,due:true};
  const homework={text:'',submitted_text:'',completed:false,accepted:false,updated:null};
  const state={encouragements:boot.encouragements,me,owner,today,dateAt,ts,order,completed,upcoming,notes,entries,topic,homework,review,unavailable,
   board:[],daily:[{id:'sample-expression',source:'직접 작성',category:'Daily English',
    title:vocab.meaning,expression:vocab.expression,content:'I look forward to our next lesson.',created:ts,published:true,shareable:false,comments:[],url:''}]};
  const handlers=[studioSampleAccount,studioSampleBooking,studioSampleLearning,studioSampleReader,
    studioSampleSpeaking,studioSampleCommunity].map(init=>init(state));
  function overview(q){
    const recent=entries.find(e=>e.original?.trim()),journals=entries.filter(e=>e.day===today&&e.original?.trim());
    const done=journals.some(e=>e.completed),prompt=topic();
    const info={day:today,month:today.slice(0,7),insights:{},
      topic:prompt.topic,journal_prompt:prompt,journal_status:done?'completed':journals.length?'in_progress':'not_started',journal_done:done,
      continue_learning:{journal:entries.filter(e=>e.completed===false&&e.original?.trim()).sort((a,b)=>b.updated.localeCompare(a.updated))[0]?.entry_id},
      journal_draft_id:done?null:journals[0]?.entry_id||null,recent_journal:recent?{id:recent.entry_id}:null,
      homework:{text:note.hw_today,note_id:note.id,booking:completed.id,date:completed.date,accepted:homework.accepted,
        completed:homework.completed,status:homework.completed?'completed':homework.text.trim()?'in_progress':'not_started'},
      recent_note:{booking:completed.id,date:completed.date,title:note.title}};
    state.overview(info,q);state.readerOverview(info);
    return info;
  }
  return (key,q,data,write)=>{
   if(!write&&key==='learning/overview')return overview(q);
   for(const handle of handlers){
    const response=handle(key,q,data,write);
    if(response!==undefined)return response;
   }
   return unavailable();
  };
 }
 const handle=snapshot?readSnapshot:sampleSession();
 window.studioPreviewRequest=async(path,data,method)=>{
   const [key,query='']=String(path).split('?'),q=new URLSearchParams(query);
   const write=(method||(data?'POST':'GET')).toUpperCase()!=='GET';
   if(write&&(snapshot||['config','student/me'].includes(key)))return unavailable();
   if(key==='config')return copy(boot.config);
   if(key==='student/me')return copy(me);
   return copy(await handle(key,q,data,write));
 };
})();
