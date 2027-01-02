// Active study time for the signed-in member. Only the screen's area and seconds are sent.
window.StudioStudyTime=(function(){
 const TICK=2000,REPORT=60,IDLE=120000;
 const pages={dailyBeatitudes:'community',sevenBeatitudes:'community',studentJournalPage:'journal',
  teacherReaderPage:'reader',shadowPracticePage:'notebook',studentMaterialsPage:'materials',studentNotePage:'notes',studentHomeworkPage:'notes'};
 let owner='',area='',seconds=0,sampled=0,touched=0,timer=null,sending=Promise.resolve();
 const member=()=>{
  const identity=String(qaIdentity()||'');
  return identity.startsWith('student:')&&!admin&&!student?.guest_trial&&!local&&!config.review&&!publicPage&&!window.studioStudentPreview&&!window.studioMockExam?identity:'';
 };
 function currentArea(){
  if(learningDialog.open){
   if(['practice','readaloud','scrap-practice'].includes(learningMode))return pages[currentStudioView]||'notebook';
   return '';
  }
  if(currentStudioView!=='myLessons')return pages[currentStudioView]||'';
  if(!$('#speakingSimulationPanel').classList.contains('hidden'))return 'speaking';
  return $('#notesPanel').classList.contains('hidden')?'':'notebook';
 }
 // Listening, recording and a running mock exam need no taps, so they never count as idle.
 const busy=()=>!!document.querySelector('[data-playback-state=playing]')||!!window.speechSynthesis?.speaking||
  (area==='speaking'&&!$('#speakingQuestion').hidden);
 function sample(){
  const now=Date.now();
  if(sampled&&area&&owner&&owner===member()){
   if(busy())touched=now;
   // A sleeping device resumes with a long gap. Count one tick at most twice over.
   seconds+=Math.max(0,Math.min(now,touched+IDLE,sampled+2*TICK)-sampled)/1000;
  }
  sampled=now;
 }
 function send(){
  const whole=Math.floor(seconds),from=area,identity=owner;
  if(whole<1||!from||!identity||identity!==member())return sending;
  seconds-=whole;
  sending=sending.then(()=>studioJsonRequest('learning/study-time',{area:from,seconds:whole},undefined,{keepalive:true})).catch(()=>{});
  return sending;
 }
 function tick(){
  sample();
  const next=member(),place=next?currentArea():'';
  if(next!==owner||place!==area){
   void send();
   if(place&&!area)touched=Date.now();
   owner=next;area=place;seconds=0;
  }else if(seconds>=REPORT)void send();
 }
 function flush(){tick();return send()}
 function visible(){
  if(document.hidden){if(timer!==null){void flush();clearInterval(timer);timer=null}sampled=0;return}
  if(timer!==null)return;
  sampled=touched=Date.now();timer=setInterval(tick,TICK);
 }
 for(const name of ['pointerdown','keydown','input','wheel','scroll','touchmove'])
  document.addEventListener(name,()=>{touched=Date.now()},{capture:true,passive:true});
 document.addEventListener('visibilitychange',visible);
 window.addEventListener('pagehide',()=>void flush());
 visible();
 return Object.freeze({flush});
})();
