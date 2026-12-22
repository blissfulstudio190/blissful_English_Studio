/* Sandboxed student preview. Data is an authorized read-only snapshot or synthetic fixture. */
(function(){
 window.studioStudentPreview=true;
 const boot=JSON.parse(document.getElementById('studioBootstrap').textContent);
 const me=boot.me,owner=me.student.id,ts=Date.now()/1000,snapshot=boot.preview;
 window.studioSelectedStudentPreview=!!snapshot;
 const dateAt=offset=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date(Date.now()+offset*86400000));
 const today=dateAt(0),order={id:'sample-order',display_number:'SAMPLE-001',student_id:owner,duration:50,quantity:4,remaining:3,amount:190000,status:'paid',created:ts-604800,paid_at:ts-604800,expires_at:ts+3024000,payment_method:'bank',payment_detail:'Bank transfer',payment_live:1};
 const completed={id:'sample-lesson-1',student_id:owner,date:dateAt(-3),start:'14:00',end:'14:50',duration:50,amount:47500,focus:'Daily conversation',status:'paid',pass_order:order.id,lesson_mode:'in_person',lesson_location:'샘플 수업 장소',meeting_url:''};
 const upcoming={...completed,id:'sample-lesson-2',date:dateAt(3),start:'15:00',end:'15:50'};
 const notes=[{id:'sample-note',owner,kind:'note',booking:completed.id,title:'Sample lesson notes',text:'Today we practiced talking about our daily routines.',hw_previous:'Read the passage aloud.',hw_today:'Write three sentences about your day.',created:ts-259200},
 {id:'sample-vocab',owner,kind:'vocab',expression:'look forward to',meaning:'기대하다',created:ts-259200}];
 let entries=[];
 const copy=x=>JSON.parse(JSON.stringify(x));
 const topic={day:today,topic:'A little thing I am grateful for',hint:'Write about a small moment that made you happy.',example:'Today I was grateful for a quiet moment.'};
 const unavailable=()=>{throw Error('미리보기에서는 실제 저장·예약·결제·외부 서비스 요청을 하지 않습니다.')};
 // Opaque sandbox documents cannot update production history or browser storage.
 try{history.pushState=()=>{};history.replaceState=()=>{}}catch{}
 document.addEventListener('click',e=>{
   const target=e.target.closest?.('#studentLogout,#teacherLogout,#installApp,a[href]');
   if(!target)return;
   if(target.matches('a[href]')&&(target.getAttribute('href')||'').startsWith('#'))return;
   e.preventDefault();e.stopImmediatePropagation();
 },true);
 document.addEventListener('DOMContentLoaded',()=>{
   if(!snapshot)return;
   const bar=document.createElement('div');bar.className='student-preview-banner';
   bar.textContent='학생 화면 · '+me.student.name+' · 읽기 전용 (개인 기록 및 첨부 파일 제외)';
   document.body.prepend(bar);
 },{once:true});
 window.studioPreviewRequest=async(path,data,method)=>{
   const [key,query='']=String(path).split('?'),q=new URLSearchParams(query),write=(method||(data?'POST':'GET')).toUpperCase()!=='GET';
   if(snapshot&&write)return unavailable();
   if(key==='student/diary'&&write){
     const day=data.day||today,entry_id=data.entry_id||day;let item=entries.find(x=>x.entry_id===entry_id);
     if(data.action==='save'){item={day,entry_id,original:data.original,corrected:'',feedback:'',updated:new Date().toISOString(),visibility:'private',custom_title:data.title||'',topic_title:data.title||topic.topic,rich:data.rich||null,recording_count:0};entries=[item,...entries.filter(x=>x.entry_id!==entry_id)];return copy({ok:true,item})}
     if(data.action==='publish'&&item){item.visibility='private';return {ok:true,visibility:'private'}}
     if(data.action==='delete'){entries=entries.filter(x=>x.entry_id!==entry_id);return {ok:true}}
     return unavailable();
   }
   if(key==='studio/notification-center')return {items:[],unread:0};
   if(write)return unavailable();
   switch(key){
    case 'config':return copy(boot.config);
    case 'student/me':return copy(me);
    case 'student/passes':return copy({orders:snapshot?snapshot.orders:[order],manual_receipts:[],bank_test_allowed:false});
    case 'student/history':return copy({records:snapshot?snapshot.records:[upcoming,completed],events:[]});
    case 'slots':{const day=q.get('date')||today;return {date:day,slots:snapshot?[]:['12:00','14:00','15:00','17:00','19:00']}}
    case 'studio/workspace':return copy({items:snapshot?snapshot.notes:notes,students:[],adjustments:[],code:snapshot?'':'SAMPLE'});
    case 'studio/garden':if(snapshot)return copy(snapshot.garden);return {points:24,growth_points:24,level:'unassessed',master_count:0,today:2,limit:10,counts:{read:1,listen:1,shadow:0}};
    case 'studio/materials':{
      const rows=snapshot?.materials||[],id=q.get('id');
      if(id){const item=rows.find(r=>r.id===id);if(!item)return unavailable();return copy({item,annotations:[],student_notes:[]})}
      const query=(q.get('q')||'').toLowerCase().trim(),lesson=q.get('lesson'),filtered=rows.filter(r=>(!lesson||r.lesson_id===lesson)&&[r.title,r.text,r.lesson_date].join(' ').toLowerCase().includes(query));
      const target=filtered.findIndex(r=>r.id===q.get('target'));
      const {items,page,total:pages}=studioListPage(filtered,target>=0?Math.floor(target/10)+1:q.get('page'),10);
      return copy({items,page,pages,total:filtered.length});
    }
    case 'learning/overview':{
      if(snapshot)return copy(snapshot.overview);
      const journal=entries.find(e=>e.day===today&&e.original?.trim());
      const metrics={lessons:1,minutes:50,journals:journal?1:0,days:2,read:1,listen:1,shadow:0};
      return {day:today,month:today.slice(0,7),tasks:[],insights:{vocab_due:0},
        topic:topic.topic,journal_status:journal?'in_progress':'not_started',journal_done:false,
        journal_draft_id:journal?.entry_id||null,homework:null,recent_note:null,recent_material:null,
        vocabulary:1,mistakes_due:0,mistake_progress:{due:0,waiting:0,completed:0,stages:[0,0,0,0,0]},
        progress:metrics,progress_periods:{week:metrics,month:metrics}};
    }
    case 'studio/opic-survey':return {account:String(owner),version:1,revision:0,answers:null};
    case 'learning/homework':if(snapshot)return unavailable();return {accepted:false,text:'',submitted_text:'',completed:false,status:'not_started',updated:null};
    case 'learning/mistakes':return {today,items:[],months:[],progress:{due:0,waiting:0,completed:0,stages:[0,0,0,0,0]}};
    case 'student/diary':return copy({items:entries,today,ai_enabled:false});
    case 'student/diary/topic':return copy({topic:{...topic,day:q.get('day')||today}});
    case 'student/diary/recordings':return {items:[]};
    case 'diary/community':return copy({items:[],posts:[],topic,page:1,pages:1,total:0,has_more:false});
    case 'diary/community/comments':return {comments:[],items:[]};
    case 'board':case 'daily-beatitudes':return {posts:[]};
    case 'studio/reviews':return {items:[]};
    case 'studio/lesson-reviews':return {items:[],options:[],reviews:[]};
    case 'student/certificates':return {today,orders:snapshot?[]:[{id:order.id,start:dateAt(-7),end:dateAt(35),duration:50,quantity:4}]};
    case 'student/reader/usage':return {voice_enabled:false,document_enabled:false,introductory_unlimited:false,voice_limit:0,voice_remaining:0,document_limit:0,document_remaining:0};
    case 'studio/pronunciation':return {enabled:false};
    case 'student/speech-voice':return {voice:snapshot?me.student.speech_voice||'':''};
    case 'studio/direct-messages':case 'studio/direct-message':case 'studio/contact':return {items:[],messages:[],unread:0,threads:[]};
    default:return unavailable();
   }
 };
})();
