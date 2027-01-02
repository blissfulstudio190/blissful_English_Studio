// Connects the mock exam module to this page. Everything the exam may use is listed here.
let speakingExamReady=null;
const speakingExamAllowed=()=>!!student?.id&&!student.guest_trial&&!admin&&!config.review&&!publicPage&&
 currentStudioView==='myLessons'&&!document.getElementById('speakingSimulationPanel').classList.contains('hidden');
function loadSpeakingExam(){
 return speakingExamReady??=studioModules.load('speaking').then(({mount})=>{
  const studio={
   // The account and the open page change while the exam is mounted, so they are read each time.
   get student(){return student},get admin(){return admin},get config(){return config},
   get publicPage(){return publicPage},get currentStudioView(){return currentStudioView},
   mockExam:window.studioMockExam,
   sampleScreen:window.studioSampleSession?studioSampleSpeakingScreen:undefined,
   api,make,button,activateMyLessonTab,
   studioMoreControl,studioFoldControl,studioLearningPoint,studioFeedbackNote,studioFeatureDescription,
   studyNoticeChoice,requestStudyNotice,suspendInlineStudy,speakingPassages,
   requestAzureAudio:(...request)=>requestAzureAudio(...request),
   createStudyRecorder,studyWavBase64,speakingRecordingWavs,
   speakingPronunciationWav,speakingPronunciationClips,renderPronunciationFeedback,
   studioSpeakingKit:typeof studioSpeakingKit==='function'?studioSpeakingKit:undefined,
   studyReadingSizeControl:typeof studyReadingSizeControl==='function'?studyReadingSizeControl:undefined,
   speakingStudentPorts:typeof speakingStudentPorts==='function'?speakingStudentPorts:undefined,
   speakingNotebook:typeof speakingNotebook==='function'?speakingNotebook:undefined
  };
  window.studioSpeakingSimulation=mount(studio);
 }).catch(error=>{speakingExamReady=null;throw error});
}
// Only an authorized student's selected mock-test screen needs the exam.
let speakingLoadPending=null;
function ensureSpeakingScripts(){
 if(window.studioSpeakingSimulation||speakingLoadPending)return speakingLoadPending;
 // A teacher's read-only view of a student never starts an exam.
 if(!studioModules.has('speaking')||window.studioStudentPreview&&!window.studioSampleSession||!speakingExamAllowed())return null;
 const panel=document.getElementById('speakingSimulationPanel'),setup=document.getElementById('speakingSetup'),status=document.getElementById('speakingStatus');
 setup.hidden=true;panel.setAttribute('aria-busy','true');status.textContent='모의고사 준비 중…';
 return speakingLoadPending=loadSpeakingExam().then(()=>{
  setup.hidden=false;status.textContent='';window.studioSpeakingSimulation.sync();
 }).catch(error=>{
  status.textContent=error.message+' ';
  const retry=button('다시 시도','secondary compact-action');
  retry.onclick=()=>{if(speakingExamAllowed())ensureSpeakingScripts();};status.append(retry);
 }).finally(()=>{speakingLoadPending=null;panel.removeAttribute('aria-busy');});
}
