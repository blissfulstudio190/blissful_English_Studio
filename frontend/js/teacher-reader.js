
(function(){
 const $r=id=>document.getElementById(id),root=$r('teacherReaderPage');
 root.classList.add('reader-empty');
 const paper=$r('readerPaper'),pdfPane=$r('readerPdfPane'),voice=$r('readerVoice'),speed=$r('readerSpeed'),volume=$r('readerVolume'),status=$r('readerStatus'),progress=$r('readerProgress');
 let sidebarBeforeFocus=false,sidebarCompact=null,desktopSidebarHidden=false,previousReadingPosition=null,seekGesture=false;const backToReading=$r('readerBackToReading');
 let currentPaper=paper,player=null,pages=[],progressBounds=[],wordCounts=[],physicalPages=new Map(),pageListDirty=true,pageButtons=[],currentPageButton=null,pageIndex=0,position=0,atPageStart=true,base=0,activeSpeechPlan=null,pageBridge=null,pendingVisualSeek=null,words=[],active=null,selected=null,file=null,fileTitle='',epoch=0,importEpoch=0,busy=false,initialized=false,playingState='idle',pending=false;
 const allowed=()=>!!qaIdentity(),visible=()=>allowed()&&currentStudioView==='teacherReaderPage',member=()=>qaIdentity().startsWith('student:');
 const libraryAvailable=()=>!local&&studioLearningInteractive();
 const sample=!!window.studioStudentPreview&&studioLearningInteractive();
 const follow=createStudyReadingFollow({canAutoResume:()=>searchTools.hidden||!hits.length,target:()=>pdfPane.hidden?(active||studyWordAt(words,position,true)?.span):activeOriginal,pane:()=>pdfPane.hidden?paper:pdfPane,enabled:()=>visible()&&isStudyPlaybackActive(playingState),onChange:()=>{paintFollow();readerViewport=captureReaderViewport()}});
 let pageNotes=[],editRich='',placement='',bookmarks=[],outlineLoaded='',outlineEpoch=0,documentExpires=null,bookmarkBusy=false,repeatEnabled=false,repeatSpan=null,abRange=null,sleepUntil=0,sleepTimer=null;
 let owner='',usageEpoch=0,quota=null,documentId=null,libraryRows=[],libraryEpoch=0,libraryActionEpoch=0,libraryBusy=false,lastPosition='',positionRequested='',positionSaveAt=0,positionQueue=Promise.resolve(),restoreOriginalScroll=false,selectedText='',selectedRange=null,selectedHighlightRanges=[],annotations=[],annotationBusy=false;
 let highlightMode='',markingGesture=false,pendingUserSelection=false,readingAreas={},areaMode='',areaBusy=false,areaPreview=false,editUndo=[],editRedo=[],pendingEdit=null,editGeneration=0,quickToolbar=null,mobileControlsExpanded=false,returningToLibrary=false;
 const libraryThumbCache=new Map();let libraryThumbObserver=null,libraryThumbQueue=[],libraryThumbLoading=false;
 const shadowHost=$r('readerShadowPanel'),shadowToggle=$r('readerShadowToggle');let shadowViewBefore=null;
 // Practice recordings remain private and bounded to the open document.
 let shadowSession={attempts:[],positions:new Map()};
 const pronunciationMarks=['studio-pronunciation-omitted','studio-pronunciation-practice','studio-pronunciation-current'];
 function clearPronunciationMarks(){for(const key of pronunciationMarks)window.CSS?.highlights?.delete(key)}
 function normalizedPronunciationWord(text){return String(text||'').normalize('NFKC').toLowerCase().replace(/’/g,"'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu,'')}
 function pronunciationRanges(word,unit){
  if(!unit||typeof unit.start!=='number'||!word)return [];
  const key=normalizedPronunciationWord(word);
  return words.filter(w=>key&&w.start>=unit.start&&w.end<=unit.start+unit.text.length&&w.span.isConnected&&currentPaper.contains(w.span)&&normalizedPronunciationWord(w.span.textContent)===key).map(w=>{const range=document.createRange();range.selectNodeContents(w.span);return range});
 }
 function paintPronunciationMarks(data,unit){
  clearPronunciationMarks();
  if(!window.CSS?.highlights||typeof Highlight==='undefined')return;
  const omitted=[],practice=[];
  for(const word of data.words||[]){
   if(word.issue==='Insertion')continue;
   (word.issue==='Omission'?omitted:practice).push(...pronunciationRanges(word.word,unit));
  }
  if(omitted.length)CSS.highlights.set(pronunciationMarks[0],new Highlight(...omitted));
  if(practice.length)CSS.highlights.set(pronunciationMarks[1],new Highlight(...practice));
 }
 function locatePronunciationWord(word,kind,unit){
  window.CSS?.highlights?.delete(pronunciationMarks[2]);
  if(kind==='inserted')return;
  const ranges=pronunciationRanges(word,unit);if(!ranges.length)return;
  if(window.CSS?.highlights&&typeof Highlight!=='undefined')CSS.highlights.set(pronunciationMarks[2],new Highlight(...ranges));
  scrollStudyRange(ranges[0]);
 }
 const library=$r('readerLibrary'),libraryList=$r('readerLibraryList'),libraryStatus=$r('readerLibraryStatus');
 let libraryReturnId='',restoreLibrarySelection=false,lessonSource=null;
 function syncIdentity(){const identity=qaIdentity();if(owner!==identity){resetFileActivity();savingDrop=false;owner=identity;libraryReturnId='';restoreLibrarySelection=false;usageEpoch++;libraryEpoch++;quota=null;libraryPro=null;documentId=null;lastPosition='';positionRequested='';libraryRows=[];libraryThumbCache.clear();libraryThumbObserver?.disconnect();libraryThumbQueue=[];libraryActionEpoch++;libraryBusy=false;libraryList.querySelectorAll('dialog').forEach(parkInlineForm);libraryList.replaceChildren();libraryStatus.textContent='';$r('readerLibraryUsage').textContent='';$r('readerLibrarySearch').value='';$r('readerLibraryFavorites').checked=false;$r('readerLibrarySort').value='recent';libraryFileType.value='';resetLibraryFolders();setLibraryOpen(false);$r('readerLibraryExpiry').hidden=true;$r('readerLibraryExpiry').textContent='';clear();voice.replaceChildren();$r('studentReaderQuota').textContent='';voiceQuota.textContent='';voiceQuota.hidden=true;}const studentMode=member();$r('studentReaderOpen').hidden=!studentMode;$r('studentReaderOpen').classList.toggle('hidden',!studentMode);$r('studentReaderBack').hidden=!studentMode;$r('studentReaderQuota').hidden=true;voiceQuota.hidden=true;}
 async function refreshUsage(){
  if(!member()||!visible())return;const identity=qaIdentity(),token=++usageEpoch,el=$r('studentReaderQuota');
  if(local){el.hidden=true;voiceQuota.hidden=true;return}
  try{const d=await api('student/reader/usage');if(token!==usageEpoch||identity!==qaIdentity()||!visible())return;quota=d;
   if(typeof d.pro==='boolean'&&libraryPro!==d.pro){libraryPro=d.pro;syncLibraryControls()}
   const voiceMessages=[];if(sample)voiceMessages.push('샘플 · 기기 음성으로 듣기');else if(!d.voice_enabled)voiceMessages.push('Azure 준비 중 · 선택한 음성 유지');
   const freeLeft=d.pro?null:d.free_voice_remaining??null;
   if(freeLeft===0)voiceMessages.push('무료 음성을 모두 사용해 새 음성은 기기 음성으로 재생해요');
   else if(freeLeft!==null&&freeLeft<=d.voice_limit*.2)voiceMessages.push('무료 음성 '+voiceTimeLabel(freeLeft)+' 남음');
   else if(!d.introductory_unlimited&&d.voice_remaining<=Math.min(2000,d.voice_limit*.1))voiceMessages.push('오늘 새 음성 '+d.voice_remaining.toLocaleString()+'자 남음');
   voiceQuota.textContent=voiceMessages.join(' · ');voiceQuota.hidden=!voiceMessages.length;
   const documentLow=!d.introductory_unlimited&&d.document_remaining<=1;
   el.textContent=documentLow?'오늘 문서 및 OCR '+d.document_remaining+'회 남음':'';el.hidden=!documentLow;paintButtons();
  }catch{
   // The server still enforces every limit, so a missed check is not the learner's problem.
   if(token===usageEpoch&&identity===qaIdentity())el.hidden=true;
  }
 }

 $r('studentReaderOpen').onclick=()=>{if(member())view('teacherReaderPage')};$r('studentReaderBack').onclick=()=>{if(member())view('myLessons')};
 const report=(t,state)=>{
  if(state)status.dataset.noticeState=state;else delete status.dataset.noticeState;
  status.textContent=t;
 };
 const workspace=root.querySelector('.reader-workspace'),toolbar=root.querySelector('.reader-toolbar'),sidebar=root.querySelector('.reader-sidebar'),body=root.querySelector('.reader-body');
 const hero=root.querySelector('.reader-hero'),documentActions=hero.querySelector('.reader-document-actions'),dockAnchor=document.createComment('reader playback dock');
 const controls=make('div','reader-inline-controls reader-control-dock document-reader-dock');controls.dataset.studyTitle=root.querySelector('.reader-page-title')?.textContent.trim()||'Reader';toolbar.before(dockAnchor,controls);controls.append(toolbar,root.querySelector('.reader-progress'),status);
 const mobileExpand=button('도구 모음 펼치기','secondary reader-mobile-expand',()=>{mobileControlsExpanded=!mobileControlsExpanded;syncMobileControls()});mobileExpand.id='readerMobileExpand';mobileExpand.hidden=true;mobileExpand.setAttribute('aria-expanded','false');studyIcon(mobileExpand,'chevron-down','도구 모음 펼치기');controls.insertBefore(mobileExpand,status);
 const playerDisclosure=studyDockSettings(controls,toolbar),playerSettings=studySettingsHost(playerDisclosure);
 const playbackPreferences=make('div','reader-settings-preferences');playbackPreferences.setAttribute('role','group');playbackPreferences.setAttribute('aria-label','재생 환경');playerSettings.append(playbackPreferences);
 const voiceQuota=make('p','tiny reader-voice-quota');voiceQuota.id='readerVoiceQuota';voiceQuota.hidden=true;voiceQuota.setAttribute('role','status');
 studyIcon(playerDisclosure.querySelector('summary'),'settings','재생 설정');
 const fontSize=$r('readerFont');fontSize.setAttribute('aria-label','글자 크기');
 const speedField=studySettingsField(playbackPreferences,speed.closest('label'),'gauge','속도',()=>Number(speed.value).toFixed(2).replace(/0+$/,'').replace(/\.$/,'')+'×');
 const volumeField=studySettingsField(playbackPreferences,volume.closest('label'),'volume','볼륨',()=>volume.value+'%');
 const fontField=studySettingsField(playbackPreferences,fontSize.closest('label'),'text-size','글자 크기',()=>fontSize.value+'px');
 studySettingsField(playbackPreferences,voice.closest('label'),'voice-select','읽기 음성 선택');
 playerDisclosure.addEventListener('toggle',()=>{if(!playerDisclosure.open)for(const field of playerSettings.querySelectorAll('.reader-setting-field[open]'))field.open=false});
 const returnPosition=button('','secondary reader-return-position',restorePreviousPosition);
 returnPosition.id='readerPreviousPosition';returnPosition.disabled=true;pdfEditIcon(returnPosition,'previousPosition','이전 읽기 위치로 돌아가기');
 backToReading.textContent='이어 읽기';backToReading.classList.add('reader-follow-position');toolbar.append(returnPosition);studyIcon(backToReading,'target','이어 읽기');
 studyIcon($r('readerLibraryOpen'),'library','내 문서함');
 const addMenu=$r('readerAddMenu'),closeAddMenu=bindStudioDropdown(addMenu,addMenu.querySelector('.reader-add-actions'));
 function closeReaderMenus(){
  closeAddMenu();$r('readerInfoMenu').open=$r('readerFilterMenu').open=false;closeLibraryMenu();
 }
 const offlineButton=button('오프라인용 저장','secondary',()=>{
  if(!documentId||!visible()||!pages.length){report('저장된 문서를 먼저 열어 주세요.');return}
  if(pages.length>500||pages.reduce((n,p)=>n+p.text.length,0)>100000){report('오프라인 저장은 10만 자 이하 문서만 지원합니다.');return}
  if(!window.studioStudentPreview&&window.StudioNativeBridge?.saveOffline({id:documentId,title:fileTitle.slice(0,255),expires:documentExpires==null?null:Math.floor(documentExpires*1000),page:pageIndex,offset:Math.min(page().text.length,Math.max(0,position)),pages:pages.map(p=>({text:p.text,label:p.label}))}))report('앱에서 오프라인 저장을 확인해 주세요.');
 });
 offlineButton.hidden=true;playerSettings.append(offlineButton);
 document.addEventListener('studio-native-ready',()=>{offlineButton.hidden=!!window.studioStudentPreview||!window.StudioNativeBridge?.available()});
 document.addEventListener('studio-offline-result',e=>{if(visible())report(e.detail?.ok?'오프라인용 문서를 저장했습니다.':'오프라인 저장을 완료하지 못했습니다.')});

 voice.setAttribute('aria-label','읽기 음성');
 
 // Reader dock placement is owned by CSS; neither focus nor normal mode uses a header offset.
 status.setAttribute('aria-live','polite');status.classList.add('reader-visible-status');
 const layoutTools=make('div','reader-layout-tools');root.querySelector('.reader-view-actions').before(layoutTools);
 const bookmarkButton=button('책갈피 추가','secondary',()=>{const location=bookmarkLocation();if(!location||!documentId)return;const existing=currentBookmark();if(existing)void changeBookmark('delete_bookmark',{bookmark_id:existing.id});else void changeBookmark('bookmark',location)});
 bookmarkButton.id='readerBookmark';bookmarkButton.hidden=true;bookmarkButton.setAttribute('aria-pressed','false');
 const pageNav=make('div','reader-page-stepper');
 pageNav.setAttribute('role','group');pageNav.setAttribute('aria-label','페이지 이동');pageNav.hidden=true;
 const previous=studyIcon(button('','secondary',()=>jumpToPage(pageIndex-1)),'page-previous','이전 페이지');
 const next=studyIcon(button('','secondary',()=>jumpToPage(pageIndex+1)),'page-next','다음 페이지');
 const pageText=$r('readerPageText');
 pageNav.append(previous,pageText,next);
 const pageNavigation=$r('readerPageNavigation');
 const bookmarkDetails=make('details','reader-layout-settings'),bookmarkList=make('div','reader-page-list');
 bookmarkDetails.id='readerBookmarks';bookmarkDetails.hidden=true;bookmarkDetails.append(make('summary','','내 책갈피'),bookmarkList);pageNavigation.before(bookmarkDetails);
 const outlineDetails=make('details','reader-layout-settings'),outlineList=make('div','reader-page-list');
 outlineDetails.id='readerOutline';outlineDetails.hidden=true;outlineDetails.append(make('summary','','PDF 목차'),outlineList);bookmarkDetails.before(outlineDetails);
 function bookmarkLocation(){const p=page();return p?{page:p.page,offset:p.sourceOffset+Math.floor(position)}:null}
 function currentBookmark(){const location=bookmarkLocation();return location&&bookmarks.find(b=>b.page===location.page&&b.offset===location.offset)}
 function paintBookmarkButton(){
  const hidden=!documentId,disabled=hidden||!page()||bookmarkBusy||busy;
  if(bookmarkButton.hidden!==hidden)bookmarkButton.hidden=hidden;
  if(bookmarkButton.disabled!==disabled)bookmarkButton.disabled=disabled;
  const pressed=!hidden&&!!currentBookmark(),label=pressed?'책갈피 해제':'책갈피 추가';
  if(bookmarkButton.getAttribute('aria-pressed')!==String(pressed))bookmarkButton.setAttribute('aria-pressed',String(pressed));
  if(bookmarkButton.title!==label)studyIcon(bookmarkButton,'bookmark',label);
 }
 function resetReaderNavigation(){editGeneration++;editUndo=[];editRedo=[];pendingEdit=null;annotationBusy=false;paintEditHistory();areaPreview=false;readingAreas={};documentTools.open=false;setScope('page');setAreaMode('');setHighlightMode('');resetPreviousPosition();closePdfSticky(pdfPane);pageNotes=[];editRich='';setPlacement('');bookmarks=[];documentExpires=null;annotationSearch.value='';annotationFilter.value='';outlineEpoch++;outlineLoaded='';outlineDetails.open=false;outlineDetails.hidden=true;outlineList.replaceChildren();bookmarkDetails.open=false;pageNavigation.open=true;setRepeat(false);clearAB();setSleep(0)}
 function paintReaderNavigation(){
  paintBookmarkButton();pageNavigation.hidden=!pages.length;
  bookmarkDetails.hidden=!documentId;void loadOutline();
  bookmarkList.replaceChildren();
  if(!bookmarks.length)bookmarkList.append(make('p','tiny','저장된 책갈피가 없습니다.'));
  for(const b of bookmarks){
   const row=make('div','board-actions'),jump=button(b.page+'쪽 · '+b.title,'secondary',()=>jumpBookmark(b));
   row.append(jump,button('삭제','secondary',()=>void changeBookmark('delete_bookmark',{bookmark_id:b.id})));bookmarkList.append(row);
  }
 }
 function jumpBookmark(b){
  const i=pages.findIndex(p=>p.page===b.page&&b.offset>=p.sourceOffset&&(b.offset<p.sourceOffset+p.text.length||b.offset===p.sourceOffset&&p.text.length===0));
  const fallback=pages.reduce((index,p,i)=>p.page===b.page?i:index,-1);
  if(i<0&&fallback<0)return;
  const index=i<0?fallback:i;rememberReadingPosition(index,b.offset-pages[index].sourceOffset);go(index,false,false);setPosition(b.offset-page().sourceOffset,true);if(!pdfPane.hidden)centerReadingWord(activeOriginal||pdfActive,pdfPane);void savePosition();
 }
 async function changeBookmark(action,extra){
  if(!visible()||!documentId||bookmarkBusy)return;
  const id=documentId,identity=qaIdentity();bookmarkBusy=true;bookmarkButton.disabled=true;
  try{const result=await api('reader/library',{action,id,...extra});if(id!==documentId||identity!==qaIdentity()||!visible())return;bookmarks=result.bookmarks||[];report(action==='bookmark'?'책갈피를 저장했습니다.':'책갈피를 삭제했습니다.')}
  catch(e){if(id===documentId&&identity===qaIdentity())report(e.message)}
  finally{bookmarkBusy=false;paintReaderNavigation()}
 }
 async function loadOutline(){
  if(!visible()||!documentId||!file?.name.toLowerCase().endsWith('.pdf')||outlineLoaded===documentId)return;
  const id=documentId,identity=qaIdentity(),token=++outlineEpoch;
  outlineLoaded=id;
  try{
   const result=await api('reader/library/'+encodeURIComponent(id)+'/outline');if(token!==outlineEpoch||id!==documentId||identity!==qaIdentity())return;
   if(!visible()){outlineLoaded='';return}
   outlineList.replaceChildren();
   for(const item of result.items||[]){const index=pages.findIndex(p=>p.page===item.page);if(index<0)continue;const b=button(item.title+' · '+item.page+'쪽','secondary',()=>{const current=pages.findIndex(p=>p.page===item.page);if(current>=0)jumpToPage(current)});b.style.paddingInlineStart=(10+Math.min(5,item.level)*8)+'px';outlineList.append(b)}
   outlineDetails.hidden=!outlineList.childElementCount;outlineDetails.open=!outlineDetails.hidden;
  }catch{if(token===outlineEpoch&&id===documentId&&identity===qaIdentity()){outlineDetails.hidden=true;outlineDetails.open=false;if(!visible())outlineLoaded=''}}
 }
 const repeatButton=button('문장 반복','secondary',()=>{stop();setRepeat(!repeatEnabled);report(repeatEnabled?'문장 반복 켜짐':'문장 반복 꺼짐')});
 repeatButton.setAttribute('aria-pressed','false');studyIcon(repeatButton,'repeat','문장 반복');
 function setRepeat(enabled){if(enabled)clearAB();repeatEnabled=enabled;repeatSpan=null;repeatButton.setAttribute('aria-pressed',String(enabled));repeatButton.textContent=enabled?'문장 반복 끄기':'문장 반복';studyIcon(repeatButton,'repeat',repeatButton.textContent)}
 const sleepLabel=make('label','','취침 타이머'),sleepChoice=make('select');
 for(const [value,label] of [[0,'꺼짐'],[15,'15분'],[30,'30분'],[60,'60분']]){const opt=make('option','',label);opt.value=String(value);sleepChoice.append(opt)}
 sleepChoice.setAttribute('aria-label','취침 타이머');sleepLabel.append(sleepChoice);sleepChoice.addEventListener('change',()=>setSleep(Number(sleepChoice.value)));
 let sleepDisplay='';
 const sleepField=studySettingsField(playbackPreferences,sleepLabel,'timer','취침 타이머',()=>sleepDisplay);
 sleepField.details.classList.add('reader-sleep-field');
 const sleepSummary=sleepField.details.querySelector('summary');
 playerSettings.append(voiceQuota);
 function refreshSleep(){
  const remaining=Math.max(0,sleepUntil-Date.now()),minutes=Math.ceil(remaining/60000);
  if(sleepUntil&&!remaining){sleepEnd();return}
  sleepDisplay=minutes?minutes+'분':'';sleepField.refresh();
  const state=minutes?minutes+'분 남음':'꺼짐';
  sleepSummary.title='취침 타이머 · '+state;
  sleepSummary.setAttribute('aria-label',sleepSummary.title);
  if(remaining)sleepTimer=setTimeout(refreshSleep,remaining-(minutes-1)*60000);
 }
 refreshSleep();
 function sleepEnd(){if(!sleepUntil)return;setSleep(0);stop();void savePosition();report('취침 타이머가 재생을 정지했습니다.')}
 function setSleep(minutes){
  clearTimeout(sleepTimer);sleepTimer=null;sleepUntil=minutes>0?Date.now()+minutes*60000:0;
  sleepChoice.value=String(minutes);refreshSleep();player?.setDeadline?.(sleepUntil);
 }

 function sentenceRanges(text){
  return typeof Intl.Segmenter==='function'?Array.from(new Intl.Segmenter('en',{granularity:'sentence'}).segment(text),p=>({start:p.index,end:p.index+p.segment.length})):Array.from(text.matchAll(/[^.!?]+[.!?]*/g),m=>({start:m.index,end:m.index+m[0].length}));
 }
 function sentenceRange(text,offset){return sentenceRanges(text).find(r=>offset<r.end)||{start:0,end:text.length}}
 function moveSentence(direction){
  if(!visible()||!page()?.text.trim()||pending)return;
  const plan=speechPlan(page()),ranges=sentenceRanges(plan.text),offset=atPageStart?0:plan.spokenAt(position);
  const index=ranges.findIndex(r=>offset<r.end);const target=index<0?ranges.length-1:Math.max(0,index+direction);
  if(!ranges.length)return;
  if(target>=ranges.length){if(pageIndex+1<pages.length)jumpToPage(pageIndex+1);else report('마지막 문장입니다.');return}
  const destination=plan.sourceAt(ranges[target].start);rememberReadingPosition(pageIndex,destination);const resume=playingState==='playing';stop();clearAB();setPosition(destination,true);void savePosition();if(resume)void begin();
 }
 const sentenceControls=make('div','reader-sentence-controls');
 const prevSentence=button('이전 문장','secondary',()=>moveSentence(-1)),nextSentence=button('다음 문장','secondary',()=>moveSentence(1));
 const markA=button('A 지정','secondary',()=>{if(!page()?.text.trim())return;stop();setRepeat(false);abRange={page:page(),start:position,end:null};paintAB();report('반복 시작점을 지정했습니다. 종료할 단어를 선택하고 B를 지정하세요.')});
 const markB=button('B 지정','secondary',()=>{
  if(!abRange||abRange.page!==page())return;
  const plan=speechPlan(page()),start=plan.spokenAt(abRange.start),end=plan.spokenAt(position);
  if(end<=start){report('A보다 뒤의 단어를 선택해 주세요.');return}
  stop();abRange.end=position;paintAB();report('A–B 반복 구간 설정 완료');
 });
 const cancelAB=button('반복 해제','secondary',()=>{stop();clearAB();report('구간 반복을 해제했습니다.')});
 function paintAB(){markA.setAttribute('aria-pressed',String(!!abRange));markB.setAttribute('aria-pressed',String(abRange?.end!=null));markB.disabled=!abRange;cancelAB.disabled=!abRange}
 function clearAB(){abRange=null;paintAB()}
 studyIcon(prevSentence,'skip-back','이전 문장');studyIcon(nextSentence,'skip-forward','다음 문장');studyIcon(cancelAB,'repeat-off','구간 반복 해제');
  markA.textContent='A';markB.textContent='B';markA.setAttribute('aria-label','반복 시작점 지정');markB.setAttribute('aria-label','반복 종료점 지정');markA.title='A · 구간 반복 시작점 지정';markB.title='B · 구간 반복 종료점 지정 (A 이후)';
  sentenceControls.setAttribute('role','group');sentenceControls.setAttribute('aria-label','문장 및 구간 반복');sentenceControls.append(repeatButton,markA,markB,cancelAB);playerSettings.append(sentenceControls);
  paintAB();

 const toggleSidebar=button('페이지 목록 접기','secondary reader-page-toggle',()=>{const anchor=captureReaderViewport();setSidebarHidden(!body.classList.contains('reader-pages-hidden'));restoreReaderViewport(anchor)});
 sidebar.after(toggleSidebar);
 function setSidebarHidden(hidden){body.classList.toggle('reader-pages-hidden',hidden);const label=hidden?'페이지 목록 펼치기':'페이지 목록 접기';toggleSidebar.textContent=label;studyIcon(toggleSidebar,hidden?'panel-expand':'panel-collapse',label);toggleSidebar.setAttribute('aria-expanded',String(!hidden));}sidebar.id='readerPageSidebar';toggleSidebar.setAttribute('aria-controls',sidebar.id);toggleSidebar.setAttribute('aria-expanded','true');setSidebarHidden(false);
 const focus=button('집중 모드','secondary',()=>setFocus(!root.classList.contains('reader-focus-mode')));
 function setFocus(on){
  if(on===root.classList.contains('reader-focus-mode'))return;
  const anchor=captureReaderViewport();
  if(on){
   sidebarBeforeFocus=body.classList.contains('reader-pages-hidden');
   setSidebarHidden(true);
  }else{
   setSidebarHidden(sidebarBeforeFocus);
  }
  root.classList.toggle('reader-focus-mode',on);
  paintStudyFocusButton(focus,on);
  syncCompactReader();
  syncCompactStudyDock(controls);
  restoreReaderViewport(anchor);
 }
 focus.id='readerFocusToggle';paintStudyFocusButton(focus,false);
 document.addEventListener('keydown',e=>{
  if(!visible()||e.defaultPrevented||!['Escape','Tab'].includes(e.key)||document.querySelector('dialog[open]'))return;
  if(selectedRange&&!selectionActions.hidden){
   if(e.key==='Tab'&&selectionActions.contains(e.target))selectionTabEntered=true;
   if(e.key==='Escape'){
    e.preventDefault();
    if(selectionActions.contains(e.target))(pdfPane.hidden?paper:pdfPane).focus({preventScroll:true});
    resetSelectionActions();return;
   }
   if(e.key==='Tab'&&!e.shiftKey&&!selectionTabEntered&&!selectionActions.contains(e.target)&&(e.target===document.body||paper.contains(e.target)||pdfPane.contains(e.target))){
    e.preventDefault();selectionActions.querySelector('button:enabled:not([hidden])')?.focus({preventScroll:true});return;
   }
  }
  if(e.key==='Escape'&&!shadowHost.hidden&&shadowHost.contains(e.target)){e.preventDefault();shadowHost.firstElementChild?.requestClose();return}
  if(e.key==='Escape'&&root.classList.contains('reader-focus-mode')){setFocus(false);focus.focus()}
 });
 const setting=(title,values,initial,change)=>{const label=make('label','',title),select=make('select');for(const [value,name] of values){const o=make('option','',name);o.value=value;select.append(o)}select.value=initial;select.addEventListener('change',()=>change(select.value));label.append(select);layoutTools.append(label);return select};
 const advancedFields=make('div','reader-layout-tools reader-direct-settings'),advancedLayout=make('details','reader-layout-settings study-advanced-tools');advancedLayout.append(studyIcon(make('summary','','추가 도구'),'chevron-down','추가 도구'),advancedFields);layoutTools.append(advancedLayout);
 const prefKey=()=> 'blissful-reader-layout-v1:'+qaIdentity();
 function savePreferences(){try{localStorage.setItem(prefKey(),JSON.stringify({auto:$r('readerAuto').checked,flow:flow.value,width:width.value,font:font.value,spacing:spacing.value,theme:theme.value,size:$r('readerFont').value}))}catch{}}
 function applyPreferences(){layoutSize.value=fontSize.value;fontField.refresh();paper.dataset.readWidth=width.value;paper.dataset.readFont=font.value;paper.dataset.readSpacing=spacing.value;paper.dataset.readTheme=theme.value;paper.style.fontSize=Number($r('readerFont').value)+'px';savePreferences()}
 function loadPreferences(){let p={};try{p=JSON.parse(localStorage.getItem(prefKey())||'{}')}catch{}$r('readerAuto').checked=p.auto!==false;for(const [el,key,def] of [[flow,'flow','flow'],[width,'width','wide'],[font,'font','serif'],[spacing,'spacing','1.6'],[theme,'theme','ivory'],[$r('readerFont'),'size','22']])el.value=Array.from(el.options).some(o=>o.value===p[key])?p[key]:def;applyPreferences()}
 const layoutFields=make('div','reader-layout-tools reader-text-layout-fields');layoutFields.setAttribute('role','group');layoutFields.setAttribute('aria-label','텍스트 레이아웃 설정');
 const flow=setting('텍스트 배치',[['flow','연속 텍스트'],['original','추출된 배치']],'flow',()=>{savePreferences();if(page()){const at=position;stop();renderPage();setPosition(at,true)}});
 const width=setting('읽기 폭',[['narrow','좁게'],['standard','보통'],['wide','넓게']],'wide',applyPreferences);
 const font=setting('글꼴',[['serif','Gelasio'],['sans','고딕체']],'serif',applyPreferences);
 const spacing=setting('줄 간격',[['1.4','좁게'],['1.6','보통'],['1.9','넓게']],'1.6',applyPreferences);
 const theme=setting('용지 색상',[['ivory','아이보리'],['white','흰색'],['dark','어둡게']],'ivory',applyPreferences);
 const layoutSize=setting('글자 크기',Array.from(fontSize.options,o=>[o.value,o.textContent]),fontSize.value,value=>{
  fontSize.value=value;applyPreferences();
 });
 layoutSize.setAttribute("aria-label","글자 크기");
 for(const settingControl of [flow,width,font,layoutSize,spacing,theme])layoutFields.append(settingControl.closest('label'));
 const search=make('input');search.type='search';search.placeholder='문서 내 검색';search.setAttribute('aria-label','문서 내 검색');
 // Search only the authenticated Reader's in-memory text. Never persist a second
 // copy of private documents on a shared student's or teacher's device.
 function matchSections(texts,query,exact,whole){
  const literal=query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s+');
  const edge='[\\p{L}\\p{M}\\p{N}_]';
  const pattern=new RegExp(whole?'(?<!'+edge+')'+literal+'(?!'+edge+')':literal,exact?'gu':'giu');
  const matches=[];
  for(const [i,text] of texts.entries()){
   for(const m of text.matchAll(pattern))matches.push({i,start:m.index,end:m.index+m[0].length});
  }
  return matches;
 }
 const searchTools=make('div','reader-search-tools'),searchCount=make('output'),searchList=make('div','reader-find-results');
 searchTools.id='readerFindBar';searchTools.hidden=searchList.hidden=true;
 searchTools.setAttribute('role','search');
 const findToggle=studyIcon(button('','secondary',()=>showFind(searchTools.hidden)),'search','문서 내 검색');
 findToggle.id='readerFind';findToggle.setAttribute('aria-controls',searchTools.id);findToggle.setAttribute('aria-expanded','false');
 const earlier=button('↑','secondary',()=>stepFind(-1));earlier.setAttribute('aria-label','이전 찾기');
 const later=button('↓','secondary',()=>stepFind(1));later.setAttribute('aria-label','다음 찾기');
 const closeFind=button('닫기','secondary',()=>{showFind(false);findToggle.focus()});
 const readHit=button('여기부터 읽기','secondary',()=>void visitHit(true));
 const listHits=button('목록','secondary',()=>{searchList.hidden=!searchList.hidden;paintHitList()});
 function findOption(text,label){
  const control=button(text,'secondary',()=>{control.setAttribute('aria-pressed',String(control.getAttribute('aria-pressed')!=='true'));runFind()});
  control.setAttribute('aria-pressed','false');control.setAttribute('aria-label',label);control.title=label;return control;
 }
 const matchCase=findOption('Aa','대소문자 구분'),wholeWord=findOption('단어','단어 단위로 검색');
 searchTools.append(search,searchCount,earlier,later,matchCase,wholeWord,listHits,readHit,closeFind,searchList);
 $r('readerSelectionActions').before(searchTools);
 let hits=[],hitIndex=-1,findTimer,findWorker=null,findVersion=0,hitGroups=new Map();
 function clearHits(){
  clearTimeout(findTimer);findVersion++;findWorker?.terminate();findWorker=null;
  hits=[];hitIndex=-1;hitGroups.clear();searchCount.textContent='';searchList.replaceChildren();
  for(const b of [earlier,later,listHits,readHit])b.disabled=true;
  root.querySelectorAll('.reader-hit').forEach(el=>el.classList.remove('reader-hit','reader-hit-current'));
 }
 function showFind(open){
  clearHits();searchTools.hidden=!open;searchList.hidden=true;listHits.setAttribute('aria-expanded','false');
  findToggle.setAttribute('aria-expanded',String(open));
  if(!open){search.value='';follow.check();return}
  documentTools.open=false;setAnnotationsOpen(false);search.focus();search.select();runFind();
 }
 function paintHits(){
  if(!hits.length)return;
  const chosen=hits[hitIndex];
  function mark(el,index,start,end){
   const matches=hitGroups.get(index)||[];
   let lo=0,hi=matches.length;
   while(lo<hi){const mid=(lo+hi)>>1;if(matches[mid].end<=start)lo=mid+1;else hi=mid}
   el.classList.toggle('reader-hit',!!matches[lo]&&matches[lo].start<end);
   el.classList.toggle('reader-hit-current',chosen.i===index&&chosen.start<end&&chosen.end>start);
  }
  for(const el of paper.querySelectorAll('[data-offset]')){
   const start=Number(el.dataset.offset);mark(el,Number(el.dataset.section),start,start+el.textContent.length);
  }
  for(const [n,entries] of originalWordIndex){
   const sections=physicalPages.get(n)?.sections||[];
   const offsets=sections.map(p=>[p,pages.indexOf(p)]);
   for(const {span,start,end} of entries){
    const pair=offsets.find(([p])=>start>=p.sourceOffset&&start<p.sourceOffset+p.text.length);
    if(pair)mark(span,pair[1],start-pair[0].sourceOffset,end-pair[0].sourceOffset);
   }
  }
 }
 function paintHitList(){
  listHits.setAttribute('aria-expanded',String(!searchList.hidden));
  if(searchList.hidden)return;
  searchList.replaceChildren();
  const begin=Math.floor(hitIndex/25)*25;
  if(begin)searchList.append(button('이전 25개','secondary',()=>{hitIndex=begin-1;void visitHit()}));
  hits.slice(begin,begin+25).forEach(({i,start,end},j)=>{
   const p=pages[i],row=button(p.label+' · '+p.text.slice(Math.max(0,start-18),end+24),'secondary',()=>{hitIndex=begin+j;searchList.hidden=true;void visitHit()});
   row.setAttribute('aria-current',String(begin+j===hitIndex));searchList.append(row);
  });
  if(begin+25<hits.length)searchList.append(button('다음 25개','secondary',()=>{hitIndex=begin+25;void visitHit()}));
  searchList.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
 }
 async function visitHit(play=false){
  const hit=hits[hitIndex];if(!hit||!visible())return;
  const {i,start}=hit,p=pages[i];
  searchCount.textContent=(hitIndex+1)+' / '+hits.length;
  paintHitList();
  const preserve=!play&&(!pdfPane.hidden||pending||playingState!=='idle'||editingLocked());
  if(play&&editingLocked()){report('편집을 마친 뒤 읽어 주세요.');return}
  if(preserve&&(pending||playingState!=='idle')){follow.detach();paintFollow()}
  if(!preserve){
   if(play){clearAB();setRepeat(false)}
   moveWordPosition(i,start,{scroll:true});
   void savePosition();
  }
  paintHits();
  if(!pdfPane.hidden){
   const figure=pdfImages.querySelector('[data-page="'+p.page+'"]');
   if(figure){
    centerReadingWord(figure,pdfPane);
    await queueOriginal(figure,pdfKey);
    if(hit!==hits[hitIndex]||!visible())return;
    paintHits();
    const word=figure.querySelector('.reader-hit-current');if(word)centerReadingWord(word,pdfPane);
   }
  }else{
   const target=paper.querySelector('.reader-hit-current');
   if(target)centerReadingWord(target,paper);
   else if(preserve){searchList.hidden=false;paintHitList()}
  }
  if(play&&hit===hits[hitIndex]&&page()===p){
   const plan=speechPlan(p);
   if(hasReadingArea(p.page)&&(!plan.text.trim()||Math.abs(plan.sourceAt(plan.spokenAt(start))-start)>1)){
    report('읽기 영역 밖의 결과입니다. 읽기 설정을 확인하세요.');return;
   }
   follow.resume();void begin();
  }
 }
 function stepFind(direction){
  if(!hits.length){runFind();return}
  hitIndex=(hitIndex+direction+hits.length)%hits.length;void visitHit();
 }
 function runFind(){
  clearHits();
  const query=search.value.trim();if(!query||!pages.length)return;
  const token=findVersion,args=[pages.map(displayText),query,matchCase.getAttribute('aria-pressed')==='true',wholeWord.getAttribute('aria-pressed')==='true'];
  searchCount.textContent='검색 중';
  function done(result){
   if(token!==findVersion)return;
   findWorker?.terminate();findWorker=null;
   if(!visible())return;
   hits=result;
   if(!hits.length){searchCount.textContent='결과 없음';return}
   for(const hit of hits){if(!hitGroups.has(hit.i))hitGroups.set(hit.i,[]);hitGroups.get(hit.i).push(hit)}
   hitIndex=Math.max(0,hits.findIndex(h=>h.i>=pageIndex));
   earlier.disabled=later.disabled=hits.length<2;listHits.disabled=readHit.disabled=false;
   void visitHit();
  }
  const fallback=()=>{if(token===findVersion)done(matchSections(...args))};
  try{
   const url=URL.createObjectURL(new Blob(['self.onmessage=e=>self.postMessage(('+matchSections.toString()+')(...e.data))'],{type:'text/javascript'}));
   try{findWorker=new Worker(url)}finally{URL.revokeObjectURL(url)}
   findWorker.onmessage=e=>done(e.data);findWorker.onerror=fallback;findWorker.postMessage(args);
  }catch{fallback()}
 }
 search.addEventListener('input',()=>{clearHits();findTimer=setTimeout(runFind,200)});
 search.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing){e.preventDefault();stepFind(e.shiftKey?-1:1)}
 });
 document.addEventListener('keydown',e=>{
  if(!visible()||!pages.length||library.open||!shadowHost.hidden||e.isComposing||document.querySelector('dialog[open]')||!root.getClientRects().length)return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){
   e.preventDefault();if(searchTools.hidden)showFind(true);else{search.focus();search.select()}
  }else if(e.key==='Escape'&&!searchTools.hidden){e.preventDefault();closeFind.click()}
 });
 const readingSettings=make('div','reader-reading-settings');
 readingSettings.setAttribute('role','group');readingSettings.setAttribute('aria-label','읽기 설정');
 readingSettings.append(layoutFields,$r('readerAuto').closest('label'));
 advancedFields.append(readingSettings,$r('readerOcr'));
 // Move the existing controls, not copies, to keep a single settings state.
 const documentTools=make('details','reader-mobile-tools'),documentToolFields=make('div','reader-mobile-tool-fields');
 documentTools.append(studyIcon(make('summary','','문서 도구'),'tools','문서 도구'),documentToolFields);documentTools.hidden=true;
 const readingMore=studioMoreControl(button('','secondary',()=>setReadingOptions(advancedFields.hidden)),'읽기 설정');
 readingMore.id='readerReadingMore';advancedFields.id='readerReadingOptions';
 readingMore.setAttribute('aria-controls',advancedFields.id);
 function setReadingOptions(open){
  advancedFields.hidden=!open;
  readingMore.setAttribute('aria-expanded',String(open));
 }
 documentTools.addEventListener('toggle',()=>{
  if(!documentTools.open)setReadingOptions(false);
 });
 documentTools.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||advancedFields.hidden||!(advancedFields.contains(event.target)||event.target===readingMore))return;
  event.preventDefault();event.stopPropagation();setReadingOptions(false);readingMore.focus();
 });
 anchorStudyDisclosure(documentTools,documentToolFields);
 const fileActions=make('div','reader-file-actions');
 const docBar=root.querySelector('.reader-paper-tools'),docBarAnchor=document.createComment('reader document toolbar');docBar.before(docBarAnchor);docBar.prepend(findToggle);
 const viewActions=root.querySelector('.reader-view-actions'),selectionActions=$r('readerSelectionActions');viewActions.before(bookmarkButton,documentTools);
 const quickStrip=make('div','reader-quick-tools');quickStrip.hidden=true;bookmarkButton.before(quickStrip);
 function syncReaderSidebar(mode){
  const phone=compactStudyMedia.matches;
  if(phone===sidebarCompact)return;
  if(phone){
   desktopSidebarHidden=body.classList.contains('reader-pages-hidden');
   setSidebarHidden(true);
  }else if(sidebarCompact!==null&&mode!=='focus')setSidebarHidden(desktopSidebarHidden);
  sidebarCompact=phone;
 }
 function syncReaderToolPlacement(compact){
  // Keep the actual control nodes and move them only on a mode change.
  if(compact!==documentTools.hidden)return;
  setReadingOptions(!compact);readingMore.hidden=!compact;
  if(compact){
   advancedLayout.open=false;advancedLayout.hidden=true;documentToolFields.append(viewActions,advancedFields);
  }else{
   advancedLayout.hidden=false;advancedLayout.append(advancedFields);layoutTools.append(advancedLayout);
   documentTools.after(viewActions);
  }
  documentTools.hidden=!compact;quickToolbar?.refresh();
 }
 function syncReaderLandscapeBar(){
  const landscape=shallowStudyMedia.matches;
  if(landscape&&docBar.parentElement!==controls)controls.insertBefore(docBar,mobileExpand);
  else if(!landscape&&docBar.parentElement===controls)docBarAnchor.after(docBar);
  controls.classList.toggle('reader-landscape-toolbar',landscape);
 }
 // Short landscape screens keep one toolbar row. Less frequent controls move, as the
 // same nodes, into the document tools and return when there is room again.
 const overflowTools=make('div','reader-overflow-tools');
 overflowTools.setAttribute('role','group');overflowTools.setAttribute('aria-label','문장 이동 및 파일');
 let oneRow=false;
 function syncOneRow(){
  const next=shallowStudyMedia.matches&&pages.length>0;
  if(next===oneRow)return;
  oneRow=next;root.classList.toggle('reader-one-row',oneRow);
  if(oneRow){
   overflowTools.append(prevSentence,nextSentence,bookmarkButton,downloadDocument,saveDocument,toggleSidebar);
   advancedFields.after(overflowTools);
  }else{
   skipBack.before(prevSentence);skipForward.after(nextSentence);
   fileActions.append(bookmarkButton,downloadDocument,saveDocument);
   sidebar.after(toggleSidebar);overflowTools.remove();
  }
 }
 // With room, search and filter join 추가 above the library, and the way back in takes the end of its title row.
 function placeLibraryTools(){
  const alone=!pages.length&&library.open&&!library.hidden,up=alone&&library.clientWidth>=760,search=library.querySelector('.reader-library-search')||documentActions.querySelector('.reader-library-search');
  root.classList.toggle('reader-library-tools-up',up);$r('readerHistory').hidden=!alone;
  if(up===documentActions.contains(search))return;
  const focused=document.activeElement,tools=[search,$r('readerFilterMenu')];
  if(up)$r('readerAddMenu').before(...tools);else library.querySelector('.reader-library-filters').append(...tools);
  if(tools.some(tool=>tool.contains(focused)))focused.focus({preventScroll:true});
 }
 function syncReaderHeader(mode=studyLayoutMode(root)){
  syncOneRow();placeLibraryTools();
  // Read once, before moving controls. A hidden Reader syncs again when it is shown.
  const shown=!root.classList.contains('hidden'),width=shown?root.clientWidth:0;
  const inHeader=mode!=='focus'&&!shallowStudyMedia.matches&&pages.length>0;
  if(inHeader){
   if(controls.parentElement!==hero)hero.append(controls);
   if(documentActions.parentElement!==controls)controls.insertBefore(documentActions,mobileExpand);
   const back=$r('studentReaderBack');
   if(compactStudyMedia.matches){if(back.parentElement!==hero)controls.before(back);}
   else if(back.parentElement!==documentActions)documentActions.prepend(back);
  }else{
   const actionsHost=oneRow&&mode!=='focus'?controls:hero;
   if(documentActions.parentElement!==actionsHost)actionsHost===controls?controls.insertBefore(documentActions,mobileExpand):hero.append(documentActions);
   const back=$r('studentReaderBack');
   if(oneRow){if(back.parentElement!==hero)hero.append(back);}
   else if(back.parentElement!==documentActions)documentActions.prepend(back);
   if(controls.parentElement!==workspace)dockAnchor.after(controls);
  }
  // Keep the same controls and page state when space beside the document tools runs out.
  const navHost=!oneRow&&width<480?progress.parentElement:docBar;
  if(pageNav.parentElement!==navHost)navHost.prepend(pageNav);
  controls.classList.toggle('reader-grouped-dock',inHeader);
  const wide=inHeader&&width>=1100;
  root.classList.toggle('reader-wide-header',wide);
  // The selection tools have one place on every screen: over the top right of the page.
  const target=$r('readerAnnotations');
  if(selectionActions.nextElementSibling!==target){
   const focused=selectionActions.contains(document.activeElement)?document.activeElement:null;
   target.before(selectionActions);
   focused?.focus({preventScroll:true});
  }
  root.style.setProperty('--reader-layout-zoom',String(shown&&root.currentCSSZoom||1));
  // Keep focus immediately after playback settings. Portrait phones put progress
  // on its own row and hide the toolbar extras when collapsed.
  const inlineSettings=pages.length>0;
  const settingsParent=inlineSettings?controls:toolbar;
  if(playerDisclosure.parentElement!==settingsParent){
   const focused=playerDisclosure.contains(document.activeElement)?document.activeElement:null;
   if(inlineSettings)controls.insertBefore(playerDisclosure,status);
   else toolbar.append(playerDisclosure);
   focused?.focus({preventScroll:true});
  }
  syncFocusPlacement();
  if(playerDisclosure.previousElementSibling!==backToReading){
   const focused=document.activeElement===backToReading;
   playerDisclosure.before(backToReading);
   if(focused)backToReading.focus({preventScroll:true});
  }
  syncFontPlacement(inHeader,width);
 }
 function syncFontPlacement(inHeader=root.classList.contains('reader-grouped-dock'),width=null){
  const modes=$r('readerViewModes'),details=fontField.details;
  const paired=!modes.hidden;
  const target=paired?modes:inHeader&&(width??root.clientWidth)>=1280?toolbar:playbackPreferences;
  if(details.parentElement!==target){
   details.open=false;
   if(target===playbackPreferences)target.prepend(details);
   else target.append(details);
  }
  details.classList.toggle('reader-direct-font',target!==playbackPreferences);
 }
 function syncFocusPlacement(){
  // Full screen sits right of the library button. Focus mode hides that header and an empty Reader
  // hides the button, so there it stays with the player.
  const after=root.classList.contains('reader-focus-mode')||!pages.length?playerDisclosure:$r('readerLibraryOpen');
  if(after.nextElementSibling!==focus){
   const restore=document.activeElement===focus;
   after.after(focus);
   if(restore)focus.focus({preventScroll:true});
  }
 }
 function syncMobileControls(){
  const mobile=compactStudyMedia.matches&&!shallowStudyMedia.matches&&studyLayoutMode(root)!=='focus'&&pages.length>0;
  const collapsed=mobile&&!mobileControlsExpanded;
  root.classList.toggle('reader-mobile-collapsed',collapsed);
  // Keep the same live toggle outside overflow, including while the toolbar is collapsed.
  const corner=collapsed?hero:fileActions;
  if(shadowToggle.parentElement!==corner){
   const focused=document.activeElement===shadowToggle;
   if(collapsed)hero.append(shadowToggle);else fileActions.prepend(shadowToggle);
   if(focused)shadowToggle.focus({preventScroll:true});
  }
  mobileExpand.hidden=!mobile;syncFocusPlacement();
  mobileExpand.setAttribute('aria-expanded',String(mobileControlsExpanded));
  studyIcon(mobileExpand,'chevron-down',mobileControlsExpanded?'도구 모음 접기':'도구 모음 펼치기');
  if(collapsed){playerDisclosure.open=false;documentTools.open=false;}
 }
 function syncCompactReader(){
  const mode=studyLayoutMode(root);
  syncReaderSidebar(mode);
  syncReaderToolPlacement(mode!=='normal'||pages.length>0);
  docBar.classList.toggle('reader-adaptive-tools',pages.length>0);
  quickToolbar?.refresh();
  syncStudyDisclosureMode(documentTools,mode);
  syncReaderLandscapeBar();syncReaderHeader(mode);syncMobileControls();
 }
 if(typeof ResizeObserver==='function')new ResizeObserver(()=>syncReaderHeader()).observe(root);
 compactStudyMedia.addEventListener('change',syncCompactReader);shallowStudyMedia.addEventListener('change',syncCompactReader);
 document.addEventListener('fullscreenchange',syncCompactReader);
 syncCompactReader();
 for(const [el,icon] of [[bookmarkButton,'bookmark'],[$r('readerPdfToggle'),'document'],[$r('readerTextView'),'text-view'],[$r('readerSavedAnnotations'),'notes-highlights'],[$r('readerSelectionShadow'),'selection-mic']])studyIcon(el,icon);
 // Preserve UTF-16 offsets by replacing only individual newline characters, never changing length.
 function displayText(p){const t=p?.text||'';if(flow.value==='original'||!['embedded','scan','ocr'].includes(p?.source))return t;return t.replace(/[^\n]+\n[^\n]+/g,block=>{const i=block.indexOf('\n'),a=block.slice(0,i),b=block.slice(i+1);return /\S/.test(a)&&/\S/.test(b)&&!/[\t]| {3,}/.test(a)&&!/[\t]| {3,}/.test(b)&&!/^\s*(?:[•▪*]|\d+[.)])\s/.test(b)&&!/[.!?:;]\s*$/.test(a)&&!/^\s*[-–—]/.test(b)?a+' '+b:block}).replace(/(?<=\S)\n(?=\S)/g,(m,at,all)=>{const a=all.slice(all.lastIndexOf('\n',at-1)+1,at),end=all.indexOf('\n',at+1),b=all.slice(at+1,end<0?all.length:end);return !/[.!?:;]\s*$/.test(a)&&!/[\t]| {3,}/.test(a+b)&&!/^\s*(?:[•▪*]|\d+[.)]|[-–—])/.test(b)?' ':m})}
 new MutationObserver(()=>{if(root.classList.contains('hidden')){resetSelectionActions();setPlacement('');setHighlightMode('');setAreaMode('');closeNotePopover();closePdfSticky(pdfPane);setFocus(false);setRepeat(false);clearAB();setSleep(0)}}).observe(root,{attributes:true,attributeFilter:['class']});
 const page=()=>pages[pageIndex];
 function resetPreviousPosition(){previousReadingPosition=null;seekGesture=false;returnPosition.disabled=true}
 function rememberReadingPosition(index,offset){
  if(!page()||!pages[index]||!visible()||busy||(index===pageIndex&&Math.floor(offset)===position))return;
  previousReadingPosition={page:page(),offset:position,atStart:atPageStart};returnPosition.disabled=false;return true;
 }
 function jumpToPage(index){if(!pages[index]||index===pageIndex)return;rememberReadingPosition(index,0);go(index)}
 function restorePreviousPosition(){
  if(!visible()||busy||!previousReadingPosition)return;
  const saved=previousReadingPosition,index=pages.indexOf(saved.page);resetPreviousPosition();
  if(index<0)return;
  if(index!==pageIndex)go(index,false,false);else stop();
  pendingVisualSeek=null;follow.resume();setPosition(saved.offset,true);
  position=saved.offset;atPageStart=saved.atStart;restoreOriginalScroll=!pdfPane.hidden;
  paintPosition();paintOriginalMarks();paintFollow();
  if(!pdfPane.hidden)centerReadingWord(activeOriginal||pdfActive,pdfPane);else centerReadingWord(selected||currentPaper,paper);
  void savePosition();report('이전 읽기 위치로 돌아왔습니다.');
 }
 function splitPages(input){const out=[];for(const p of input){const text=String(p.text||'');if(!text){out.push({...p,sourceOffset:0,text:'',label:'페이지 '+p.page+(p.source==='scan'?' · 스캔':' · 비어 있음')});continue;}let at=0,i=0;while(at<text.length){let end=Math.min(text.length,at+6000);if(end<text.length){const part=text.slice(at,end+1);let cut=part.lastIndexOf('\n');if(cut<=3000)cut=part.lastIndexOf(' ');if(cut>3000)end=at+cut+1;if(/[\uD800-\uDBFF]/.test(text[end-1]||''))end--;}out.push({...p,sourceOffset:at,text:text.slice(at,end),label:'페이지 '+p.page+(text.length>6000?' · '+(++i):'')});at=end;}}return out;}
 // Marking never controls playback. Only actions that change readable content
 // or open an editor block explicit transport; all edit modes still block word seeks.
 function playbackEditingLocked(){return !!(placement||areaMode||areaBusy||root.querySelector('.pdf-typewriter-editor')||pdfStickyEditing(pdfPane))}
 function editingLocked(){return !!(highlightMode||annotationBusy||playbackEditingLocked())}
 function paintButtons(){if(backToReading.hidden!==!pages.length)backToReading.hidden=!pages.length;paintSaveActions();paintBookmarkButton();returnPosition.disabled=!previousReadingPosition||busy||!visible();for(const id of ['readerHighlightColor']){const b=$r(id);b.disabled=!documentId||busy;const trigger=$r('readerHighlightToggle');if(trigger)trigger.disabled=b.disabled;b.title=documentId?'원문 단어 또는 구간을 선택하세요.':'저장된 문서를 열어 주세요.'}skipControls?.update();const usable=visible()&&!!page()?.text.trim()&&!busy;shadowToggle.disabled=!usable;prevSentence.disabled=nextSentence.disabled=markA.disabled=!usable||pending;markB.disabled=!usable||!abRange;cancelAB.disabled=!abRange;paintSpeechPlaybackButton(play,pending&&playingState==='idle'?'loading':playingState,{play:'재생',resume:'이어서 재생',pause:'일시 정지'});play.disabled=!usable||playbackEditingLocked();stopButton.disabled=!pending&&playingState==='idle';previous.disabled=busy||pageIndex<=0;next.disabled=busy||pageIndex>=pages.length-1;progress.disabled=!visible()||!pages.length||busy||speechPlaybackRunning(playingState)||pending;$r('readerOcr').disabled=busy||(member()&&quota?.document_remaining===0);$r('readerUpload').disabled=busy||savingDrop||(member()&&quota?.document_remaining===0);$r('readerUploadOpen').disabled=$r('readerUpload').disabled;$r('readerUploadOpen').title=busy||savingDrop?'문서를 불러오는 중':$r('readerUpload').disabled?'오늘 문서 업로드 한도에 도달했습니다.':sample?'TXT 파일 열기 · 미리보기에서만 보관':!libraryAvailable()?'파일 열기':'파일 열기 · 계정에 비공개 저장';}
 function paintState(state){
  playingState=state;paintFollow();paintButtons();
  if(state==='playing'||state==='loading')warmNextReaderPage();
  // The first PDF word may have been painted while the next clip was loading.
  if(state==='playing'&&!markingGesture){
   const target=pdfPane.hidden?active:activeOriginal;
   if(target)studyFollowPlayback(target,state,follow,pdfPane.hidden?paper:pdfPane);
  }
 }
 function clearActive(){active?.classList.remove('speech-word-active');active=null;}
 function mark(pos){
  const word=pos==null?null:studyWordAt(words,pos);
  if(!word){clearActive();return}
  const changed=active!==word.span;
  if(changed){clearActive();active=word.span;active.classList.add('speech-word-active')}
  if(changed&&!markingGesture&&pdfPane.hidden)studyFollowPlayback(active,playingState,follow,paper);
 }
 // Each physical page contributes equally to the document progress; split sections
 // share that page's portion by source length. Empty scanned pages still count.
 function rebuildProgress(){
  showFind(false);
  pageListDirty=true;physicalPages=new Map();
  for(const page of pages){
   if(!physicalPages.has(page.page))physicalPages.set(page.page,{sections:[],text:''});
   const physical=physicalPages.get(page.page);physical.sections.push(page);physical.text+=page.text;
  }
  let tail=0;wordCounts=pages.map(p=>({words:(p.text.match(/\S+/g)||[]).length,tail:0}));for(let i=wordCounts.length-1;i>=0;i--){wordCounts[i].tail=tail;tail+=wordCounts[i].words}
  const totals=new Map();for(const p of pages)totals.set(p.page,(totals.get(p.page)||0)+Math.max(1,p.text.length));
  let at=0;progressBounds=pages.map(p=>{const start=at;at+=Math.max(1,p.text.length)/totals.get(p.page)/totals.size;return {start,end:at}});
 }
 function paintPosition(){
  const p=page(),bound=progressBounds[pageIndex],plan=pdfSpeechPlans.get(p),fraction=p?.text.length?(plan?.reordered?(atPageStart?0:plan.spokenAt(position))/Math.max(1,plan.text.length):position/p.text.length):0;
  const value=bound?Math.min(1,bound.start+(bound.end-bound.start)*fraction):0,percent=Math.round(value*100)+'%';
  const slider=String(Math.round(value*1000)),aria='문서 전체 '+percent;
  if(progress.value!==slider)progress.value=slider;
  if(progress.getAttribute('aria-valuetext')!==aria)progress.setAttribute('aria-valuetext',aria);
  const percentNode=$r('readerProgressText');if(percentNode.textContent!==percent)percentNode.textContent=percent;
  const count=wordCounts[pageIndex],minutes=count?Math.ceil((count.tail+count.words*(1-fraction))/(155*Math.max(.1,Number(speed.value)||1))):0;
  const saved=$r('readerSavedPosition'),label=p?'현재 '+p.label+' · '+percent+(minutes?' · 약 '+minutes+'분 남음':''):'';
  if(saved.textContent!==label)saved.textContent=label;
  paintBookmarkButton();
 }
 function seekDocument(value){
  if(!visible()||!progressBounds.length)return;
  const fraction=Math.max(0,Math.min(1,value)),i=progressBounds.findIndex(b=>fraction<b.end-1e-9),index=i<0?pages.length-1:i,bound=progressBounds[index];
  const ratio=(fraction-bound.start)/(bound.end-bound.start);
  if(!seekGesture){const plan=pdfSpeechPlans.get(pages[index]);seekGesture=!!rememberReadingPosition(index,plan?.reordered?plan.sourceAt(Math.floor(plan.text.length*ratio)):pages[index].text.length*ratio)}
  if(index!==pageIndex)go(index,false,false);else stop();
  const plan=pdfSpeechPlans.get(page());
  pendingVisualSeek=!plan&&pdfFile()&&!pdfPane.hidden?{page:page(),ratio,epoch}:null;
  setPosition(plan?.reordered?plan.sourceAt(Math.floor(plan.text.length*ratio)):pages[index].text.length*ratio,true);
  if(!pdfPane.hidden)centerReadingWord(activeOriginal||pdfActive,pdfPane);
 }
 function setPosition(pos,scroll=false){const text=page()?.text||'';if(!text)return;pos=Math.max(0,Math.min(text.length,Math.floor(pos)));const word=studyWordAt(words,pos,true)||words.at(-1);position=pos===text.length||pdfSpeechPlans.get(page())?.reordered?pos:word?.start??0;atPageStart=false;selected?.classList.remove('reader-selected');selected=word?.span||null;selected?.classList.add('reader-selected');paintPosition();paintOriginalMarks();if(scroll&&selected&&pdfPane.hidden)studyScrollTarget(selected,paper);}
 function stop(keepFollow=false){activeSpeechPlan=null;pageBridge=null;if(!keepFollow)follow.resume();else follow.cancelPendingCheck();epoch++;const wasPending=pending;pending=false;if(wasPending||playingState!=='idle'||player?.state!=='idle')player?.stop();clearActive();playingState='idle';paintFollow();paintButtons();}
 function setShadowOpen(open){
  const label=open?'쉐도잉 닫기':'쉐도잉';
  shadowHost.hidden=!open;root.classList.toggle('reader-shadow-open',open);
  shadowToggle.textContent=label;
  studyIcon(shadowToggle,'shadowing',label);
  paintStudyPracticeToggle(shadowToggle,open);
 }
 function closeShadow(restoreDock=false,repaint=true){
  if(shadowHost.hidden)return;
  disposeInlineStudy(shadowHost);shadowHost.replaceChildren();setShadowOpen(false);
  clearPronunciationMarks();
  const before=shadowViewBefore;shadowViewBefore=null;
  if(before){const changed=pdfVisible!==before.original;pdfVisible=before.original;if(repaint){if(changed){paintPdf();resumeOriginalRequests()}if(before.viewport&&before.documentId===documentId&&before.page===page())restoreReaderViewport(before.viewport)}}
  if(restoreDock&&visible())dockReader(controls);
 }
 function openShadow(range=null){
  if(!visible()||busy||!page()?.text.trim())return;
  const text=displayText(page()),scope=range||{start:0,end:text.length},parts=documentShadowRanges(text,scope.start,scope.end);
  if(!parts.length){report('영어 연습 구간이 없습니다.');return}
  showFind(false);closeShadow();stop();shadowViewBefore={original:pdfVisible,documentId,page:page(),viewport:captureReaderViewport()};if(!pdfPane.hidden){pdfVisible=false;paintPdf()}
  window.getSelection()?.removeAllRanges();selectedHighlightRanges=[];pendingUserSelection=false;resetSelectionActions();report('');
  setShadowOpen(true);documentTools.open=false;playerDisclosure.open=false;
  const currentPage=page(),identity=qaIdentity();
  const scopeKey=pageIndex+':'+scope.start+':'+scope.end;
  const progressKey=documentId&&!range?'blissful-shadow-position:'+identity+':'+documentId+':'+scopeKey:null;
  let resume=shadowSession.positions.get(scopeKey);
  if(resume===undefined&&progressKey){try{resume=Number(localStorage.getItem(progressKey))||0}catch{}}
  const panel=openReaderShadowing(shadowHost,fileTitle+' · '+currentPage.label,text,parts,[currentPaper],shadowSession,{
   pageKey:String(pageIndex),resume,
   remember(index){shadowSession.positions.set(scopeKey,index);if(progressKey){try{localStorage.setItem(progressKey,String(index))}catch{}}},
   close(){closeShadow(true);if(shadowToggle.getClientRects().length)shadowToggle.focus({preventScroll:true});else paper.focus({preventScroll:true})},
   feedback:{show:paintPronunciationMarks,locate:locatePronunciationWord,clearMarks:clearPronunciationMarks,save:member()?word=>openVocabularySaveDialog(word,null,readerNotebookOrigin()):null,savePractice:member()?(reference,reason,anchor)=>openScrapSaveDialog(reference,null,readerNotebookOrigin(),{reason,anchor}):null},
   isCurrent:()=>visible()&&page()===currentPage&&identity===qaIdentity()
  });
  activateInlineStudy(panel);panel.querySelector('.shadow-studio-heading button').focus({preventScroll:true});
 }
 setShadowOpen(false);
 shadowToggle.onclick=()=>shadowHost.hidden?openShadow():shadowHost.firstElementChild?.requestClose();
 function appendReaderText(host,p,index){const rendered=displayText(p),frag=document.createDocumentFragment();let at=0;for(const m of rendered.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){frag.append(document.createTextNode(rendered.slice(at,m.index)));const span=make('span','',m[0]);span.dataset.offset=String(m.index);span.dataset.section=String(index);frag.append(span);if(index===pageIndex)words.push({start:m.index,end:m.index+m[0].length,span});at=m.index+m[0].length}frag.append(document.createTextNode(rendered.slice(at)));host.append(frag)}
 function paintPageList(){
  const list=$r('readerPages');
  if(pageListDirty){
   pageListDirty=false;
   pageButtons=pages.map((p,i)=>{const b=button(p.label,'secondary',()=>jumpToPage(i));b.setAttribute('aria-current','false');return b});
   list.replaceChildren(...pageButtons);currentPageButton=null;
  }
  const selectedPage=pageButtons[pageIndex];
  if(currentPageButton!==selectedPage){
   currentPageButton?.setAttribute('aria-current','false');
   selectedPage?.setAttribute('aria-current','true');currentPageButton=selectedPage;
  }
  if(selectedPage&&visible()){
   const a=selectedPage.getBoundingClientRect(),b=list.getBoundingClientRect();
   if(a.top<b.top||a.bottom>b.bottom)list.scrollTop+=a.top-b.top;
   if(a.left<b.left||a.right>b.right)list.scrollLeft+=a.left-b.left;
  }
 }
 const pdfFile=()=>/\.pdf$/i.test(file?.name);
 // Bound the word DOM. Long Word files also exceed the structured preview limit.
 const longTextFile=()=>file&&!pdfFile()&&physicalText(1).length>(/\.docx$/i.test(file.name)?95000:100000);
 function renderPage(preserveScroll=false){pendingVisualSeek=null;clearPdfSelection();closeNotePopover();const scrolled=paper.childElementCount>0,oldScroll=scrolled?paper.scrollTop:0;closeShadow(false,false);selectedHighlightRanges=[];pendingUserSelection=false;resetSelectionActions();clearActive();selected=null;words=[];position=0;atPageStart=true;if(scrolled)paper.scrollTop=0;paper.replaceChildren();const p=page();root.classList.toggle('reader-empty',!pages.length);paintReaderTitle();findToggle.hidden=!pages.length;pageNav.hidden=pages.length<2;pageText.textContent=pages.length?(pageIndex+1)+' / '+pages.length:'문서 없음';$r('readerSourceLabel').textContent=p?(p.label+(p.source==='embedded'?' · PDF 텍스트':p.source==='text'?' · 텍스트':p.text?' · 인식한 텍스트':' · 스캔 이미지')):'';$r('readerOcr').hidden=!(p&&pdfFile()&&!p.text.trim());paintPageList();if(!p||!p.text.trim()){paper.textContent=p?(p.source==='scan'?'선택할 수 있는 텍스트가 없습니다. 페이지 문자 인식(OCR)을 이용해 주세요.':'이 페이지에 읽을 수 있는 텍스트가 없습니다.'):'＋ 추가에서 파일을 열거나 새 글을 작성하세요.';currentPaper=paper;}else if(pdfFile()||longTextFile()){currentPaper=paper;appendReaderText(paper,p,pageIndex);}else{for(const [i,section] of pages.entries()){const block=make('section','reader-text-section');block.dataset.section=String(i);appendReaderText(block,section,i);paper.append(block);if(i===pageIndex)currentPaper=block}paper.scrollTop=preserveScroll?oldScroll:currentPaper.offsetTop;}paintPosition();paintButtons();paintAnnotations();paintReaderNavigation();paintPdf(preserveScroll);paintHits();readerTextAnchors=paper.querySelectorAll('[data-offset]');readerViewport=captureReaderViewport();}
 function go(i,continuous=false,persist=true){if(!visible()||i<0||i>=pages.length)return;stop(continuous);setRepeat(false);clearAB();pageIndex=i;report('');renderPage(continuous);if(persist)void savePosition();}
 function load(input,title,sourceFile=null,saved=null,source=null){closeShadow(false,false);shadowSession={attempts:[],positions:new Map()};lessonSource=source;if(visible())startReaderTimers();void savePosition();stop();resetReaderNavigation();resetOriginalDocument();restoreOriginalScroll=false;documentId=saved?.id||null;lastPosition='';positionRequested='';annotations=[];file=sourceFile;fileTitle=title;pages=splitPages(input);rebuildProgress();pageIndex=0;setAnnotationsOpen(false);resetPdfZoom();clearEntry();if(pages.length)setLibraryOpen(false);syncCompactReader();if(documentId&&pages.length)restorePosition(saved);else renderPage();if(pages.length)markDocumentHistory();report(pages.length?'':'텍스트를 찾을 수 없습니다.');}
 function clear(){closeShadow(false,false);shadowSession={attempts:[],positions:new Map()};lessonSource=null;closeBodyEdit();titleDialog.close();folderDialog.close();closeReaderMenus();if(!pages.length&&!busy&&!entryText.value&&!entryTitle.value&&!entryDialog.open&&playingState==='idle'&&!pending)return;if(!savingDrop)resetFileActivity();importEpoch++;stop();resetReaderNavigation();restoreOriginalScroll=false;documentId=null;lastPosition='';positionRequested='';annotations=[];busy=false;pages=[];rebuildProgress();setAnnotationsOpen(false);resetPdfZoom();file=null;fileTitle='';pageIndex=0;position=0;clearEntry();$r('readerUpload').value='';syncCompactReader();renderPage();report('');}
 // A saved source offset remains stable even when the visual PDF stream is reordered.
 function speechPlan(p){
  const mapped=pdfSpeechPlans.get(p);if(mapped)return mapped;
  const source=p?.text||'',identity={text:source,sourceAt:n=>n,spokenAt:n=>n,reordered:false};
  if(!['embedded','scan','ocr'].includes(p?.source))return identity;
  let plan=fallbackSpeechPlans.get(p);if(!plan){plan=normalizePdfSpeechPlan(identity);fallbackSpeechPlans.set(p,plan)}return plan;
 }
 function autoNextIndex(){return visible()&&!repeatEnabled&&abRange?.end==null&&$r('readerAuto').checked?pageIndex+1:-1}
 function nextSpeechPlan(index){
  const p=pages[index];if(!p?.text.trim())return null;
  if((hasReadingArea(p.page)||!pdfPane.hidden&&pdfFile())&&!pdfSpeechPlans.has(p))return null;
  return speechPlan(p);
 }
 function nextPageText(){
  if(pageBridge)return $r('readerAuto').checked?pageBridge.nextPlan.text.slice(pageBridge.end):null;
  const index=autoNextIndex(),plan=nextSpeechPlan(index);if(!plan)return null;
  const after=nextSpeechPlan(index+1),join=after&&['embedded','ocr','scan'].includes(pages[index]?.source)?pdfPageSentenceBridge(plan.text,after.text):null;
  return join?plan.text+' '+join.prefix:plan.text;
 }
 function switchBridgePage(index,plan,speechBase){
  if(pageIndex!==index){pageIndex=index;renderPage(true)}
  activeSpeechPlan=plan;base=speechBase;
 }
 function bridgeWord(pos){
  if(!pageBridge)return;
  const b=pageBridge;
  if(pos>=b.boundary)switchBridgePage(b.nextIndex,b.nextPlan,-b.boundary);
  else switchBridgePage(b.firstIndex,b.firstPlan,b.firstBase);
 }
 async function begin(continuation=null,quickStart=false){
  if(!visible()||busy||pending||playbackEditingLocked()||!page()?.text.trim())return;
  startReaderTimers();
  if(playingState==='paused'){dockReader(controls);player.resume();return}
  if(!activateInlineStudy(controls))return;
  dockReader(controls);pending=true;const token=epoch,current=page();paintButtons();report('음성 준비 중…');
  try{
   const configured=hasReadingArea(current.page);
   if(configured&&!pdfSpeechPlans.has(current)&&pdfPane.hidden){pdfVisible=true;paintPdf()}
   warmNextReaderPage();
   if(pdfFile()&&!pdfPane.hidden&&pdfActive&&!pdfSpeechPlans.has(current))await queueOriginal(pdfActive,pdfKey);
   if(token!==epoch||!visible()||current!==page())return;
   if(configured&&!pdfSpeechPlans.has(current)){report('읽기 영역을 적용하려면 원본 페이지를 다시 불러와 주세요.');return}
   const plan=speechPlan(current);activeSpeechPlan=plan;
   if(!plan.text.trim()){repeatSpan=null;onReaderComplete();return}
   if(position>=current.text.length){position=0;atPageStart=true}
   base=atPageStart?0:plan.spokenAt(position);
   if(base>=plan.text.length)base=0;
   let end=plan.text.length;repeatSpan=null;if(abRange?.page===current&&abRange.end!=null){const start=plan.spokenAt(abRange.start),last=plan.spokenAt(abRange.end),word=studyWordAt(words,abRange.end,true);const finish=Math.min(plan.text.length,last+Math.max(1,(word?.end??abRange.end+1)-abRange.end));if(finish>start){repeatSpan={start,end:finish};base=start;end=finish;continuation=null}}else if(repeatEnabled){const r=sentenceRange(plan.text,base);repeatSpan=r;base=r.start;end=r.end;continuation=null}
   position=plan.sourceAt(base);atPageStart=false;paintPosition();paintOriginalMarks();
   let spoken=plan.text.slice(base,end);pageBridge=null;
   const nextIndex=autoNextIndex(),nextPlan=nextSpeechPlan(nextIndex);
   if(!repeatSpan&&nextPlan&&['embedded','ocr','scan'].includes(current.source)){
    const join=pdfPageSentenceBridge(spoken,nextPlan.text);
    if(join){
     const joined=spoken+' '+join.prefix;
     // Reuse the exact prepared first clip rather than paying to regenerate a mismatched one.
     if(!continuation||continuation.text===naturalSpeechSlices(joined)[0]?.text){
      pageBridge={firstIndex:pageIndex,firstPlan:plan,firstBase:base,nextIndex,nextPlan,boundary:spoken.length+1,end:join.end};spoken=joined;
     }
    }
   }
   await player.start(spoken,continuation,{quickStart});
  }catch(e){if(token===epoch&&visible())report(e.message)}
  finally{if(token===epoch){pending=false;paintButtons()}}
 }
 function seekLoadedWord(start){
  if(!isStudyPlaybackActive(playingState)||!player?.seekText?.((activeSpeechPlan?.spokenAt(start)??start)-base))return false;
  follow.resume();paintFollow();return true;
 }
 // Word selection is navigation, not a new playback request. Only an already
 // playing session can continue from the selected word, including across pages.
 function moveWordPosition(index,start,{singleWord=false,scroll=false}={}){
  const resume=singleWord&&playingState==='playing';
  rememberReadingPosition(index,start);
  if(singleWord&&abRange?.end!=null){stop();clearAB()}
  const reused=singleWord&&index===pageIndex&&seekLoadedWord(start);
  if(!reused){if(index!==pageIndex)go(index,false,false);else stop()}
  setPosition(start,scroll);
  return resume&&!reused&&abRange?.end!==null;
 }
function canIdleReaderSeek(){return visible()&&!busy&&!pending&&playingState==='idle'&&!playbackEditingLocked()&&!!page()?.text.trim()}
 function readerSeekTarget(seconds,index=pageIndex,start=position){
  if(!seconds||!pages[index])return null;
  // When no audio clock exists, use the same 155 wpm estimate as the Reader's
  // remaining-time display, scaled by the selected speed. Never start speech.
  const direction=Math.sign(seconds);let remaining=Math.max(1,Math.round(Math.abs(seconds)*155/60*Math.max(.1,Number(speed.value)||1)));
  let plan=speechPlan(pages[index]),tokens=[...plan.text.matchAll(/\S+/g)].map(m=>m.index),at=plan.spokenAt(start);
  let word=tokens.findIndex(offset=>offset>=at);if(word<0)word=tokens.length;
  if(direction>0){
   while(word+remaining>=tokens.length&&index+1<pages.length){remaining-=Math.max(0,tokens.length-word);index++;plan=speechPlan(pages[index]);tokens=[...plan.text.matchAll(/\S+/g)].map(m=>m.index);word=0}
  }else{
   while(word-remaining<0&&index>0){remaining-=word+1;index--;plan=speechPlan(pages[index]);tokens=[...plan.text.matchAll(/\S+/g)].map(m=>m.index);word=Math.max(0,tokens.length-1)}
  }
  const destination=Math.max(0,word+direction*remaining),offset=plan.sourceAt(tokens[destination]??plan.text.length);
  return {index,offset};
 }
 function applyReaderSeek({index,offset}){
  // Transport skips are intentional navigation, not accidental document
  // jumps. Keep the previous-position action for explicit source jumps.
  if(index===pageIndex&&offset===position)return;
  if(index!==pageIndex)go(index,false,false);
  setPosition(offset,true);if(!pdfPane.hidden)centerReadingWord(activeOriginal||pdfActive,pdfPane);
  report('');void savePosition();
 }
 function seekIdleReader(seconds){if(canIdleReaderSeek()){const target=readerSeekTarget(seconds);if(target)applyReaderSeek(target)}}
 // A resumed clip starts at the saved word, not the beginning of the document.
 // When its audio clock runs out, map the remaining seek into source coordinates.
 function seekBeforeAudio(seconds,clipOffset=0){
  if(!visible()||seconds>=0||!activeSpeechPlan||repeatSpan||repeatEnabled||abRange?.end!=null)return false;
  const bridge=pageBridge,second=bridge&&clipOffset>=bridge.boundary;
  const index=bridge?(second?bridge.nextIndex:bridge.firstIndex):pageIndex;
  const plan=bridge?(second?bridge.nextPlan:bridge.firstPlan):activeSpeechPlan;
  const start=plan.sourceAt((bridge?(second?-bridge.boundary:bridge.firstBase):base)+clipOffset);
  const target=readerSeekTarget(seconds,index,start);
  if(!target||target.index===index&&target.offset===start)return false;
  const resume=speechPlaybackRunning(playingState);
  stop();applyReaderSeek(target);if(resume)void begin(null,true);
  return true;
 }
  let skipControls=null;const play=speechControlIcon('play','재생',()=>{if(pending&&playingState==='idle'){stop();report('');return}if(speechPlaybackRunning(playingState)){player?.pause();if(pending&&playingState==='paused'){epoch++;pending=false;paintButtons()}void savePosition();return}void begin()}),stopButton=speechControlIcon('stop','정지',()=>{stop();void savePosition();report('재생을 정지했습니다.')});
  play.classList.add('reader-play');$r('readerTransport').append(play,stopButton);
  skipControls=speechSkipControls($r('readerTransport'),()=>player,{idleSeek:seekIdleReader,canIdleSeek:canIdleReaderSeek});
  const transport=$r('readerTransport');transport.setAttribute('role','group');transport.setAttribute('aria-label','재생');const [skipBack,skipForward]=transport.querySelectorAll('.speech-skip');
  // Preserve the owner-approved transport order and existing handlers.
  prevSentence.classList.add('reader-transport-group-start');
  skipBack.before(prevSentence);
  skipForward.after(nextSentence);
  skipControls.update();
 function onReaderWord(pos){if(!visible())return;if(pos==null){clearActive();return;}bridgeWord(pos);selected?.classList.remove('reader-selected');selected=null;atPageStart=false;position=activeSpeechPlan?.sourceAt(base+pos)??base+pos;paintPosition();mark(position);paintOriginalMarks();checkpointPosition()}
 function onReaderComplete(continuation){if(!visible()||playbackEditingLocked())return;
  if(pageBridge){
   const b=pageBridge;if(typeof gardenCredit==='function'&&b.firstBase===0&&b.firstPlan.text.trim())void gardenCredit('listen',b.firstPlan.text,qaIdentity());pageBridge=null;if(pageIndex===b.nextIndex)stop(true);else go(b.nextIndex,true,false);
   position=b.nextPlan.sourceAt(b.end);atPageStart=false;paintPosition();paintOriginalMarks();void savePosition();
   return begin(continuation);
  }if((repeatEnabled||abRange?.end!=null)&&repeatSpan){if(sleepUntil&&Date.now()>=sleepUntil){sleepEnd();return}setPosition(activeSpeechPlan.sourceAt(repeatSpan.start),follow.following);void savePosition();void begin();return}if(typeof gardenCredit==='function'&&base===0&&activeSpeechPlan?.text?.trim())void gardenCredit('listen',activeSpeechPlan.text,qaIdentity());atPageStart=false;position=page()?.text.length||0;paintPosition();if($r('readerAuto').checked&&pageIndex+1<pages.length){go(pageIndex+1,true,false);base=0;position=0;paintPosition();void savePosition();if(page()?.text.trim())return begin(continuation);else report('스캔 페이지입니다. OCR로 문자를 인식한 후 재생해 주세요.')}else{void savePosition();report('재생이 완료되었습니다.');}}
 function createReaderPlayer(){return createSelectableSpeech({synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{const all=window.speechSynthesis?.getVoices()||[];u.voice=all.find(v=>v.voiceURI===voice.value)||null;u.lang=u.voice?.lang||'en-US';u.rate=Number(speed.value);u.volume=Number(volume.value)/100;},onState:paintState,onWord:onReaderWord,onComplete:onReaderComplete,onBackwardBoundary:seekBeforeAudio,allowVoiceSelection:true,allowDeviceFallback:false,nativeReader:true,nativeDeadline:()=>sleepUntil,onSleep:sleepEnd,prefetchAzure:true,nextPageText,onUsage:refreshUsage,wordMode:()=>false,onNoBoundary:()=>{if(visible())report('이 기기 음성은 단어별 하이라이트를 지원하지 않습니다.');},onError:()=>{if(visible())report('음성을 재생하지 못했습니다. 다른 음성을 선택해 주세요.');}},voice,speed,volume,status)}
 function initializeReader(){initialized=true;fillStudyVoices(voice,false,true);player=createReaderPlayer();registerInlineStudy(controls,{suspend(){undockReader(controls);stop();void savePosition()},dispose(){undockReader(controls);stop()}});window.speechSynthesis?.addEventListener('voiceschanged',()=>{if(visible())fillStudyVoices(voice,false,true)});renderPage();}
 function open(resume){if(!allowed())return;syncIdentity();startReaderTimers();offerStudyDock(controls);loadPreferences();if(restoreStudyPlaybackRate(speed))speed.dispatchEvent(new Event('change'));if(!initialized)initializeReader();else{fillStudyVoices(voice,false,true);paintButtons();resumeOriginalRequests();void loadOutline();}refreshUsage();
  // A reload of a saved document reopens that tab's document, not a later one from another device.
  if(!resume&&!pages.length&&member()&&documentHistory()&&!window.studioStudentPreview){
   try{resume=sessionStorage.getItem(sessionStorageKey('reader.'+owner))}catch{}
  }
  if(resume&&libraryAvailable()){void openSaved(resume);return}
  if(!pages.length)setLibraryOpen(true);if(library.open)void refreshLibrary();
 }
 function base64File(f){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=()=>reject(Error('파일을 읽을 수 없습니다.'));r.readAsDataURL(f)})}
 function fileProblem(f){
  if(sample&&!/\.txt$/i.test(f.name))return '샘플에서는 TXT만 열 수 있어요. PDF 도구는 문서함의 A Walk in the Rain에서 사용해 주세요.';
  if(!/\.(pdf|docx|txt)$/i.test(f.name))return 'PDF, DOCX 또는 TXT 파일을 선택해 주세요.';
  // While account details load, let the server check files between 3 and 6 MB.
  const standard=member()&&(sample||local||libraryPro===false);
  const mb=standard?3:6;
  return f.size>mb*1048576?'이 계정은 파일당 최대 '+mb+'MB까지 올릴 수 있어요.':'';
 }
 // List refreshes and playback notices must not hide an upload in progress.
 const fileActivity=make('div');
 fileActivity.id='readerFileActivity';fileActivity.hidden=true;
 fileActivity.setAttribute('role','status');fileActivity.setAttribute('aria-atomic','true');
 fileActivity.dataset.noticeState='info';
 fileActivity.append(make('span'),make('bdi'));root.append(fileActivity);
 let activityVersion=0;
 function resetFileActivity(){
  activityVersion++;fileActivity.hidden=true;
  fileActivity.firstElementChild.textContent=fileActivity.lastElementChild.textContent='';
 }
 function showFileActivity(message,name){
  fileActivity.hidden=false;
  fileActivity.firstElementChild.textContent=message;
  fileActivity.lastElementChild.textContent=name||'';
  return ++activityVersion;
 }
 async function finishFileActivity(version,opened=false){
  // Wait only for the displayed sheet, never for prefetched pages.
  if(version!==activityVersion)return;
  if(opened&&!pdfPane.hidden&&pdfActive){
   fileActivity.firstElementChild.textContent='원본 페이지를 준비하는 중…';
   const sheet=pdfActive;
   await originalTasks.get(sheet);
   const image=sheet.querySelector('img');
   if(image?.decode)await image.decode().catch(()=>{});
  }
  if(version===activityVersion)resetFileActivity();
 }
 function reportUpload(text){
  if(library.open)libraryStatus.textContent=text;
  else report(text);
  if(!text)return;
  const message=library.open?libraryStatus:status,rect=message.getBoundingClientRect();
  if(!rect.height)studioProblem(text);
  else if(rect.top<64||rect.bottom>innerHeight-80)message.scrollIntoView({block:'center'});
 }
 function uploadDocument(data){
  return api(member()?'student/reader/document':'admin/reader/document',data,'POST',{bookingMessage:false});
 }
 async function importFile(f,scanPage=null,{targetPage=null,legacyPage=null,origin=null,materialId='',fromBody=false}={}){if(!visible()||busy||savingDrop||libraryBusy||entryDialog.open&&entrySave.disabled||!f||!studioLearningInteractive())return;
  const problem=fileProblem(f);
  if(problem){reportUpload(problem);return}
  if(scanPage===null&&!leaveBodyEdit())return;
  if(scanPage===null&&hasEntryDraft()&&!confirm('작성 중인 제목과 본문을 지우고 파일을 열까요?'))return;
  closeShadow();stop();
  const token=epoch,task=++importEpoch;
  const activity=showFileActivity(scanPage?'스캔 페이지 문자를 인식하는 중…':'문서를 여는 중…',f.name);
  let opened=false;
  busy=true;paintButtons();reportUpload('');
  try{
   await savePosition();
   if(token!==epoch||!visible())return;
   const data=f.reference&&scanPage===null?null:f instanceof Blob?await base64File(f):(await api('reader/library',{action:'download',id:documentId})).data;
   if(token!==epoch||!visible())return;
   const result=await uploadDocument({
    ...(data===null?{source:f.reference}:{name:f.name,data}),scan_page:scanPage,folder:activeFolder,
    save:libraryAvailable(),...(scanPage===null&&pdfVisible?{layout_page:Number.isInteger(targetPage)?targetPage:0}:{})
   });
   if(token!==epoch||!visible())return;
   if(!Array.isArray(result.pages))throw Error('문서 응답을 확인할 수 없습니다.');
   if(scanPage!==null){
    const scanned=result.pages[0];
    if(!scanned?.text?.trim()){report('텍스트가 인식되지 않았습니다. 더 선명한 파일을 사용하거나 새 글 작성에서 내용을 입력하세요.');return}
    const index=pageIndex;resetPreviousPosition();pages.splice(index,1,...splitPages([scanned]));
    rebuildProgress();resetOriginalDocument();renderPage();report('문자 인식 완료. 재생 전에 텍스트를 확인해 주세요.');
    return;
   }
   rememberUpload(result);
   const source=origin||(materialId?notebookOrigin('material',materialId):null);
   openingLayout=result.layout?{id:result.id,layout:result.layout}:null;
   load(result.pages,result.name||f.name,f,result,source&&{...source,fromBody});
   opened=true;
   const showPage=number=>{const index=Number.isInteger(number)?pages.findIndex(p=>p.page===number):-1;if(index>=0&&index!==pageIndex)jumpToPage(index)};
   if(Number.isInteger(targetPage))showPage(targetPage);
   else if(!result.position_page&&!result.position_offset){
    // An older saved page may still be loading. Never move a reader who has already started.
    if(legacyPage instanceof Promise)void legacyPage.then(number=>{if(task===importEpoch&&visible()&&documentId===result.id&&!pageIndex&&!position)showPage(number)});
    else showPage(legacyPage);
   }
   if(documentId){
    report(sample?'샘플 문서함에 임시 저장했어요.':libraryAvailable()?'내 문서함에 비공개로 저장되었습니다.':'');
    if(library.open){setLibraryOpen(false);void refreshLibrary()}
   }
  }catch(e){
   if(task===importEpoch&&visible()&&(token===epoch||opened))reportUpload(e.message);
  }finally{
   void finishFileActivity(activity,opened);
   if(task===importEpoch){busy=false;if(visible()){paintButtons();refreshUsage()}}
  }
 }
 const uploadInput=$r('readerUpload');
 if(sample)uploadInput.accept='.txt,text/plain';
 const canOpenReaderFile=()=>visible()&&!busy&&!libraryBusy&&!pdfStickyEditing(pdfPane)&&!uploadInput.disabled;
 $r('readerUploadOpen').onclick=()=>{closeAddMenu(true);if(canOpenReaderFile()){uploadInput.value='';uploadInput.click()}};
 uploadInput.onchange=e=>{const files=Array.from(e.target.files||[]);e.target.value='';if(!files.length||!canOpenReaderFile())return;if(files.length>1)void saveDroppedFiles(files);else void importFile(files[0])};
 // Only local file drags are handled here; text selection and annotation gestures are unchanged.
 let fileDragDepth=0;
 const hasDraggedFiles=event=>Array.from(event.dataTransfer?.types||[]).includes('Files')||!!event.dataTransfer?.files?.length;
 function resetReaderFileDrop(){fileDragDepth=0;root.classList.remove('reader-file-drop-active')}
 root.addEventListener('dragenter',event=>{if(!visible()||!hasDraggedFiles(event))return;event.preventDefault();fileDragDepth++;root.classList.toggle('reader-file-drop-active',canOpenReaderFile())});
 root.addEventListener('dragover',event=>{if(!visible()||!hasDraggedFiles(event))return;event.preventDefault();const allowed=canOpenReaderFile();event.dataTransfer.dropEffect=allowed?'copy':'none';root.classList.toggle('reader-file-drop-active',allowed)});
 root.addEventListener('dragleave',()=>{if(fileDragDepth>0&&--fileDragDepth===0)resetReaderFileDrop()});
 root.addEventListener('drop',event=>{
  if(!visible()||!hasDraggedFiles(event))return;
  event.preventDefault();resetReaderFileDrop();
  if(!canOpenReaderFile()){if(uploadInput.disabled&&!busy&&!libraryBusy&&!savingDrop)report('오늘 문서 업로드 한도에 도달했습니다.');return}
  void saveDroppedFiles([...event.dataTransfer.files]);
 });
 // Dropped files are only stored. The open document, playback and an unsaved draft stay as they are.
 let savingDrop=false;
 async function saveDroppedFiles(files){
  if(savingDrop){report('앞서 놓은 문서를 저장하고 있어요. 끝난 뒤 다시 놓아 주세요.');return}
  if(!files.length){report('PDF, DOCX 또는 TXT 파일을 선택해 주세요.');return}
  if(!libraryAvailable()){report('로그인 후 문서함에 저장할 수 있어요.');return}
  const identity=qaIdentity(),folder=activeFolder,failed=[];
  const current=()=>identity===qaIdentity();
  let saved=0,blocked='',activity;
  savingDrop=true;paintButtons();
  if(library.open)libraryStatus.textContent='';
  try{
   for(const [index,f] of files.entries()){
    if(!current())return;
    if(blocked){failed.push([f.name,blocked]);continue}
    const problem=fileProblem(f);
    if(problem){failed.push([f.name,problem]);continue}
    if(visible())activity=showFileActivity('문서를 저장하는 중…'+(files.length>1?' '+(index+1)+'/'+files.length:''),f.name);
    try{
     const data=await base64File(f);
     if(!current())return;
     await uploadDocument({name:f.name,data,scan_page:null,folder,save:true,save_only:true});
     saved++;
    }catch(e){
     failed.push([f.name,e.message]);
     // A full library, a usage limit or a lost sign-in stops every remaining file too.
     if([401,403,409,429].includes(e.httpStatus))blocked=e.message;
    }
   }
   if(saved&&current()&&visible()){
    activity=showFileActivity('문서함을 업데이트하는 중…');
    await refreshLibrary();void refreshUsage();
   }
  }finally{
   void finishFileActivity(activity);
   if(current()){savingDrop=false;if(visible())paintButtons()}
  }
  if(!current()||!visible())return;
  const done=saved?(files.length>1?'문서 '+saved+'개를 ':'문서를 ')+(folder?'“'+folder+'” 폴더에':'문서함에')+' 저장했어요.':'';
  if(!failed.length){studioToast(done);return}
  const names=failed.slice(0,3).map(([name])=>name).join(', ')+(failed.length>3?' 외 '+(failed.length-3)+'개':'');
  studioProblem((done?done+' ':'')+'저장하지 못한 문서: '+names+' · '+[...new Set(failed.map(([,reason])=>reason))].join(' '));
 }
 const entryDialog=$r('readerEntryDialog'),entryTitle=$r('readerEntryTitle'),entryText=$r('readerText');
 const entrySave=$r('readerEntrySave'),entryRead=$r('readerLoadText'),entryClose=$r('readerEntryClose');
 const entryError=$r('readerEntryError'),entryFolder=$r('readerEntryFolder'),titleButton=$r('readerEditTitle');
 let entrySession=0;
 const bodyDialog=$r('readerBodyDialog'),bodyText=$r('readerBodyText'),bodyError=$r('readerBodyError');
 const bodySave=$r('readerBodySave'),bodyCancel=$r('readerBodyCancel');
 let bodyEdit=null;
 const titleDialog=$r('readerTitleDialog'),titleInput=$r('readerTitleInput'),titleForm=titleDialog.querySelector('form');
 const titleError=$r('readerTitleError'),titleSubmit=titleForm.querySelector('[type=submit]'),titleCancel=titleForm.querySelector('[type=button]');
 function hasEntryDraft(){return !!(entryText.value.trim()||entryTitle.value.trim())}
 function clearEntry(){
  entrySession++;entryDialog.close();entryTitle.value=entryText.value=entryFolder.textContent='';
  entryError.hidden=true;entryError.textContent='';setEntryPending(false);
 }
 function paintReaderTitle(){
  const label=fileTitle||'새 문서';
  $r('readerTitle').textContent=label;
  titleButton.title=pages.length?label+' · 제목 변경':label;
  titleButton.setAttribute('aria-label',titleButton.title);
 }
 // Only text documents: their body is all there is, so it can be changed in place.
 const isTextDocument=r=>/\.txt$/i.test(r.filename||'');
 const bodyDirty=()=>!!bodyEdit&&bodyText.value!==bodyEdit.shown;
 function closeBodyEdit(){bodyEdit=null;bodyDialog.close();bodyText.value='';bodyMessage('')}
 function leaveBodyEdit(){
  if(bodyEdit&&bodySave.disabled)return false;
  if(bodyDirty()&&!confirm('수정한 본문을 저장하지 않고 닫을까요?'))return false;
  if(bodyEdit)closeBodyEdit();
  return true;
 }
 function cancelBodyEdit(){
  const id=bodyEdit?.id;
  if(leaveBodyEdit())libraryItem(id)?.querySelector('summary')?.focus({preventScroll:true});
 }
 function bodyMessage(message){bodyError.textContent=message;bodyError.hidden=!message}
 function setBodyPending(pending){
  bodyText.readOnly=bodySave.disabled=bodyCancel.disabled=pending;
  bodySave.textContent=pending?'저장 중…':'저장';bodyDialog.setAttribute('aria-busy',String(pending));
 }
 bodyText.oninput=()=>bodyMessage('');
 bodyCancel.onclick=cancelBodyEdit;
 bodyDialog.oncancel=e=>{e.preventDefault();cancelBodyEdit()};
 async function editReaderBody(r){
  if(!visible()||busy||libraryBusy||manualSaveBusy||!leaveBodyEdit())return;
  const identity=qaIdentity(),token=++libraryActionEpoch;libraryBusy=true;
  try{
   // A download reads the text without counting as opening the document.
   const saved=await api('reader/library',{action:'download',id:r.id});
   if(identity!==qaIdentity()||!visible()||!library.open||token!==libraryActionEpoch)return;
   bodyEdit={id:r.id,previous:saved.pages[0].text};
   bodyText.value=bodyEdit.previous;bodyEdit.shown=bodyText.value;  // The field normalizes line endings.
   $r('readerBodyName').textContent=r.name;bodyMessage('');setBodyPending(false);
   // Outside the list, so a search or refresh never discards the edit.
   entryDialog.close();openInlineForm(bodyDialog,library,{before:true});
   bodyText.focus({preventScroll:true});bodyText.setSelectionRange(0,0);bodyText.scrollTop=0;
  }catch(e){if(identity===qaIdentity()&&visible())libraryStatus.textContent=e.message}
  finally{if(token===libraryActionEpoch)libraryBusy=false}
 }
 bodySave.onclick=async()=>{
  const edit=bodyEdit,text=bodyText.value;
  if(!edit||bodySave.disabled)return;
  if(!text.trim()){bodyMessage('본문을 입력해 주세요.');bodyText.focus();return}
  if(!bodyDirty()){cancelBodyEdit();return}
  const identity=qaIdentity(),current=()=>bodyEdit===edit&&identity===qaIdentity();
  bodyMessage('');setBodyPending(true);
  const save=drop_marks=>api('reader/library',{action:'edit_text',id:edit.id,text,previous:edit.previous,drop_marks});
  try{
   let result=await save(false);
   if(!current())return;
   if(result.lost){
    if(!confirm('바뀐 문장에 있던 하이라이트와 메모 '+result.lost+'개가 지워져요. 저장할까요?'))return;
    result=await save(true);
    if(!current())return;
   }
   if(!result.ok)throw Error('저장하지 못했어요. 다시 시도해 주세요.');
   closeBodyEdit();libraryThumbCache.delete(edit.id);
   if(documentId===edit.id)clear();
   studioToast('본문을 저장했어요.');
   await refreshLibrary();
   if(identity===qaIdentity()&&visible())libraryItem(edit.id)?.querySelector('summary')?.focus({preventScroll:true});
  }catch(e){if(current())bodyMessage(e.message||'저장하지 못했어요. 다시 시도해 주세요.')}
  finally{if(current())setBodyPending(false)}
 };
 titleButton.onclick=()=>editReaderTitle({id:documentId,name:fileTitle});
 titleCancel.onclick=()=>titleDialog.close();
 titleInput.oninput=()=>{titleError.hidden=true};
 titleDialog.oncancel=event=>{if(titleSubmit.disabled)event.preventDefault()};
 titleDialog.onclose=()=>{if(titleDialog.open)return;titleInput.value='';titleForm.onsubmit=null;titleError.textContent=''};
 function editReaderTitle({id,name}){
  if(!visible()||busy||libraryBusy||manualSaveBusy||titleDialog.open)return;
  const identity=qaIdentity(),generation=editGeneration;
  const current=()=>titleDialog.open&&identity===qaIdentity()&&generation===editGeneration&&visible();
  function pendingTitle(pending){titleInput.readOnly=titleSubmit.disabled=titleCancel.disabled=pending}
  titleInput.value=name;titleSubmit.textContent=id?'저장':'적용';
  titleError.hidden=true;pendingTitle(false);
  titleForm.onsubmit=async event=>{
   event.preventDefault();
   if(!current()||titleSubmit.disabled)return;
   const value=titleInput.value.trim();
   if(!value){titleError.textContent='제목을 입력해 주세요.';titleError.hidden=false;titleInput.focus();return}
   if(name===value){titleDialog.close();return}
   pendingTitle(true);titleError.hidden=true;
   try{
    if(id)await api('reader/library',{action:'rename',id,name:value});
    if(!current())return;
    if(id===documentId){fileTitle=value;paintReaderTitle()}
    titleDialog.close();
    const row=id&&libraryRows.find(r=>r.id===id);
    if(row){
     row.name=value;
     if(library.open){
      paintLibrary();
      const selected=[...libraryList.children].find(el=>el.dataset.libraryId===id);
      (selected?.querySelector('summary')||$r('readerLibrarySearch')).focus({preventScroll:true});
     }
    }
   }catch(e){
    if(current()){pendingTitle(false);titleError.textContent=e.message;titleError.hidden=false;titleInput.focus()}
   }
  };
  openInlineForm(titleDialog,libraryItem(id)||titleButton);titleInput.select();
 }
 function setEntryPending(pending){
  entryText.readOnly=entryTitle.readOnly=entrySave.disabled=entryRead.disabled=entryClose.disabled=pending;
  entrySave.textContent=pending?'저장 중…':'저장 후 열기';
  entryDialog.setAttribute('aria-busy',String(pending));
 }
 function entryMessage(message){
  entryError.textContent=message;entryError.hidden=!message;
 }
 function suggestedEntryTitle(text){
  const line=Array.from(text.trimStart().split('\n',1)[0].trim());
  return line.length>40?line.slice(0,40).join('').trimEnd()+'…':line.join('');
 }
 $r('readerEntryOpen').onclick=()=>{
  closeAddMenu(true);
  if(!visible()||entryDialog.open)return;
  if(busy||libraryBusy||manualSaveBusy||annotationBusy||areaBusy||pendingEdit){
   report('진행 중인 작업을 마친 뒤 다시 시도해 주세요.');return;
  }
  if(!leaveBodyEdit())return;
  entrySession++;entryMessage('');setEntryPending(false);
  entrySave.hidden=!libraryAvailable();
  entryRead.textContent=entrySave.hidden?'열기':'저장 없이 열기';
  entryFolder.hidden=!activeFolder;entryFolder.textContent=activeFolder;
  openInlineForm(entryDialog,library,{before:true});entryText.focus({preventScroll:true});
 };
 entryClose.onclick=()=>entryDialog.close();
 entryDialog.oncancel=e=>{if(entrySave.disabled)e.preventDefault()};
 entryTitle.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();entryText.focus()}};
 entryText.oninput=entryTitle.oninput=()=>entryMessage('');
 async function openEntry(save){
  if(!visible()||!entryDialog.open||entryRead.disabled||busy||manualSaveBusy)return;
  if(save&&(!libraryAvailable()))return;
  const text=entryText.value;
  if(!text.trim()){entryMessage('본문을 입력해 주세요.');entryText.focus();return}
  if(libraryAvailable()&&!documentId&&pages.length&&!confirm('읽고 있는 글이 아직 저장되지 않았습니다. 새 글을 열까요?'))return;
  const title=entryTitle.value.trim()||suggestedEntryTitle(text);
  if(!save){load([{page:1,text,source:'text'}],title);return}
  const session=entrySession,identity=qaIdentity(),generation=editGeneration;
  const current=()=>entryDialog.open&&session===entrySession&&visible()&&identity===qaIdentity()&&generation===editGeneration;
  entryMessage('');setEntryPending(true);
  try{
   const saved=await uploadReaderText(text,title,activeFolder,current);
   if(!saved||!current())return;
   const {sourceFile,result}=saved;
   rememberUpload(result);
   load(result.pages,result.name||title,sourceFile,result);
   report(result.name&&result.name!==title?'같은 본문이 있어 기존 문서를 열었어요.':'내 문서함에 저장했습니다.');
  }catch(error){if(current())entryMessage(error.message||'저장하지 못했어요. 다시 시도해 주세요.')}
  finally{if(current())setEntryPending(false)}
 }
 entryRead.onclick=()=>void openEntry(false);
 entrySave.onclick=()=>void openEntry(true);

 $r('readerOcr').onclick=()=>{if(file&&page())importFile(file,page().page)};
 // A click selects a word; only an active playback session follows it.
 // A drag or touch-scroll must not start audio.
 bindWordGesture(paper,'span[data-offset]',target=>{
  const index=Number(target.dataset.section),start=Number(target.dataset.offset),text=target.textContent;
  const resume=moveWordPosition(index,start,{singleWord:true,scroll:true});
  pendingUserSelection=false;showSelectedRange(text,start,start+text.length);void savePosition();if(resume)void begin(null,true);
 },readTextSelection);
 progress.addEventListener('input',()=>seekDocument(Number(progress.value)/1000));
 progress.addEventListener('change',()=>{seekGesture=false;void savePosition()});
 for(const event of ['pointercancel','blur'])progress.addEventListener(event,()=>{seekGesture=false});
 $r('readerAuto').addEventListener('change',()=>{
  savePreferences();
  if(!$r('readerAuto').checked){
   player?.cancelPagePrefetch?.();
   // The prepared utterance may already contain the start of the next page.
   if(pageBridge){const resume=playingState==='playing';stop();if(resume)void begin()}
  }else warmNextReaderPage();
 });
 speed.addEventListener('change',()=>{speedField.refresh();$r('readerSpeedLabel').textContent=Number(speed.value).toFixed(2).replace(/0+$/,'').replace(/\.$/,'')+'×';paintPosition()});
 speed.addEventListener('input',()=>speed.dispatchEvent(new Event('change')));
 volume.addEventListener('input',()=>{volumeField.refresh();$r('readerVolumeLabel').textContent=volume.value+'%'});
 $r('readerFont').onchange=applyPreferences;
 function restorePosition(r){
  if(!pages.length)return;
  pageIndex=Math.max(0,Math.min(pages.length-1,Number(r.position_page)||0));
  let offset=Math.max(0,Math.min(page().text.length,Number(r.position_offset)||0));
  if(offset>0&&offset===page().text.length&&pageIndex<pages.length-1){pageIndex++;offset=0}
  restoreOriginalScroll=!!documentId;annotations=r.annotations||[];readingAreas=r.reading_areas||{};pageNotes=r.page_notes||[];editRich=r.edit_rich||'';bookmarks=r.bookmarks||[];documentExpires=r.expires??null;renderPage();
  if(offset>0)setPosition(offset,true);
  else{position=0;atPageStart=true;paintPosition();paintOriginalMarks()}
  if(selected&&!paper.classList.contains('reader-original-alternative'))centerReadingWord(selected,paper);
  lastPosition=documentId+':'+pageIndex+':'+Math.floor(position);positionRequested=lastPosition;positionSaveAt=Date.now();
 }
 function fileFromSaved(r){const raw=atob(r.data);return new File([Uint8Array.from(raw,c=>c.charCodeAt(0))],r.filename);}
 // Store the current UTF-16 reading location on the server, not the browser.
 function savePosition(verify=false){
  if(!documentId||!visible()||!libraryAvailable())return Promise.resolve(false);
  const plan=pdfSpeechPlans.get(page());
  // A zero stored offset means the beginning of the page, not a relocated list marker.
  // Save inside a multi-character zero-offset marker when that marker was actually read.
  const first=originalWords.get(page()?.page)?.[0];
  const markerOffset=plan?.reordered&&!atPageStart&&position===0&&plan.spokenAt(0)>0&&first?.textContent.length>1?1:position;
  const id=documentId,identity=qaIdentity(),index=pageIndex,offset=Math.floor(markerOffset),value=id+':'+index+':'+offset;
  if(value===positionRequested)return verify?positionQueue.then(()=>lastPosition===value):positionQueue;
  positionRequested=value;
  positionQueue=positionQueue.then(async()=>{
   if(identity!==qaIdentity()||value===lastPosition)return;
   try{
    await api('reader/library',{action:'position',id,page:index,offset},undefined,{keepalive:true});
    if(qaIdentity()!==identity)return;
    const row=libraryRows.find(r=>r.id===id);
    if(row){row.progress=Number(progress.value)/1000;row.position_page=index;row.position_offset=offset;row.accessed=Date.now()/1000}
    if(documentId===id)lastPosition=value;
   }catch{if(identity===qaIdentity()&&positionRequested===value)positionRequested=''}
  });
  return verify?positionQueue.then(()=>lastPosition===value):positionQueue;
 }
 function checkpointPosition(){if(documentId&&Date.now()-positionSaveAt>=15000){positionSaveAt=Date.now();void savePosition()}}
 document.addEventListener('visibilitychange',()=>{if(document.hidden)void savePosition()});
 window.addEventListener('pagehide',()=>void savePosition());
 let libraryPro=null;
 function syncLibraryControls(){
  const open=library.open&&!library.hidden,privateLibrary=open&&libraryAvailable();
  $r('readerLibraryOpen').hidden=open;addMenu.hidden=!open;
  $r('readerLibraryOpen').setAttribute('aria-expanded',String(open));placeLibraryTools();
  $r('readerInfoMenu').hidden=$r('readerFolderNew').hidden=!privateLibrary;
  $r('readerLibraryPolicy').textContent=sample?'샘플 문서와 메모는 미리보기를 닫으면 사라져요.':privateLibrary?(member()&&!libraryPro?'마지막으로 연 날부터 90일간':'기간 제한 없이')+' 비공개 보관':'';
 }
 function setLibraryOpen(open){
  if(open&&!searchTools.hidden)showFind(false);
  if(open)resetSelectionActions();else closeReaderMenus();
  library.hidden=!open;library.open=open;syncLibraryControls();
 }
 async function refreshLibrary(){
  if(!libraryAvailable()){libraryStatus.textContent=window.studioStudentPreview?'학생의 개인 문서는 미리보기에 표시되지 않아요.':'로그인 후 실제 웹사이트에서 이용할 수 있습니다.';return}
  const token=++libraryEpoch,identity=qaIdentity(),loading='문서를 불러오는 중…';libraryStatus.textContent=loading;
  try{
   const r=await api('reader/library');if(token!==libraryEpoch||identity!==qaIdentity()||!visible())return;
   if(typeof r.pro==='boolean')libraryPro=r.pro;syncLibraryControls();libraryFolders=r.folders||[];libraryRows=r.items;$r('readerLibraryUsage').textContent=r.items.length+'/'+r.limit+'개 · '+(r.items.reduce((n,x)=>n+x.size,0)/1048576).toFixed(1)+' MB';
   const expiry=$r('readerLibraryExpiry');expiry.hidden=!r.expiring?.length;expiry.textContent=r.expiring?.length?'곧 만료되는 문서 '+r.expiring.length+'개 · 문서를 열면 90일 더 보관돼요.':'';
   if(libraryStatus.textContent===loading)libraryStatus.textContent='';
   paintLibrary();
  }catch(e){if(token===libraryEpoch&&identity===qaIdentity()&&visible())libraryStatus.textContent=e.message}
 }
 async function libraryAction(action,r,extra={}){
  if(!visible()||busy||libraryBusy)return;
  if(action==='open'&&(savingDrop||!leaveBodyEdit()))return;
  if(action==='open'&&hasEntryDraft()&&!confirm('작성 중인 제목과 본문을 지우고 문서를 열까요?'))return;
  const identity=qaIdentity(),token=++libraryActionEpoch;libraryBusy=true;
  const activity=action==='open'?showFileActivity('문서를 여는 중…',r.name||r.filename):null;
  let openEpoch=epoch,opened=false;
  try{
   if(action==='open'){closeShadow();stop();openEpoch=epoch;await savePosition();if(identity!==qaIdentity()||!visible()||epoch!==openEpoch)return;}
   const result=await api('reader/library',{action,id:r.id,...(action==='open'?{metadata_only:true,...(pdfVisible?{layout_page:0}:{})}:{}),...extra});
   if(identity!==qaIdentity()||!visible()||token!==libraryActionEpoch)return;
   if(action==='open'){
    if(epoch!==openEpoch)return;libraryReturnId=r.id;
    openingLayout=result.layout?{id:r.id,layout:result.layout}:null;
    load(result.pages,result.name,{name:result.filename,size:r.size||0},{...result,id:r.id});
    opened=true;setLibraryOpen(false);report(page()?.text.trim()?'':'읽을 텍스트가 없는 페이지입니다.');
    play.focus({preventScroll:true});root.querySelector('.reader-workspace').scrollIntoView({block:'nearest'});
   }else{
    if(action==='delete'){libraryThumbCache.delete(r.id);if(!window.studioStudentPreview)window.StudioNativeBridge?.removeOffline?.(r.id);if(documentId===r.id)clear();}
    await refreshLibrary();
   }
   return true;
  }catch(e){if(identity===qaIdentity()&&visible()){libraryStatus.textContent=e.message;if(!library.open)report(e.message)}}
  finally{if(activity)void finishFileActivity(activity,opened);if(token===libraryActionEpoch)libraryBusy=false}
 }
 function formatLibraryDate(t){
  const day=time=>new Date(time).toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'}),date=day(t*1000),now=Date.now();
  if(date===day(now))return '오늘';
  if(date===day(now-86400000))return '어제';
  const [year,month,date_]=date.split('-').map(Number);
  return (date.slice(0,4)===day(now).slice(0,4)?'':year+'년 ')+month+'월 '+date_+'일';
 }
 // A started document never reads as 0%.
 function libraryProgress(r){
  return (r.position_page>0||r.position_offset>0)&&Number.isFinite(r.progress)?Math.max(1,Math.round(r.progress*100))+'%':'';
 }
 const folderBar=$r('readerFolders'),folderDialog=$r('readerFolderDialog'),folderForm=folderDialog.querySelector('form');
 const libraryFileType=$r('readerLibraryType'),destination=$r('readerDestination'),folderName=$r('readerFolderName'),folderTags=$r('readerFolderTags');
 const folderCancel=folderForm.querySelector('.secondary'),folderSave=folderForm.querySelector('.primary');
 const folderError=folderForm.querySelector('p');
 let activeFolder='',libraryFolders=[];
 libraryFileType.onchange=paintLibrary;
 function rememberUpload(result){
  if(!result.id)return;
  libraryReturnId=result.id;
  // Duplicate content keeps its original folder. Reveal it on the next library visit.
  if(activeFolder&&result.folder!==activeFolder)activeFolder=result.folder||'';
 }
 function resetLibraryFolders(){
  activeFolder='';folderTrail=[''];folderTrailAt=0;libraryFolders=[];clearPicked();continueReading.hidden=true;paintFolders();syncFilterState();folderDialog.close();
  destination.replaceChildren();folderForm.reset();
 }
 function folderNames(){
  return [...new Set([...libraryFolders,...libraryRows.map(r=>r.folder)].filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ko',{numeric:true}));
 }
 const folderShelf=folderBar.querySelector('.reader-folder-shelf'),folderBack=folderBar.querySelector('.reader-folder-back');
 $r('readerFolderNew').onclick=()=>{closeAddMenu(true);folderEditor('create')};
 // Every folder carries its own menu, so it can be renamed or deleted without opening it.
 function folderMenu(name){
  const menu=make('details','reader-dropdown reader-folder-menu'),actions=make('div','reader-add-actions');
  menu.append(studioMoreControl(make('summary'),name+' 폴더 관리','폴더 관리'),actions);
  const close=bindStudioDropdown(menu,actions),rename=button('이름 변경','secondary',()=>{close(true);folderEditor('rename',[],name)});
  rename.insertAdjacentHTML('afterbegin','<svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="m5 15 12-12 4 4-12 12-5 1zM14 6l4 4"/></svg>');
  actions.append(rename,button('폴더 삭제','danger',async()=>{
   close(true);
   if(!confirm('“'+name+'” 폴더를 삭제할까요? 문서는 문서함에 그대로 남아요.'))return;
   if(await libraryAction('delete_folder',{},{folder:name}))studioToast('“'+name+'” 폴더를 삭제했어요.');
  }));
  return menu;
 }
 function closeFolder(name){
  activeFolder='';paintLibrary();
  if(name)[...folderShelf.querySelectorAll('.reader-folder')].find(el=>el.title===name)?.focus({preventScroll:true});
 }
 // Back and forward step through the folders just visited, skipping any that no longer exist.
 let folderTrail=[''],folderTrailAt=0;
 function trailStep(step){
  for(let i=folderTrailAt+step;i>=0&&i<folderTrail.length;i+=step)if(folderTrail[i]!==activeFolder&&(!folderTrail[i]||folderNames().includes(folderTrail[i])))return i;
  return -1;
 }
 function paintTrail(){
  if(folderTrail[folderTrailAt]!==activeFolder){folderTrail.splice(++folderTrailAt,Infinity,activeFolder)}
  $r('readerHistoryBack').disabled=trailStep(-1)<0;$r('readerHistoryForward').disabled=trailStep(1)<0;
 }
 function followTrail(step,pressed,other){
  const at=trailStep(step);if(at<0)return;
  folderTrailAt=at;activeFolder=folderTrail[at];paintLibrary();
  if(pressed.disabled)other.focus({preventScroll:true});
 }
 const trailBack=$r('readerHistoryBack'),trailForward=$r('readerHistoryForward');
 trailBack.onclick=()=>followTrail(-1,trailBack,trailForward);trailForward.onclick=()=>followTrail(1,trailForward,trailBack);
 // Inside a folder the title leads back out; outside it folds the library as before.
 library.querySelector('summary').addEventListener('click',event=>{if(activeFolder){event.preventDefault();closeFolder()}});
 // Moving keeps tags. Several documents move together or not at all.
 const documentDragType='application/x-studio-document';
 let draggedDocuments=[];
 function moveRequest(docs,target,create=false){
  return {action:'move_documents',create_folder:create,items:docs.map(doc=>({id:doc.id,folder:target(doc),previous_folder:doc.folder||''}))};
 }
 function movedToast(docs,folder){
  const undo=button('되돌리기','',()=>{undo.disabled=true;void moveDocuments(docs,doc=>doc.folder||'',folder)}),count=docs.length>1?'문서 '+docs.length+'개를 ':'';
  studioToast(count+(folder?'“'+folder+'” 폴더로 옮겼어요.':'폴더에서 꺼냈어요.'),undo);
 }
 // With undoFrom, return each document to its own folder, including one that disappeared with its last document.
 async function moveDocuments(docs,target,undoFrom=null){
  const undone=undoFrom!==null,identity=qaIdentity();
  const {action,...request}=moveRequest(docs,target,undone);
  if(undone)for(const item of request.items)item.previous_folder=undoFrom;
  const moved=await libraryAction(action,{},request);
  if(!moved||identity!==qaIdentity()||!visible())return;
  if(undone)studioToast('원래 위치로 되돌렸어요.');else movedToast(docs,target(docs[0]));
 }

 // Ctrl/Shift-click, a long press, or 문서 관리 → 여러 개 선택 picks documents. Then a plain press picks more.
 const pickedDocuments=new Set(),selectionBar=$r('readerSelectionBar');
 const [selectionCount,selectionMove,selectionCancel]=selectionBar.children;
 let pickAnchor='';
 function pickedRows(){return libraryRows.filter(r=>pickedDocuments.has(r.id))}
 function paintSelection(){
  const shown=[...libraryList.children].filter(el=>el.dataset.libraryId),ids=new Set(shown.map(el=>el.dataset.libraryId));
  for(const id of [...pickedDocuments])if(!ids.has(id))pickedDocuments.delete(id);
  for(const row of shown){
   const picked=pickedDocuments.has(row.dataset.libraryId),name=row.querySelector('.reader-library-document');
   row.classList.toggle('reader-library-picked',picked);
   if(pickedDocuments.size)name.setAttribute('aria-pressed',String(picked));else name.removeAttribute('aria-pressed');
  }
  selectionBar.hidden=!pickedDocuments.size;selectionCount.textContent=pickedDocuments.size?pickedDocuments.size+'개 선택':'';
 }
 function clearPicked(){pickedDocuments.clear();pickAnchor='';paintSelection()}
 function pickDocument(id,range=false){
  const ids=[...libraryList.children].map(el=>el.dataset.libraryId).filter(Boolean),from=ids.indexOf(pickAnchor),to=ids.indexOf(id);
  if(range&&from>=0)for(const each of ids.slice(Math.min(from,to),Math.max(from,to)+1))pickedDocuments.add(each);
  else{if(!pickedDocuments.delete(id))pickedDocuments.add(id);pickAnchor=id}
  paintSelection();
 }
 selectionMove.onclick=()=>folderEditor('move',pickedRows());
 selectionCancel.onclick=()=>{const row=libraryItem(pickAnchor);clearPicked();row?.querySelector('.reader-library-document').focus({preventScroll:true})};
 library.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||event.isComposing||event.defaultPrevented||!pickedDocuments.size||folderDialog.open)return;
  event.preventDefault();selectionCancel.onclick();
 });
 function bindDocument(el,doc){
  let timer=0,held=false,moved=false,touch=false,x=0,y=0;
  const cancel=()=>clearTimeout(timer);
  // A mouse drags; on touch the same hold selects, so scrolling and selecting never start a drag.
  el.addEventListener('pointerdown',event=>{
   cancel();held=moved=false;touch=event.pointerType==='touch';el.draggable=!touch;x=event.clientX;y=event.clientY;
   if(touch&&event.isPrimary)timer=setTimeout(()=>{held=true;pickDocument(doc.id)},450);
  });
  el.addEventListener('pointermove',event=>{if(Math.hypot(event.clientX-x,event.clientY-y)>10){cancel();if(event.buttons)moved=true}});
  for(const type of ['pointerup','pointercancel','pointerleave'])el.addEventListener(type,cancel);
  el.oncontextmenu=event=>{if(touch)event.preventDefault()};
  el.onclick=event=>{
   if(held){held=false;return}
   // Without a folder to drop on, the browser ends a drag with an ordinary click. A drag never opens a document.
   if(moved&&event.detail)return;
   if(pickedDocuments.size||event.ctrlKey||event.metaKey||event.shiftKey)pickDocument(doc.id,event.shiftKey);
   else void libraryAction('open',doc);
  };
  el.draggable=true;
  el.ondragstart=event=>{
   if(busy||libraryBusy||folderDialog.open||!folderNames().length){event.preventDefault();return}
   const docs=draggedDocuments=pickedDocuments.has(doc.id)?pickedRows():[doc];
   event.dataTransfer.effectAllowed='move';event.dataTransfer.setData(documentDragType,doc.id);
   let ghost=null;
   if(docs.length>1){
    ghost=make('div','reader-drag-count','문서 '+docs.length+'개');root.append(ghost);event.dataTransfer.setDragImage(ghost,-12,-8);
   }
   // Keep folders in reach from anywhere in a long list. Chrome cancels a drag if the page changes in this event.
   setTimeout(()=>{
    ghost?.remove();
    if(draggedDocuments!==docs)return;
    // A place to drop a document outside its folder appears only while one is dragged.
    folderBack.hidden=!activeFolder;
    folderBar.classList.toggle('reader-folders-pinned',folderBar.offsetHeight<innerHeight/2);
    folderBar.style.top=Math.max(0,document.querySelector('header')?.getBoundingClientRect().bottom||0)+'px';
   });
  };
  el.ondragend=endDocumentDrag;
 }
 function endDocumentDrag(){
  draggedDocuments=[];folderBar.classList.remove('reader-folders-pinned');folderBar.style.top='';
  folderBack.hidden=true;
  folderBar.querySelectorAll('.reader-folder-target').forEach(el=>el.classList.remove('reader-folder-target'));
 }
 function acceptDocument(el,folder){
  const accepts=event=>draggedDocuments.some(doc=>(doc.folder||'')!==folder)&&event.dataTransfer.types.includes(documentDragType);
  el.ondragenter=el.ondragover=event=>{
   if(!accepts(event))return;
   event.preventDefault();event.dataTransfer.dropEffect='move';el.classList.add('reader-folder-target');
  };
  el.ondragleave=event=>{if(!el.contains(event.relatedTarget))el.classList.remove('reader-folder-target')};
  el.ondrop=event=>{
   if(!accepts(event))return;
   event.preventDefault();const docs=draggedDocuments.filter(doc=>(doc.folder||'')!==folder);endDocumentDrag();void moveDocuments(docs,()=>folder);
  };
 }
 acceptDocument(folderBack,'');
 function paintFolders(){
  const names=folderNames();
  if(!names.includes(activeFolder))activeFolder='';
  library.toggleAttribute('data-in-folder',!!activeFolder);paintTrail();
  const folders=names.map(name=>{
   const el=button('','reader-folder',()=>{
    if(name===activeFolder){closeFolder(name);return}
    activeFolder=name;paintLibrary();
    folderShelf.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
   });
   el.title=name;el.setAttribute('aria-pressed',String(name===activeFolder));
   const cover=make('span','reader-folder-cover');
   cover.setAttribute('aria-hidden','true');
   const docs=libraryRows.filter(row=>row.folder===name).sort((a,b)=>b.accessed-a.accessed);
   for(const row of docs.slice(0,3)){
    const sheet=make('span','reader-folder-sheet');
    sheet.dataset.documentId=row.id;
    sheet.textContent=(row.filename||row.name).split('.').at(-1).toUpperCase().slice(0,4);
    cover.append(sheet);
   }
   const caption=make('span','reader-folder-caption');
   caption.append(make('span','reader-folder-label',name),make('span','reader-folder-count',String(docs.length)));
   el.append(cover,caption);el.setAttribute('aria-label',name+', 문서 '+docs.length+'개');
   acceptDocument(el,name);
   const item=make('div','reader-folder-item');item.append(el,folderMenu(name));
   return item;
  });
  folderShelf.replaceChildren(...folders);
 }
 function folderEditor(mode,docs=[],currentFolder=activeFolder){
  if(!visible()||busy||libraryBusy||folderDialog.open)return;
  const identity=qaIdentity(),moving=mode==='move',renaming=mode==='rename',doc=docs[0],many=docs.length>1;
  const current=()=>folderDialog.open&&visible()&&identity===qaIdentity();
  function pending(on){for(const el of folderForm.elements)el.disabled=on}
  function error(message){folderError.textContent=message;folderError.hidden=false}
  pending(false);folderError.hidden=true;
  $r('readerFolderHeading').textContent=many?'문서 '+docs.length+'개 이동':moving?'폴더로 이동':renaming?'폴더 이름 변경':'새 폴더';
  $r('readerFolderPicker').hidden=!moving;$r('readerTagsLabel').hidden=!moving||many;
  folderSave.textContent=moving?'이동':renaming?'저장':'만들기';
  folderName.value=renaming?currentFolder:'';
  folderTags.value=(doc?.tags||[]).join(', ');
  const names=folderNames();
  destination.replaceChildren(new Option('폴더 없음',''),...names.map(name=>new Option(name,name)),new Option('＋ 새 폴더',''));
  destination.value=docs.every(d=>d.folder===doc.folder)&&doc?.folder||'';
  const creating=()=>moving&&destination.selectedIndex===names.length+1;
  destination.onchange=()=>{$r('readerFolderLabel').hidden=moving&&!creating();if(creating())folderName.focus()};
  destination.onchange();
  folderCancel.onclick=()=>folderDialog.close();
  folderDialog.oncancel=e=>{if(folderSave.disabled)e.preventDefault()};
  folderDialog.onclose=()=>{if(!folderDialog.open){folderForm.reset();destination.replaceChildren();folderForm.onsubmit=null}};
  async function submit(){
   if(!current()||folderSave.disabled)return;
   const value=folderName.value.trim();
   if((!moving||creating())&&!value){error('폴더 이름을 입력해 주세요.');folderName.focus();return}
   if((mode==='create'||creating())&&names.includes(value)){error('이미 같은 이름의 폴더가 있어요.');return}
   const tags=folderTags.value.split(',').map(t=>t.trim()).filter(Boolean);
   if(moving&&(tags.length>8||tags.some(tag=>tag.length>32))){error('태그는 32자 이내로 최대 8개까지 입력해 주세요.');return}
   const target=creating()?value:destination.value;
   pending(true);folderError.hidden=true;
   try{
    if(many)await api('reader/library',moveRequest(docs,()=>target,creating()));
    else if(moving){
     await api('reader/library',{action:'organize',id:doc.id,folder:target,tags,require_existing_folder:!creating(),previous_folder:doc.folder||''});
    }else if(renaming)await api('reader/library',{action:'rename_folder',folder:currentFolder,name:value});
    else await api('reader/library',{action:'create_folder',folder:value});
    if(!current())return;
    if(renaming)folderTrail=folderTrail.map(name=>name===currentFolder?value:name);
    if(!moving&&(!renaming||currentFolder===activeFolder))activeFolder=value;
    if(moving)clearPicked();
    folderDialog.close();await refreshLibrary();
    const moved=moving?docs.filter(d=>(d.folder||'')!==target):[];
    if(moved.length&&identity===qaIdentity()&&visible())movedToast(moved,target);
   }catch(e){if(current()){error(e.message);pending(false)}}
  }
  folderForm.onsubmit=e=>{e.preventDefault();void submit()};
  openInlineForm(folderDialog,moving&&libraryItem(docs.at(-1).id)||folderShelf);(moving?destination:folderName).focus();
 }
 function syncFilterState(){
  const active=!!(libraryFileType.value||$r('readerLibraryFavorites').checked||$r('readerLibrarySort').value!=='recent');
  const toggle=$r('readerFilterToggle');
  toggle.dataset.active=String(active);
  toggle.setAttribute('aria-label',active?'필터 및 정렬 적용 중':'필터 및 정렬');
  $r('readerFilterReset').hidden=!active;
 }
 $r('readerFilterReset').onclick=()=>{
  libraryFileType.value='';$r('readerLibraryFavorites').checked=false;$r('readerLibrarySort').value='recent';
  paintLibrary();libraryFileType.focus({preventScroll:true});
 };
 function filteredLibrary(){
  const q=$r('readerLibrarySearch').value.trim().toLowerCase(),favorites=$r('readerLibraryFavorites').checked,sort=$r('readerLibrarySort').value;
  const folder=activeFolder,extension=libraryFileType.value;
  // Filed documents stay in their folder. A search or filter outside a folder looks everywhere.
  const everywhere=!folder&&(q||favorites||extension);
  const rows=libraryRows.filter(r=>(!favorites||r.favorite)&&(everywhere||(r.folder||'')===folder)&&(!extension||String(r.filename||r.name).toLowerCase().endsWith('.'+extension))&&[r.name,r.folder,...(r.tags||[])].some(v=>String(v||'').toLowerCase().includes(q)));
  return rows.sort(sort==='name'?(a,b)=>a.name.localeCompare(b.name,'ko',{numeric:true}):sort==='new'?(a,b)=>b.created-a.created:(a,b)=>b.accessed-a.accessed);
 }
 async function downloadSaved(r,annotated=false){
  if(window.studioStudentPreview){
   const message='미리보기에서는 문서를 기기에 다운로드하지 않아요.';
   if(library.open)libraryStatus.textContent=message;else report(message);
   return;
  }
  const identity=qaIdentity();let result;
  try{
   result=annotated?await api('reader/library/'+encodeURIComponent(r.id)+'/export'):await api('reader/library',{action:'download',id:r.id});
   if(identity!==qaIdentity()||!visible())return;
   if(annotated){pdfAnnotationDownload(result);if(result.warnings)report('일부 하이라이트의 원문 위치를 확인할 수 없었습니다. 저장된 주석은 유지됩니다.');}
   else downloadStudioBlob(fileFromSaved(result),result.filename);
  }catch(e){if(identity===qaIdentity()&&visible()){if(library.open)libraryStatus.textContent=e.message;else report(e.message)}}
 }
 function closeLibraryMenu(){const menu=library.querySelector(':is(.reader-library-menu,.reader-folder-menu)[open]');if(menu)menu.open=false}
 function documentManagement(r){
  const menu=make('details','reader-library-menu'),summary=studioMoreControl(make('summary'),r.name+' 관리','문서 관리'),actions=make('div','reader-library-menu-actions');
  menu.append(summary,actions);
  const closeMenu=bindStudioDropdown(menu,actions);
  function item(label,callback,kind='secondary'){
   actions.append(button(label,kind,()=>{closeMenu(true);callback()}));
  }
  item('제목 변경',()=>editReaderTitle(r));
  if(isTextDocument(r))item('본문 수정',()=>void editReaderBody(r));
  item('폴더로 이동',()=>folderEditor('move',[r]));
  item('여러 개 선택',()=>pickDocument(r.id));
  const pdf=/\.pdf$/i.test(r.filename||r.name);
  item(pdf?'원본 다운로드':'다운로드',()=>downloadSaved(r));
  if(pdf)item('주석 PDF 다운로드',()=>downloadSaved(r,true));
  item('삭제',()=>{if(confirm('“'+r.name+'” 문서를 삭제할까요?'))void libraryAction('delete',r)},'danger');
  if(r.expires)actions.append(make('p','reader-library-management-meta','만료일 '+formatLibraryDate(r.expires)));
  return menu;
 }
 function paintLibraryThumbnail(node,preview){
  if(preview.image){const img=make('img');img.alt='첫 페이지 미리보기';img.draggable=false;img.src='data:image/jpeg;base64,'+preview.image;node.replaceChildren(img)}
  else if(preview.text){const excerpt=make('span','reader-library-excerpt',preview.text);excerpt.title='문서 첫 부분의 텍스트 미리보기';node.replaceChildren(excerpt)}
 }
 async function drainLibraryThumbnails(){
  if(libraryThumbLoading)return;libraryThumbLoading=true;
  try{
   while(libraryThumbQueue.length){
    const {node,id,identity}=libraryThumbQueue.shift();
    if(!node.isConnected||!library.open||identity!==qaIdentity())continue;
    try{
     let preview=libraryThumbCache.get(id);
     if(!preview){preview=await api('reader/library/'+encodeURIComponent(id)+'/thumbnail');if(identity!==qaIdentity())continue;libraryThumbCache.set(id,preview);if(libraryThumbCache.size>80)libraryThumbCache.delete(libraryThumbCache.keys().next().value)}
     if(node.isConnected&&identity===qaIdentity())paintLibraryThumbnail(node,preview);
    }catch(e){/* Retry when the list is reopened; file type remains visible. */}
   }
  }finally{libraryThumbLoading=false}
 }
 function watchLibraryThumbnails(){
  libraryThumbObserver?.disconnect();libraryThumbQueue=[];
  libraryThumbObserver=new IntersectionObserver(entries=>{
   for(const entry of entries)if(entry.isIntersecting){libraryThumbObserver.unobserve(entry.target);libraryThumbQueue.push({node:entry.target,id:entry.target.dataset.documentId,identity:qaIdentity()})}
   void drainLibraryThumbnails();
  },{root:null,rootMargin:'80px'});
  for(const node of library.querySelectorAll('[data-document-id]')){
   const cached=libraryThumbCache.get(node.dataset.documentId);if(cached)paintLibraryThumbnail(node,cached);else libraryThumbObserver.observe(node);
  }
 }
 function libraryRow(r){
  const row=make('div','reader-library-row'),name=button('','reader-library-document');
  const title=make('span','reader-library-name',r.name),type=make('span','reader-library-type',(r.filename||r.name).split('.').at(-1).toUpperCase());
  const extension=type.textContent.toLowerCase();type.dataset.fileType=['pdf','docx','txt'].includes(extension)?extension:'other';
  const hasPosition=r.position_page>0||r.position_offset>0;
  const percent=libraryProgress(r),meta=make('span','reader-library-meta',formatLibraryDate(r.accessed)+(hasPosition||r.accessed>r.created?' 읽음':' 추가'));
  if(percent){
   const bar=make('span','reader-library-progress');bar.setAttribute('aria-hidden','true');bar.style.setProperty('--read',percent);
   meta.append(' · ',bar,percent);
  }
  const thumb=make('span','reader-library-thumbnail');thumb.dataset.documentId=r.id;thumb.append(type);
  const copy=make('span','reader-library-copy');copy.append(title,meta);
  const folder=activeFolder?'':r.folder;
  if(folder||r.tags?.length)meta.append(make('span','reader-library-tags',[folder,...(r.tags||[]).map(t=>'#'+t)].filter(Boolean).join(' · ')));
  if(r.expires&&r.expires-Date.now()/1000<=7*86400)copy.append(make('span','reader-library-expiring',Math.max(1,Math.ceil((r.expires-Date.now()/1000)/86400))+'일 후 만료'));
  name.append(thumb,copy);bindDocument(name,r);name.setAttribute('aria-label',r.name+(percent?' · '+percent+' 읽음':'')+(hasPosition?' · 마지막 위치에서 열기':' · 문서 열기'));
  if(r.id===documentId){row.dataset.current='true';title.append(make('span','reader-library-current',' 열려 있음'))}
  const favorite=button(r.favorite?'★':'☆','secondary reader-library-star',()=>libraryAction('favorite',r,{favorite:!r.favorite}));
  favorite.setAttribute('aria-label',r.name+(r.favorite?' 즐겨찾기 해제':' 즐겨찾기 추가'));favorite.setAttribute('aria-pressed',String(!!r.favorite));favorite.title=r.favorite?'즐겨찾기 해제':'즐겨찾기 추가';
  row.dataset.libraryId=r.id;row.append(name,favorite,documentManagement(r));return row;
 }
 // A document's own form opens under it; repainting the list puts the form away first.
 function libraryItem(id){return library.open&&[...libraryList.children].find(el=>el.dataset.libraryId===id)||null}
 // One way back into the last started document, wherever it is filed.
 const continueReading=$r('readerContinue');
 function continueDocument(){
  if(activeFolder||libraryRows.length<2||$r('readerLibrarySearch').value.trim()||$r('readerLibraryFavorites').checked||libraryFileType.value)return null;
  return libraryRows.filter(libraryProgress).sort((a,b)=>b.accessed-a.accessed)[0]||null;
 }
 const continueLabel=make('span');
 continueLabel.innerHTML='<svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path fill="#f3d98b" d="M12 7C9 4.5 5.5 4.5 2.5 5.5v13c3-1 6.5-1 9.5 1.5 3-2.5 6.5-2.5 9.5-1.5v-13C18.5 4.5 15 4.5 12 7z"/><path d="M12 7v13"/><path fill="#df6f69" d="M15.5 5.200v7.600l1.800-1.5 1.800 1.5V4.900z"/></svg>이어서 읽기';
 function paintContinue(){
  const doc=continueDocument();continueReading.hidden=!doc;
  if(!doc)return;
  continueReading.replaceChildren(continueLabel,make('span','reader-continue-title',doc.name),make('span','',libraryProgress(doc)));
  continueReading.onclick=()=>void libraryAction('open',doc);
 }
 function paintLibrary(){
  libraryList.querySelectorAll('dialog').forEach(parkInlineForm);
  closeLibraryMenu();
  paintFolders();
  let rows=filteredLibrary();
  if(restoreLibrarySelection&&library.open&&libraryRows.some(r=>r.id===libraryReturnId)&&!rows.some(r=>r.id===libraryReturnId)&&continueDocument()?.id!==libraryReturnId){
   $r('readerLibrarySearch').value='';$r('readerLibraryFavorites').checked=false;libraryFileType.value='';
   activeFolder=libraryRows.find(r=>r.id===libraryReturnId).folder||'';
   paintFolders();rows=filteredLibrary();
  }
  syncFilterState();libraryList.replaceChildren(...rows.map(libraryRow));paintContinue();paintSelection();watchLibraryThumbnails();
  if(restoreLibrarySelection&&library.open){restoreLibrarySelection=false;const identity=qaIdentity(),selected=[...libraryList.children].find(row=>row.dataset.libraryId===libraryReturnId)||(continueReading.hidden?null:continueReading);if(selected)requestAnimationFrame(()=>{if(identity===qaIdentity()&&library.open&&selected.isConnected){selected.scrollIntoView({block:'nearest'});(selected.querySelector('.reader-library-document')||selected).focus({preventScroll:true})}})}

  if(!rows.length)libraryList.append(make('p','tiny reader-library-empty',activeFolder&&!libraryRows.some(r=>r.folder===activeFolder)?'＋ 추가로 새 문서를 넣거나 문서함에서 문서를 옮겨 주세요.':libraryRows.length&&!activeFolder&&libraryRows.every(r=>r.folder)&&!$r('readerLibrarySearch').value.trim()&&!$r('readerLibraryFavorites').checked&&!libraryFileType.value?'모든 문서가 폴더에 있어요.':libraryRows.length?'조건에 맞는 문서가 없습니다.':'＋ 추가에서 문서를 열어 보세요.'));
 }
 // An open document has its own history entry, so Back shows the document list before leaving Reader.
 // The entry says only that a document is open, never which one.
 const documentHistory=()=>!!history.state?.readerDocument;
 function markDocumentHistory(){
  if(local||window.studioStudentPreview||!visible())return;
  if(member())try{
   const key=sessionStorageKey('reader.'+owner);
   if(documentId)sessionStorage.setItem(key,documentId);else sessionStorage.removeItem(key);
  }catch{}
  if(documentHistory())return;
  history.pushState({...history.state,readerDocument:true},'',location.href);
 }
 window.addEventListener('popstate',()=>{
  if(!visible()||!pages.length||documentHistory())return;
  // Stay on the document if it still has unsaved work.
  void returnToLibrary().then(()=>{if(visible()&&pages.length)markDocumentHistory()});
 });
 async function returnToLibrary(){
  if(!visible()||returningToLibrary)return;
  if(busy||libraryBusy||manualSaveBusy||annotationBusy||areaBusy){report('저장 또는 문서 처리가 끝난 뒤 다시 시도해 주세요.');return}
  if((!documentId&&pages.length||hasEntryDraft()||pendingEdit)&&!confirm('저장하지 않은 내용이 있습니다. 내 문서함으로 돌아갈까요?'))return;
  returningToLibrary=true;
  try{
   if(pages.length){closeShadow();stop();const id=documentId,identity=qaIdentity(),token=epoch;
    const saved=await savePosition(true);
    if(!visible()||identity!==qaIdentity()||id!==documentId||token!==epoch)return;
    if(id&&libraryAvailable()&&!saved){report('읽기 위치를 저장하지 못했습니다. 다시 시도해 주세요.');return}
   }
   clear();setLibraryOpen(true);restoreLibrarySelection=!!libraryReturnId;void refreshLibrary();
   if(documentHistory())history.back();
  }finally{returningToLibrary=false}
 }
 $r('readerLibraryOpen').onclick=()=>void returnToLibrary();
 library.addEventListener('toggle',()=>{if(!library.open){closeReaderMenus();library.hidden=true}syncLibraryControls()});
 $r('readerLibrarySearch').oninput=paintLibrary;
 $r('readerLibrarySort').onchange=paintLibrary;
 $r('readerLibraryFavorites').onchange=paintLibrary;
 function readTextSelection(){
  if(!visible()||markingGesture||!pdfPane.hidden)return;
  const sel=window.getSelection();
  if(!sel?.rangeCount||sel.isCollapsed||!paper.contains(sel.anchorNode)||!paper.contains(sel.focusNode))return;
  const range=sel.getRangeAt(0),text=sel.toString().trim();
  if(!text)return;
  // The text view can show several physical pages or split sections at once.
  // Preserve source offsets even when the selection starts outside the current section.
  const sections=currentPaper===paper?[paper]:currentPaper.contains(range.commonAncestorContainer)
   ?[currentPaper]:[...paper.children].filter(block=>range.intersectsNode(block));
  const ranges=[];
  for(const section of sections){
   const index=section===paper?pageIndex:Number(section.dataset.section),p=pages[index];
   if(!p)continue;
   const part=range.cloneRange(),prefix=document.createRange();
   if(!section.contains(part.startContainer))part.setStart(section,0);
   if(!section.contains(part.endContainer))part.setEnd(section,section.childNodes.length);
   const raw=part.toString(),fragment=raw.trim();if(!fragment)continue;
   prefix.selectNodeContents(section);prefix.setEnd(part.startContainer,part.startOffset);
   const start=prefix.toString().length+raw.indexOf(fragment);
   ranges.push({index,start,end:start+fragment.length});
  }
  if(!ranges.length)return;
  const first=ranges[0];
  const highlights=ranges.map(({index,start,end})=>{
   const section=pages[index];return {page:section.page,start:section.sourceOffset+start,end:section.sourceOffset+end};
  });
  showSelectedRange(text,first.start,first.end,highlights,first.index);pendingUserSelection=true;
 }
 document.addEventListener('selectionchange',readTextSelection);
 function readerNotebookOrigin(){
  const pageNumber=selectedHighlightRanges[0]?.page||page()?.page;
  if(lessonSource)return notebookOrigin(lessonSource.source_kind,lessonSource.source_id,lessonSource.fromBody?null:pageNumber);
  return notebookOrigin('reader',documentId||'',pageNumber);
 }
 const saveVocab=$r('readerSelectionVocab'),saveMistake=$r('readerSelectionMistake'),selectionShadow=$r('readerSelectionShadow');
 const dictionary=$r('readerSelectionDictionary'),saveScrap=$r('readerSelectionScrap'),beginJournal=button('','secondary',null);
 for(const [control,kind] of [[saveVocab,'vocab'],[saveMistake,'mistake'],[dictionary,'dictionary'],[saveScrap,'scrap']]){
  notebookCaption(notebookAction(control,kind,control.getAttribute('aria-label'),true),kind);
 }
 notebookCaption(selectionShadow,'shadowing');
 // What was just read can begin today's diary: the document's title and the chosen words.
 beginJournal.id='readerSelectionJournal';beginJournal.title='이 문장으로 일기 쓰기';beginJournal.setAttribute('aria-label',beginJournal.title);
 selectionShadow.before(beginJournal);beginJournal.append(teacherActionIcon('edit'));notebookCaption(beginJournal,'journal');
 let selectionTabEntered=false;
 // The toolbar stays in the document flow. Closing a selection must not discard
 // the independent source ranges used by the highlighter.
 function paintSelectionActions(){
  selectionActions.hidden=!pages.length;
  const allowed=!!pages.length&&canUseVocabulary()&&!window.studioStudentPreview;
  const ready=!!selectedRange;
  for(const control of [saveVocab,saveMistake,saveScrap])control.hidden=!allowed;
  saveVocab.disabled=!ready||!allowed||selectedText.length>200;
  saveMistake.disabled=!ready||!allowed||selectedText.length>12000;
  saveScrap.disabled=!ready||!allowed||selectedText.length>4000;
  dictionary.disabled=!ready||selectedText.length>200;
  selectionShadow.disabled=!ready;
  beginJournal.hidden=!allowed||!window.StudioFlow?.writes();beginJournal.disabled=!ready||selectedText.length>500;
  if(!ready)selectionActions.classList.remove('reader-selection-room');
  else placeSelectionActions();
 }
 // The chosen words in either view, found by source position rather than by highlight.
 function selectedWords(){
  const chosen=(page,at,length)=>selectedHighlightRanges.some(x=>x.page===page&&at<x.end&&at+length>x.start);
  if(!pdfPane.hidden)return [...pdfPane.querySelectorAll('[data-original-offset]')].filter(word=>
   chosen(Number(word.dataset.physical),Number(word.dataset.originalOffset),word.textContent.length));
  return [...paper.querySelectorAll('[data-offset]')].filter(word=>{
   const p=pages[word.dataset.section];return p&&chosen(p.page,p.sourceOffset+Number(word.dataset.offset),word.textContent.length);
  });
 }
 // The tools unfold over the top right corner of the page, directly below the
 // toolbar, so the text stays still. Make room only when they would hide the
 // selected words or an open panel.
 function placeSelectionActions(){
  if(selectionActions.classList.contains('reader-selection-room'))return;
  root.style.setProperty('--reader-selection-top',(hero.contains(controls)?hero:controls).offsetHeight+'px');
  root.style.setProperty('--reader-selection-height',selectionActions.offsetHeight+'px');
  const bar=selectionActions.getBoundingClientRect();
  const covered=selectedWords().some(word=>{
   const r=word.getBoundingClientRect();return r.width&&r.bottom>bar.top&&r.top<bar.bottom&&r.right>bar.left&&r.left<bar.right;
  });
  selectionActions.classList.toggle('reader-selection-room',covered||!$r('readerAnnotations').hidden||!$r('readerShadowPanel').hidden);
 }
 function resetSelectionActions(){
  selectedText='';selectedRange=null;selectionTabEntered=false;
  paintSelectionActions();
 }
 let selectionPress=false,wordPress=null;
 root.addEventListener('pointerdown',event=>{
  const onTools=selectionActions.contains(event.target);
  // The second tap of a double tap belongs to the word, not to tools that unfolded under the finger.
  const again=onTools&&wordPress&&event.timeStamp-wordPress.time<500&&Math.hypot(event.clientX-wordPress.x,event.clientY-wordPress.y)<30;
  selectionPress=onTools&&!again;
  if(!onTools)wordPress={time:event.timeStamp,x:event.clientX,y:event.clientY};
  if(onTools){
   if(event.pointerType==='mouse'||!selectionPress)event.preventDefault();
  }else if(selectedRange)resetSelectionActions();
 },true);
 // The tap that selects a word can end on tools that have just unfolded over it.
 selectionActions.addEventListener('click',event=>{if(event.detail&&!selectionPress){event.preventDefault();event.stopPropagation()}},true);
 selectionActions.addEventListener('click',event=>{if(event.target.closest('button'))resetSelectionActions()});
 function saveSelection(save){
  if(visible()&&canUseVocabulary()&&!window.studioStudentPreview&&selectedText)save(selectedText,null,readerNotebookOrigin(),{anchor:selectedWords()});
 }
 // Both views keep source offsets, so the original passage supplies the context.
 dictionary.onclick=()=>{
  if(!selectedRange)return;
  const {start,end,section}=selectedRange;
  openStudioDictionary(selectedText,{anchor:selectedWords(),origin:readerNotebookOrigin(),passage:{text:pages[section].text,start,end}});
 };
 saveScrap.onclick=()=>saveSelection(openScrapSaveDialog);
 beginJournal.onclick=()=>saveSelection(text=>StudioFlow.begin(fileTitle,text.replace(/\s+/g,' ').trim()));
 selectionShadow.onclick=()=>{if(selectedRange){const range=selectedRange;if(range.section!==pageIndex)go(range.section);openShadow(range)}};
 saveVocab.onclick=()=>saveSelection(openVocabularySaveDialog);
 saveMistake.onclick=()=>saveSelection(openMistakeSaveDialog);
 function showSelectedRange(text,start,end,highlightRanges=null,section=pageIndex){
  const p=pages[section];
  selectedHighlightRanges=highlightRanges||(text&&p?[{page:p.page,start:p.sourceOffset+start,end:p.sourceOffset+end}]:[]);
  if(!text||editingLocked())return resetSelectionActions();
  documentTools.open=false;
  selectedText=text;selectedRange={start,end,section};selectionTabEntered=false;
  paintSelectionActions();
 }
 function highlightGestureRanges(nodes,indices,first,last){
  const a=indices.get(first)??-1,b=indices.get(last)??-1;
  if(a<0||b<0)return [];
  return nodes.slice(Math.min(a,b),Math.max(a,b)+1);
 }
 function previewHighlightGesture(surface,entries){
  if(!entries.length)return;
  if(surface===pdfImages){paintPdfSelection(entries);return}
  const range=document.createRange();range.setStartBefore(entries[0]);range.setEndAfter(entries.at(-1));
  const selection=window.getSelection();selection?.removeAllRanges();selection?.addRange(range);
 }
 function highlightSourceRanges(surface,entries){
  if(!entries.length)return [];
  if(surface===pdfImages)return originalSelectionRanges(entries);
  else{
   const groups=new Map();
   for(const span of entries){
    const i=Number(span.dataset.section),p=pages[i],start=p.sourceOffset+Number(span.dataset.offset),end=start+span.textContent.length;
    const previous=groups.get(i);if(previous)previous.end=end;else groups.set(i,{page:p.page,start,end});
   }
   return [...groups.values()];
  }
 }
 function bindWordGesture(surface,selector,playWord,selectRange=()=>{}){
  let gesture=null;
  surface.addEventListener('pointerdown',e=>{
   gesture=!annotationBusy&&!playbackEditingLocked()&&e.isPrimary&&e.button===0&&!e.target.closest('button,textarea,.pdf-typewriter-editor')?{id:e.pointerId,x:e.clientX,y:e.clientY,target:e.target.closest(selector),shift:e.shiftKey,moved:false,time:Date.now(),pointerType:e.pointerType}:null;
   if(gesture&&highlightMode){
    if(!gesture.target||annotationBusy){gesture=null;return}
    e.preventDefault();gesture.marking=true;gesture.generation=editGeneration;gesture.color=highlightMode;markingGesture=true;gesture.last=gesture.target;gesture.nodes=[...surface.querySelectorAll(selector)];gesture.indices=new Map(gesture.nodes.map((node,index)=>[node,index]));gesture.frame=0;surface.setPointerCapture(e.pointerId);
    follow.detach();
    previewHighlightGesture(surface,[gesture.target]);
   }else if(gesture&&surface===pdfImages&&gesture.target&&gesture.pointerType==='mouse'&&!gesture.shift&&!editingLocked()){
    // PDF text is made of individually positioned transparent word boxes.
    // Native browser drag selection can lose the range between those boxes.
    // Capture the mouse gesture and map it to the same source-word model used
    // by highlighting; keep playback running and retain a copyable range.
    e.preventDefault();gesture.pdfDrag=true;surface.setPointerCapture(e.pointerId);
   }
  });
  function updatePdfDrag(current){
   const entries=highlightGestureRanges(current.nodes,current.indices,current.target,current.last);
   if(!entries.length)return entries;
   const range=document.createRange();range.setStartBefore(entries[0]);range.setEndAfter(entries.at(-1));
   const selection=window.getSelection();selection?.removeAllRanges();selection?.addRange(range);
   paintPdfSelection(entries);return entries;
  }
  surface.addEventListener('pointermove',e=>{
   if(gesture?.id!==e.pointerId)return;
   if(Math.hypot(e.clientX-gesture.x,e.clientY-gesture.y)>7)gesture.moved=true;
   if(gesture.pdfDrag&&gesture.moved&&!gesture.nodes){
    gesture.generation=editGeneration;gesture.last=gesture.target;gesture.nodes=[...surface.querySelectorAll(selector)];gesture.indices=new Map(gesture.nodes.map((node,index)=>[node,index]));gesture.frame=0;markingGesture=true;follow.detach();
   }
   if(!gesture.marking&&!(gesture.pdfDrag&&gesture.nodes))return;
   const target=document.elementFromPoint(e.clientX,e.clientY)?.closest(selector);
   if(target&&surface.contains(target)&&gesture.indices.has(target)&&target!==gesture.last){
    gesture.last=target;
    if(!gesture.frame){const current=gesture;current.frame=requestAnimationFrame(()=>{current.frame=0;if(gesture!==current||current.generation!==editGeneration)return;if(current.pdfDrag)updatePdfDrag(current);else previewHighlightGesture(surface,highlightGestureRanges(current.nodes,current.indices,current.target,current.last))})}
   }
  });
  function endMarking(){markingGesture=false;follow.check()}
  surface.addEventListener('pointercancel',()=>{if(gesture?.marking||gesture?.pdfDrag){cancelAnimationFrame(gesture.frame||0);if(gesture.marking||gesture.nodes)endMarking();window.getSelection()?.removeAllRanges();clearPdfSelection()}gesture=null});
  surface.addEventListener('pointerup',e=>{
   const start=gesture;if(!start||start.id!==e.pointerId)return;gesture=null;
   if(start.marking){
    cancelAnimationFrame(start.frame);
    if(visible()&&start.generation===editGeneration&&start.color===highlightMode){
     const target=document.elementFromPoint(e.clientX,e.clientY)?.closest(selector);
     if(target&&start.indices.has(target))start.last=target;
     const entries=highlightGestureRanges(start.nodes,start.indices,start.target,start.last);
     const ranges=highlightSourceRanges(surface,entries);previewHighlightGesture(surface,entries);
     if(ranges.length){selectedHighlightRanges=ranges;highlightSelection()}
    }
    endMarking();return
   }
   if(start.pdfDrag&&start.moved&&start.nodes){
    cancelAnimationFrame(start.frame||0);
    if(visible()&&!editingLocked()&&start.generation===editGeneration){
     const final=document.elementFromPoint(e.clientX,e.clientY)?.closest(selector);
     if(final&&start.indices.has(final))start.last=final;
     const entries=updatePdfDrag(start);if(entries.length)selectRange(entries);
    }
    endMarking();return;
   }
   if(!visible()||editingLocked())return;
   const target=start.pdfDrag?document.elementFromPoint(e.clientX,e.clientY)?.closest(selector):e.target.closest(selector);
   if(target&&target===start.target&&!start.moved&&!start.shift&&!e.shiftKey&&Math.hypot(e.clientX-start.x,e.clientY-start.y)<=7){
    if(start.pointerType!=='mouse'&&Date.now()-start.time>=450&&window.getSelection()?.isCollapsed===false){selectRange();return}
    window.getSelection()?.removeAllRanges();playWord(target);
   }else selectRange();
  });
  surface.addEventListener('click',e=>{if(!editingLocked()&&e.detail===0&&visible()&&!e.target.closest('button')){const target=e.target.closest(selector);if(target){window.getSelection()?.removeAllRanges();playWord(target)}}});
 }
 const annotationList=$r('readerAnnotationList'),annotationPanel=$r('readerAnnotations'),savedAnnotations=$r('readerSavedAnnotations');
 const annotationFilters=make('div','reader-annotation-filters'),annotationSearch=make('input'),annotationFilter=make('select');annotationSearch.type='search';annotationSearch.placeholder='Notes & Highlights 검색';annotationSearch.setAttribute('aria-label','Notes & Highlights 검색');annotationFilter.setAttribute('aria-label','노트 유형 필터');for(const [value,label] of [['','전체'],['note','Notes'],['highlight','Highlights'],['yellow','노랑'],['green','초록'],['pink','분홍'],['blue','파랑']]){const o=make('option','',label);o.value=value;annotationFilter.append(o)}annotationFilters.append(annotationSearch,annotationFilter);annotationList.before(annotationFilters);annotationSearch.oninput=annotationFilter.onchange=()=>paintAnnotations(false);
 let annotationViewport=null;
 function setAnnotationsOpen(on){
  const wasOpen=!annotationPanel.hidden;
  if(on&&!wasOpen)annotationViewport={id:documentId,viewport:captureReaderViewport()};
  // The open tools menu would cover the first entries. Phones keep it, since it holds this button.
  if(on&&!compactStudyMedia.matches)documentTools.open=false;
  annotationPanel.hidden=!on;root.classList.toggle('reader-annotations-open',on);savedAnnotations.setAttribute('aria-expanded',String(on));
  if(on){paintAnnotations(false);if(!wasOpen)annotationPanel.scrollTop=0}
  else if(wasOpen){
   const snapshot=annotationViewport;annotationViewport=null;
   if(snapshot?.id===documentId)restoreReaderViewport(snapshot.viewport);
  }
 }
 savedAnnotations.onclick=()=>setAnnotationsOpen(annotationPanel.hidden&&!!documentId);
 const pdfImages=$r('readerPdfImages'),pdfToggle=$r('readerPdfToggle'),textToggle=$r('readerTextView'),viewModes=$r('readerViewModes');let pdfVisible=true,openingLayout=null,pdfKey='',pdfActive=null,originalObserver=null,originalQueue=newOriginalQueue(),originalWords=new Map(),originalWordIndex=new Map(),activeOriginal=null;
 const pdfSpeechPlans=new WeakMap(),fallbackSpeechPlans=new WeakMap(),originalTasks=new WeakMap();
 let pdfZoom=100;
 const zoomGroup=$r('readerPdfZoom'),zoomIn=$r('readerZoomIn'),zoomOut=$r('readerZoomOut'),zoomFit=$r('readerZoomFit');
 function updatePdfZoom(){pdfImages.style.setProperty('--reader-pdf-zoom',pdfZoom+'%');zoomFit.textContent=pdfZoom+'%';zoomOut.disabled=pdfZoom<=50;zoomIn.disabled=pdfZoom>=250}
 function resetPdfZoom(){pdfZoom=100;updatePdfZoom()}
 // Cache the visible logical element before a resize. Reposition on a
 // width/height change without changing the persisted speech offset.
 let readerViewport=null,readerTextAnchors=[];
 function captureReaderViewport(){
  if(root.classList.contains('reader-annotations-open'))return annotationViewport?.viewport||readerViewport;
  const pane=pdfPane.hidden?paper:pdfPane;
  const items=pane===pdfPane?pdfImages.children:readerTextAnchors;
  const anchor=captureStudyAnchor(pane,items,readerViewport?.pane===pane?readerViewport.anchor:null);
  return anchor?{pane,anchor,width:pane.clientWidth,height:pane.clientHeight}:null;
 }
 function restoreReaderViewport(snapshot){
  if(root.classList.contains('reader-annotations-open'))return;
  const pane=pdfPane.hidden?paper:pdfPane;
  // A rotation/zoom must not restore the old viewport over the live word.
  if(follow.following&&playingState==='playing'&&!markingGesture){
   const target=pdfPane.hidden?active:activeOriginal;
   if(target?.isConnected)studyScrollTarget(target,pane);
  }else if(snapshot&&snapshot.pane===pane)restoreStudyAnchor(snapshot.pane,snapshot.anchor,pane===pdfPane);
  readerViewport=captureReaderViewport();
 }
 function changePdfZoom(value){
  const anchor=captureReaderViewport();
  pdfZoom=pdfZoomPercent(value);updatePdfZoom();
  restoreReaderViewport(anchor);
 }
 // Scroll records are skipped if a resize already changed the dimensions;
 // the last pre-reflow anchor is then available to the observer.
 for(const pane of [paper,pdfPane])pane.addEventListener('scroll',()=>{
  if(!visible()||pane!==(pdfPane.hidden?paper:pdfPane))return;
  if(!readerViewport||readerViewport.pane!==pane||(readerViewport.width===pane.clientWidth&&readerViewport.height===pane.clientHeight))readerViewport=captureReaderViewport();
 },{passive:true});
 const readerResizeObserver=new ResizeObserver(()=>{
  if(!visible()||root.classList.contains('reader-annotations-open'))return;
  const pane=pdfPane.hidden?paper:pdfPane;
  if(readerViewport?.pane===pane&&(readerViewport.width!==pane.clientWidth||readerViewport.height!==pane.clientHeight))restoreReaderViewport(readerViewport);
  else readerViewport=captureReaderViewport();
 });
 readerResizeObserver.observe(paper);readerResizeObserver.observe(pdfPane);
 zoomOut.onclick=()=>changePdfZoom(pdfZoom-25);zoomIn.onclick=()=>changePdfZoom(pdfZoom+25);zoomFit.onclick=()=>changePdfZoom(100);
 // Once geometry omits a large region, resynchronize only when the following
 // words corroborate the new offset instead of guessing a repeated word.
 function sourceMatch(text,needle,cursor,following=[]){
  const at=text.indexOf(needle,cursor);if(at<cursor)return -1;if(at-cursor<100)return at;
  let end=at+needle.length;
  if(!following.length)return -1;
  for(const next of following){const nextAt=text.indexOf(next,end);if(nextAt<end||nextAt-end>=100)return -1;end=nextAt+next.length}
  return at;
 }
 function originalWord(host,text,absolute,physical,box=null){const word=make('span','reader-original-word',text);word.dataset.originalOffset=String(absolute);word.dataset.physical=String(physical);if(box){word.classList.add('reader-pdf-word');Object.assign(word.style,{left:box.x*100+'%',top:box.y*100+'%',width:box.w*100+'%',height:box.h*100+'%'})}host.append(word);if(!originalWords.has(physical)){originalWords.set(physical,[]);originalWordIndex.set(physical,[])}
  originalWords.get(physical).push(word);originalWordIndex.get(physical).push({span:word,start:absolute,end:absolute+text.length});return word
 }
 function forgetOriginalWords(physical){originalWords.delete(physical);originalWordIndex.delete(physical)}
 function clearOriginalWords(){originalWords.clear();originalWordIndex.clear();activeOriginal=null}
 function physicalText(n){return physicalPages.get(n)?.text||''}
 function pdfWordGeometry(span,start,end){const style=span.style,left=parseFloat(style.left)/100,top=parseFloat(style.top)/100;return {span,start,end,left,top,right:left+parseFloat(style.width)/100,bottom:top+parseFloat(style.height)/100}}
 function buildPdfSpeechPlans(overlay,n){
  const geometry=(originalWords.get(n)||[]).map(span=>{const start=Number(span.dataset.originalOffset);return pdfWordGeometry(span,start,start+span.textContent.length)});
  // Match pointer/drag DOM order to the printed order, while retaining the source-sorted
  // lookup array for audio offsets and existing saved annotations.
  const visual=pdfVisualLines(geometry).flat();for(const word of visual)overlay.append(word.span);
  for(const p of physicalPages.get(n)?.sections||[]){
   const start=p.sourceOffset,end=start+p.text.length;
   const section=geometry.filter(w=>w.start>=start&&w.end<=end).map(w=>({...w,start:w.start-start,end:w.end-start}));
   if(hasReadingArea(n)&&p.text.trim()&&!section.length){pdfSpeechPlans.delete(p);continue}
   pdfSpeechPlans.set(p,normalizePdfSpeechPlan(pdfReadingAreaPlan(p.text,section,readingArea(n)),section));
  }
 }
 function drawPdfOriginal(figure,layout,n){
  forgetOriginalWords(n);const image=make('img'),overlay=make('div','reader-pdf-overlay');overlay.pdfWordGeometry=layout.words||[];overlay.pdfAspect=layout.width/layout.height;image.alt='PDF 원본 '+n+'쪽';image.decoding='async';
  if(layout.width&&layout.height){image.width=layout.width;image.height=layout.height}
  image.src='data:image/jpeg;base64,'+layout.image;const host=figure.querySelector('.reader-original-content'),source=physicalText(n);let cursor=0;const geometry=layout.words||[];
  for(const [i,word] of geometry.entries()){
   const at=sourceMatch(source,word.text,cursor,geometry.slice(i+1,i+3).map(w=>w.text));if(at<0)continue;
   cursor=at+word.text.length;originalWord(overlay,word.text,at,n,word);
  }
  buildPdfSpeechPlans(overlay,n);
  host.replaceChildren(image,overlay);host.style.aspectRatio='';host.style.minHeight='';host.classList.remove('reader-pdf-placeholder');
  const plan=pdfSpeechPlans.get(page());
  if(page()?.page===n&&pendingVisualSeek?.page===page()&&pendingVisualSeek.epoch===epoch){
   const ratio=pendingVisualSeek.ratio;pendingVisualSeek=null;restoreOriginalScroll=true;
   setPosition(plan.sourceAt(Math.floor(plan.text.length*ratio)),true);void savePosition();
  }else if(page()?.page===n&&atPageStart&&restoreOriginalScroll&&plan?.reordered)setPosition(plan.sourceAt(0),true);
  paintReadingArea(overlay,n);paintNewPdfPageAnnotations(n,overlay);paintPageNotes(n);paintOriginalMarks();paintPosition();
 }
 function drawWordOriginal(host,blocks){forgetOriginalWords(1);const source=physicalText(1);let cursor=0;const append=(target,text)=>{let last=0;for(const match of text.matchAll(/\S+/g)){target.append(document.createTextNode(text.slice(last,match.index)));const at=sourceMatch(source,match[0],cursor);if(at>=0){originalWord(target,match[0],at,1);cursor=at+match[0].length}else target.append(document.createTextNode(match[0]));last=match.index+match[0].length}target.append(document.createTextNode(text.slice(last)))};host.replaceChildren();for(const block of blocks||[]){if(block.kind==='table'){const table=make('table','material-word-table');for(const row of block.rows||[]){const tr=make('tr');for(const cell of row){const td=make('td');append(td,cell);tr.append(td)}table.append(tr)}host.append(table)}else{const heading=/^Heading([1-6])$/i.exec(block.style||''),node=make(heading?'h'+heading[1]:'p');append(node,block.text||'');host.append(node)}}paintOriginalAnnotations();paintOriginalMarks()}
 function newOriginalQueue(){return {pending:[],current:null,running:false}}
 function cancelOriginalRequests(){
  const old=originalQueue;originalQueue=newOriginalQueue();
  originalObserver?.disconnect();
  const tasks=old.current?[old.current,...old.pending]:old.pending;
  old.pending=[];
  for(const task of tasks){
   delete task.figure.dataset.queued;task.controller?.abort();task.resolve();
  }
 }
 function resetOriginalDocument(){
  cancelOriginalRequests();originalObserver=null;
  pdfImages.replaceChildren();clearOriginalWords();pdfKey='';pdfActive=null;
 }
 function queueOriginal(figure,key){
  if(!figure?.isConnected||key!==pdfKey||!visible())return Promise.resolve();
  if(figure.dataset.queued)return originalTasks.get(figure)||Promise.resolve();
  figure.dataset.queued='1';
  const queue=originalQueue,n=Number(figure.dataset.page),identity=qaIdentity(),id=documentId;
  const promise=new Promise(resolve=>queue.pending.push({figure,key,n,identity,id,resolve,controller:null}));
  originalTasks.set(figure,promise);void drainOriginalQueue(queue);return promise;
 }
 function originalTaskCurrent(queue,task){
  return queue===originalQueue&&task.key===pdfKey&&task.id===documentId&&task.identity===qaIdentity()&&task.figure.isConnected&&visible();
 }
 function nextOriginalFigure(){
  if(pdfPane.hidden||!(pending||playingState==='playing'||playingState==='loading'))return null;
  const p=pages[autoNextIndex()];if(!p?.text.trim()||p.page===page()?.page)return null;
  return pdfImages.querySelector('[data-page="'+p.page+'"]');
 }
 function warmNextReaderPage(){
  const next=nextOriginalFigure();if(next&&!next.dataset.queued)queueOriginal(next,pdfKey);
 }
 function deferOriginalPage(figure){
  if(figure===pdfActive||figure===nextOriginalFigure())return false;
  const rect=figure.getBoundingClientRect(),pane=pdfPane.getBoundingClientRect();
  if(rect.top<=pane.bottom+240&&rect.bottom>=pane.top-240)return false;
  delete figure.dataset.queued;originalObserver?.observe(figure);return true;
 }
 function applyOriginalLayout(task,layout){
  const {figure,n}=task,viewport=figure!==pdfActive||(!follow.following&&!restoreOriginalScroll)?captureReaderViewport():null;
  if(layout.blocks)drawWordOriginal(figure.querySelector('.reader-original-content'),layout.blocks);else drawPdfOriginal(figure,layout,n);
  paintHits();if(viewport)restoreReaderViewport(viewport);else readerViewport=captureReaderViewport();
 }
 function showOriginalLayoutError(task){
  const {figure,key}=task,host=figure.querySelector('.reader-original-content');
  host.replaceChildren(make('p','tiny','원본을 불러오지 못했어요.'),button('다시 불러오기','secondary',()=>{delete figure.dataset.queued;queueOriginal(figure,key)}));
 }
 // The first page arrives with the document. Use it once, then let its image go.
 function takeOpeningLayout(task){
  const opening=openingLayout;openingLayout=null;
  return opening?.id===task.id&&(opening.layout.page===task.n||opening.layout.blocks&&task.n===1)?opening.layout:null;
 }
 async function drainOriginalQueue(queue){
  if(queue.running)return;queue.running=true;
  try{
   while(queue===originalQueue&&queue.pending.length){
    const activeIndex=queue.pending.findIndex(task=>task.figure===pdfActive),lookahead=queue.pending.findIndex(task=>task.figure===nextOriginalFigure()),task=queue.pending.splice(activeIndex>=0?activeIndex:Math.max(0,lookahead),1)[0];
    queue.current=task;
    try{
     if(!originalTaskCurrent(queue,task)||deferOriginalPage(task.figure))continue;
     task.controller=new AbortController();
     const layout=takeOpeningLayout(task)||await api('reader/library/'+encodeURIComponent(task.id)+'/layout?page='+task.n,undefined,'GET',{signal:task.controller.signal});
     if(originalTaskCurrent(queue,task)){applyOriginalLayout(task,layout);scheduleOriginalTrim();}
    }catch(e){
     if(originalTaskCurrent(queue,task)&&!task.controller?.signal.aborted)showOriginalLayoutError(task);
    }finally{queue.current=null;task.resolve()}
   }
  }finally{queue.running=false}
 }
 function resumeOriginalRequests(){
  if(!originalObserver||pdfPane.hidden)return;
  for(const figure of pdfImages.children)if(!figure.dataset.queued)originalObserver.observe(figure);
  if(pdfActive&&!pdfActive.dataset.queued)queueOriginal(pdfActive,pdfKey);
 }
 let pdfTrimTimer=0;
 function trimOriginalPdf(){
  if(!visible()||pdfPane.hidden||placement||!pdfFile()||window.getSelection()?.isCollapsed===false)return;
  pruneDistantPdfPages(pdfPane,pdfImages.children,pdfActive,node=>!!node.querySelector('.reader-pdf-overlay:not(.pdf-note-origin)'),node=>{
   const host=node.querySelector('.reader-original-content'),image=host.querySelector('img');
   if(!image?.width||!image?.height)return;
   const ratio=image.getAttribute('width')+'/'+image.getAttribute('height');
   forgetOriginalWords(Number(node.dataset.page));host.style.aspectRatio=ratio;host.style.minHeight='0';
   host.replaceChildren(make('p','tiny','원본 불러오는 중…'));host.classList.add('reader-pdf-placeholder');
   delete node.dataset.queued;originalObserver?.observe(node);
  });
 }
 function scheduleOriginalTrim(){clearTimeout(pdfTrimTimer);pdfTrimTimer=setTimeout(()=>{
  const task=originalQueue.current;
  if(task?.controller&&deferOriginalPage(task.figure))task.controller.abort();
  trimOriginalPdf();
 },220);}
 pdfPane.addEventListener('scroll',scheduleOriginalTrim,{passive:true});
 function paintPdf(continuous=false){
  paintDocumentTools();
  const enabled=!!documentId&&!!page()&&(pdfFile()||/\.docx$/i.test(file?.name)&&!longTextFile());
  layoutFields.hidden=enabled&&pdfVisible;
  viewModes.hidden=!enabled;
  pdfToggle.hidden=enabled&&pdfVisible;textToggle.hidden=enabled&&!pdfVisible;
  pdfToggle.setAttribute('aria-pressed',String(enabled&&pdfVisible));textToggle.setAttribute('aria-pressed',String(enabled&&!pdfVisible));
  pdfPane.hidden=!enabled||!pdfVisible;const isPdf=enabled&&pdfFile();zoomGroup.hidden=!isPdf||!pdfVisible;pdfPane.classList.toggle('reader-pdf-document',isPdf);paper.classList.toggle('reader-original-alternative',enabled&&pdfVisible);
  fontField.details.hidden=enabled&&pdfVisible;
  if(fontField.details.hidden)fontField.details.open=false;
  syncFontPlacement();
  if(!enabled){resetOriginalDocument();return}
  if(!pdfVisible)return;
  if(documentId!==pdfKey){resetOriginalDocument();pdfKey=documentId;const key=pdfKey,observer=new IntersectionObserver(entries=>{if(originalObserver!==observer)return;for(const entry of entries)if(entry.isIntersecting){observer.unobserve(entry.target);queueOriginal(entry.target,key)}},{root:pdfPane,rootMargin:'240px'});originalObserver=observer;for(const n of physicalPages.keys()){const figure=make('figure','reader-pdf-sheet'+(isPdf?'':' reader-word-sheet')),content=make('div','reader-original-content');figure.dataset.page=String(n);if(isPdf)content.classList.add('reader-pdf-placeholder');content.append(make('p','tiny','원본 불러오는 중…'));figure.append(content);pdfImages.append(figure);originalObserver.observe(figure)}}
  const active=pdfImages.querySelector('[data-page="'+page().page+'"]');
  if(active&&active!==pdfActive){
   pdfActive?.classList.remove('reader-pdf-current');pdfActive=active;active.classList.add('reader-pdf-current');
   // In continuous playback follow the spoken word, not the whole sheet.
   // Explicit page navigation and scan-only pages still need a page target.
   if(follow.following&&(!continuous||!page().text.trim()))centerReadingWord(active,pdfPane);
   queueOriginal(active,pdfKey);
  }else if(active&&!active.dataset.queued)queueOriginal(active,pdfKey);
  paintOriginalMarks();warmNextReaderPage();
 }

 const pageNoteTools=make('div','reader-page-note-tools');
 const sticky=button('Sticky Note','secondary',()=>setPlacement(placement==='note'?'':'note'));
 const typewriter=button('Typewriter','secondary',()=>setPlacement(placement==='type'?'':'type'));
 let manualSaveBusy=false,downloadBusy=false;
 const saveDocument=button('저장','secondary',()=>void saveCurrentDocument());
 const downloadDocument=button('다운로드','secondary',async()=>{
  if(!documentId||downloadDocument.disabled)return;
  downloadBusy=true;paintSaveActions();
  try{await downloadSaved({id:documentId},/\.pdf$/i.test(file?.name||''))}
  finally{downloadBusy=false;paintSaveActions()}
 });
 function paintSaveActions(){
  titleButton.disabled=!pages.length||busy||manualSaveBusy;
  saveDocument.disabled=busy||manualSaveBusy||annotationBusy||areaBusy||!libraryAvailable();
  downloadDocument.disabled=busy||manualSaveBusy||downloadBusy||annotationBusy||areaBusy||!!pendingEdit||!documentId;
 }
 // Display titles can include slashes. Keep the stored TXT filename portable and bounded.
 function entryFilename(title){
  const clean=title.replace(/[\\/:*?"<>|\x00-\x1f]/g,' ').replace(/\s+/g,' ').trim().replace(/(?:\.txt)+$/i,'');
  const base=Array.from(clean).slice(0,60).join('').replace(/^[. ]+|[. ]+$/g,'')||'새 글';
  return (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(base)?'_':'')+base+'.txt';
 }
 async function uploadReaderText(text,title,folder,current){
  const sourceFile=new File([text],entryFilename(title),{type:'text/plain'});
  const data=await base64File(sourceFile);
  if(!current()||!libraryAvailable())return null;
  const result=await api(member()?'student/reader/document':'admin/reader/document',{name:sourceFile.name,title,data,save:true,folder});
  if(!result.id||!Array.isArray(result.pages)||!result.pages.length)throw Error('문서를 저장하지 못했습니다.');
  return {sourceFile,result};
 }
 async function saveCurrentDocument(){
  if(!visible()||!pages.length||saveDocument.disabled)return;
  if(pendingEdit){report('저장하지 못한 편집이 있습니다. 해당 편집을 다시 시도해 주세요.');return}
  const identity=qaIdentity(),generation=editGeneration;
  manualSaveBusy=true;paintSaveActions();
  try{
   let reused=false;
   if(!documentId){
    const title=fileTitle,current=()=>identity===qaIdentity()&&generation===editGeneration&&visible();
    const saved=await uploadReaderText(pages.map(p=>p.text).join(''),title,activeFolder,current);
    if(!saved||!current())return;
    const {sourceFile,result}=saved;
    // Repeated content can resolve to an existing document with its own position.
    rememberUpload(result);
    reused=!!result.name&&result.name!==title;
    const resumeSaved=pageIndex===0&&position===0&&Number.isInteger(result.position_page);
    const state=resumeSaved?result:{...result,position_page:pageIndex,position_offset:position};
    load(result.pages,result.name||title,sourceFile,state,lessonSource);
    // Only the position returned by the server is already persisted.
    if(!resumeSaved){lastPosition='';positionRequested=''}
   }
   const id=documentId;
   const saved=await savePosition(true);
   if(identity!==qaIdentity()||id!==documentId||!visible())return;
   if(!saved)throw Error('읽기 위치를 저장하지 못했습니다. 다시 시도해 주세요.');
   report(reused?'같은 본문이 있어 기존 제목을 유지했어요. 제목을 눌러 변경할 수 있어요.':'Library에 저장되었습니다.');
   if(library.open)void refreshLibrary();
  }catch(e){if(identity===qaIdentity()&&visible())report(e.message)}
  finally{manualSaveBusy=false;paintSaveActions()}
 }
 const editDocument=button('문서 편집','primary',()=>openDocumentEdit());
 for(const [el,key] of [[sticky,'sticky'],[typewriter,'typewriter']])pdfEditIcon(el,key);pdfEditIcon(saveDocument,'export','Library에 저장');studyIcon(downloadDocument,'download');studyIcon(editDocument,'edit');
 pageNoteTools.append(editDocument);root.querySelector('.reader-view-actions').append(pageNoteTools);
 function setPlacement(mode){if(mode){setAreaMode('');setHighlightMode('')}placement=mode;pdfImages.classList.toggle('reader-page-placement',!!mode);sticky.setAttribute('aria-pressed',String(mode==='note'));typewriter.setAttribute('aria-pressed',String(mode==='type'));if(mode){documentTools.open=false;stop();window.getSelection()?.removeAllRanges();report(mode==='note'?'메모를 놓을 위치를 선택하세요.':'빈 공간을 누르거나, 드래그해서 폭을 정하세요.')}else if(visible())report('');paintButtons()}
 function paintDocumentTools(){areaReset.hidden=!hasReadingArea(page()?.page);const pdf=!!documentId&&pdfFile();sticky.hidden=typewriter.hidden=!pdf||!pdfVisible;saveDocument.hidden=!pages.length;downloadDocument.hidden=!documentId;paintSaveActions();editDocument.hidden=!documentId||!file||!/\.(docx|txt)$/i.test(file.name);if(!pdf||!pdfVisible){placement='';pdfImages.classList.remove('reader-page-placement');sticky.setAttribute('aria-pressed','false');typewriter.setAttribute('aria-pressed','false')}areaTools.hidden=!pdf||!pdfVisible;if(areaTools.hidden)setAreaMode('');pageNoteTools.hidden=editDocument.hidden;undoEdit.hidden=redoEdit.hidden=!documentId;paintEditHistory();quickToolbar?.refresh()}
 const areaTools=make('div','reader-area-tools study-tool-group'),areaScope=make('div','reader-area-scope');
 areaTools.setAttribute('role','group');areaTools.setAttribute('aria-label','읽기 영역');
 areaScope.setAttribute('role','group');areaScope.setAttribute('aria-label','읽기 영역 적용 범위');
 function setScope(scope){
  areaScope.dataset.scope=scope;
  for(const option of areaScope.children)option.setAttribute('aria-pressed',String(option.value===scope));
 }
 for(const [value,label] of [['page','현재 페이지'],['all','전체 페이지']]){
  const option=button(label,'secondary',()=>setScope(value));option.value=value;areaScope.append(option);
 }
 setScope('page');
 const areaBounds=button('읽을 영역 지정','secondary',()=>setAreaMode(areaMode==='bounds'?'':'bounds'));
 const areaSkip=button('제외 영역 추가','secondary',()=>setAreaMode(areaMode==='skips'?'':'skips'));
 const areaReset=button('초기화','secondary',()=>void saveReadingArea(page()?.page,{bounds:null,skips:[]}));
 const areaPreviewButton=button('제외 영역 보기','secondary',()=>{areaPreview=!areaPreview;paintAllReadingAreas()});
 areaPreviewButton.setAttribute('aria-pressed','false');pdfEditIcon(areaPreviewButton,'preview');
 areaTools.append(areaScope,areaBounds,areaSkip,areaPreviewButton,areaReset);layoutFields.after(areaTools);
 function readingArea(n){return readingAreas[String(n)]||readingAreas.all||{bounds:null,skips:[]}}
 function hasReadingArea(n){const a=readingArea(n);return !!(a.bounds||a.skips.length)}
 function setAreaMode(mode){
  areaMode=mode;pdfImages.classList.toggle('reader-area-drawing',!!mode);
  areaBounds.setAttribute('aria-pressed',String(mode==='bounds'));areaSkip.setAttribute('aria-pressed',String(mode==='skips'));
  // Keep the Reading Area controls open throughout drawing and saving; the user can close the disclosure explicitly.
  if(mode){setPlacement('');setHighlightMode('');areaPreview=true;stop();paintAllReadingAreas();report(mode==='bounds'?'PDF에서 읽을 사각형을 드래그하세요.':'읽지 않을 사각형을 드래그하세요.')}
  paintButtons();
 }
 function paintAreaRect(overlay,box,kind){
  const mark=make('div','reader-area-rect '+kind);
  Object.assign(mark.style,{left:box.x*100+'%',top:box.y*100+'%',width:box.w*100+'%',height:box.h*100+'%'});
  overlay.append(mark);return mark;
 }
 function paintReadingArea(overlay,n){
  overlay.querySelectorAll('.reader-area-rect').forEach(e=>e.remove());
  // The preview toggle controls the masks even while the settings are open.
  if(!areaPreview&&!areaMode)return;const area=readingArea(n);
  if(area.bounds){const {x,y,w,h}=area.bounds;for(const box of [{x:0,y:0,w:1,h:y},{x:0,y:y+h,w:1,h:1-y-h},{x:0,y,w:x,h},{x:x+w,y,w:1-x-w,h}])if(box.w>0&&box.h>0)paintAreaRect(overlay,box,'reader-area-outside');paintAreaRect(overlay,area.bounds,'reader-area-bounds')}
  for(const box of area.skips)paintAreaRect(overlay,box,'reader-area-skip');
 }
 function paintAllReadingAreas(){
  areaReset.hidden=!hasReadingArea(page()?.page);
  areaPreviewButton.setAttribute('aria-pressed',String(areaPreview));
  for(const overlay of pdfImages.querySelectorAll('.reader-pdf-overlay'))paintReadingArea(overlay,Number(overlay.closest('[data-page]').dataset.page));
 }
 async function saveReadingArea(n,area){
  if(areaBusy||!documentId||!n||!visible())return;
  const id=documentId,identity=qaIdentity();stop();areaBusy=true;setAreaMode('');
  for(const control of [...areaScope.children,areaBounds,areaSkip,areaReset])control.disabled=true;
  try{
   const result=await api('reader/library',{action:'reading_area',id,page:n,scope:areaScope.dataset.scope,area});
   if(id!==documentId||identity!==qaIdentity()||!visible())return;
   readingAreas=result.reading_areas||{};
   for(const overlay of pdfImages.querySelectorAll('.reader-pdf-overlay')){const physical=Number(overlay.closest('[data-page]').dataset.page);buildPdfSpeechPlans(overlay,physical)}
   paintAllReadingAreas();paintPosition();report('읽기 영역을 저장했습니다.');
  }catch(e){if(id===documentId&&identity===qaIdentity())report(e.message)}
  finally{areaBusy=false;for(const control of [...areaScope.children,areaBounds,areaSkip,areaReset])control.disabled=false;paintButtons()}
 }
 let areaDrag=null;
 const areaPoint=pdfNormalizedPoint;
 function areaRectangle(a,b){return {x:Math.min(a.x,b.x),y:Math.min(a.y,b.y),w:Math.abs(a.x-b.x),h:Math.abs(a.y-b.y)}}
 pdfImages.addEventListener('pointerdown',event=>{
  const overlay=event.target.closest('.reader-pdf-overlay');if(!areaMode||areaBusy||!overlay||!event.isPrimary||event.button!==0)return;
  event.preventDefault();event.stopPropagation();const start=areaPoint(overlay,event),node=paintAreaRect(overlay,{...start,w:0,h:0},'reader-area-draft');
  areaDrag={id:event.pointerId,overlay,start,node,mode:areaMode};overlay.setPointerCapture(event.pointerId);
 },true);
 pdfImages.addEventListener('pointermove',event=>{
  if(areaDrag?.id!==event.pointerId)return;const {overlay,start,node}=areaDrag,box=areaRectangle(start,areaPoint(overlay,event));
  Object.assign(node.style,{left:box.x*100+'%',top:box.y*100+'%',width:box.w*100+'%',height:box.h*100+'%'});
 },true);
 for(const type of ['pointerup','pointercancel'])pdfImages.addEventListener(type,event=>{
  if(areaDrag?.id!==event.pointerId)return;const {overlay,start,node,mode}=areaDrag;areaDrag=null;node.remove();event.preventDefault();event.stopPropagation();
  if(type==='pointercancel'||!areaMode)return;
  const box=areaRectangle(start,areaPoint(overlay,event));if(box.w<.01||box.h<.01)return;
  const n=Number(overlay.closest('[data-page]').dataset.page),area=readingArea(n);
  if(mode==='skips'&&area.skips.length>=20){report('페이지당 최대 20개 영역을 제외할 수 있습니다.');return}
  void saveReadingArea(n,mode==='bounds'?{...area,bounds:box}:{...area,skips:[...area.skips,box]});
 },true);
 // A mouse or pen can draw the typewriter's width. A finger still scrolls, then taps to place it.
 let typeDrag=null;
 pdfImages.addEventListener('pointerdown',event=>{
  if(placement!=='type'||!visible()||event.pointerType==='touch'||!event.isPrimary||event.button!==0||event.target.closest('button,textarea,.pdf-typewriter-editor'))return;
  const overlay=event.target.closest('[data-page]')?.querySelector('.reader-pdf-overlay');if(!overlay)return;
  event.preventDefault();
  const start=areaPoint(overlay,event);
  typeDrag={id:event.pointerId,overlay,start,node:paintAreaRect(overlay,{...start,w:0,h:0},'reader-type-draft')};
  overlay.setPointerCapture(event.pointerId);
 },true);
 pdfImages.addEventListener('pointermove',event=>{
  if(typeDrag?.id!==event.pointerId)return;
  const {overlay,start,node}=typeDrag,box=areaRectangle(start,areaPoint(overlay,event));
  Object.assign(node.style,{left:box.x*100+'%',top:box.y*100+'%',width:box.w*100+'%',height:box.h*100+'%'});
 },true);
 for(const type of ['pointerup','pointercancel'])pdfImages.addEventListener(type,event=>{
  if(typeDrag?.id!==event.pointerId)return;
  const {overlay,start,node}=typeDrag;typeDrag=null;node.remove();
  // A small movement is an ordinary click, handled below.
  const box=areaRectangle(start,areaPoint(overlay,event));
  if(type==='pointercancel'||placement!=='type'||!visible()||box.w<.03)return;
  const width=Math.max(PDF_TYPE_MIN_WIDTH,box.w);
  editPageNote({page:Number(overlay.closest('[data-page]').dataset.page),kind:'type',x:Math.min(box.x,1-width),y:Math.min(.98,box.y),width});
 },true);
 function noteOverlay(pageNumber){return pdfImages.querySelector('[data-page="'+pageNumber+'"] .reader-pdf-overlay')}
 function paintPageNotes(onlyPage=null){
  const overlays=onlyPage===null?[...pdfImages.querySelectorAll('.reader-pdf-overlay')]:[noteOverlay(onlyPage)].filter(Boolean);
  for(const overlay of overlays){
   const pageNumber=Number(overlay.closest('[data-page]').dataset.page);
   const generation=editGeneration,owner=qaIdentity();
   paintPdfPageNotes(overlay,pageNotes.filter(n=>n.page===pageNumber),editPageNote,{
    enabled:()=>generation===editGeneration&&owner===qaIdentity()&&visible()&&!annotationBusy&&!areaBusy&&!areaMode&&!placement&&!highlightMode&&!pdfPane.querySelector('.pdf-typewriter-editor'),
    words:()=>overlay.pdfWordGeometry||[],
    save:({id,created,...position})=>changePageNote('page_note',{...position,note_id:id}),
    blocked:()=>report('원문을 가리지 않고 메모를 놓을 여백이 없습니다.')
   });
  }
 }
 const undoEdit=button('실행 취소','secondary',()=>void replayEdit(false)),redoEdit=button('다시 실행','secondary',()=>void replayEdit(true));
 pdfEditIcon(undoEdit,'undo');pdfEditIcon(redoEdit,'redo');undoEdit.hidden=redoEdit.hidden=true;
 // Use the existing preference and size options for a single-step disclosure.
 const sizeDetails=fontField.details,sizeSummary=sizeDetails.querySelector('summary');
 const sizeChoices=make('div','reader-size-choices');
 sizeChoices.setAttribute('role','group');sizeChoices.setAttribute('aria-label','글자 크기');
 sizeDetails.append(sizeChoices);
 for(const option of fontSize.options){
  const item=make('label'),radio=make('input');
  radio.type='radio';radio.name='reader-text-size';radio.value=option.value;
  item.append(radio,make('span','',option.textContent));sizeChoices.append(item);
  radio.onclick=()=>{
   fontSize.value=radio.value;applyPreferences();sizeDetails.open=false;sizeSummary.focus({preventScroll:true});
  };
 }
 function closeFontChoices(){sizeDetails.open=false}
 sizeDetails.addEventListener('toggle',()=>{
  if(!sizeDetails.open){
   if(sizeChoices.hasAttribute('popover'))sizeChoices.hidePopover();
   return;
  }
  if(!documentTools.contains(sizeDetails))documentTools.open=false;
  if(!sizeDetails.classList.contains('reader-direct-font'))return;
  const current=sizeChoices.querySelectorAll('input')[fontSize.selectedIndex];
  if(!current)return;
  current.checked=true;
  // Keep the trigger still when its toolbar is inside a scrollable tools panel.
  const anchor=sizeSummary.getBoundingClientRect(),available=innerHeight-anchor.bottom-12;
  if(sizeChoices.showPopover&&available>=140){
   sizeChoices.popover='manual';
   sizeChoices.style.left=Math.max(8,Math.min(innerWidth-112,anchor.right-94))+'px';
   sizeChoices.style.top=anchor.bottom+4+'px';
   sizeChoices.style.maxHeight=(Math.min(5,Math.floor((available-8)/44))*44+8)+'px';
   sizeChoices.showPopover();
  }else{
   sizeChoices.removeAttribute('popover');sizeChoices.removeAttribute('style');
  }
  sizeChoices.scrollTop=current.parentElement.offsetTop-(sizeChoices.clientHeight-current.parentElement.offsetHeight)/2;
  if(documentToolFields.contains(sizeDetails)&&!sizeChoices.hasAttribute('popover')){
   const extra=sizeChoices.getBoundingClientRect().bottom-documentToolFields.getBoundingClientRect().bottom+5;
   if(extra>0)documentToolFields.scrollTop+=extra;
  }
 });
 window.addEventListener('resize',closeFontChoices);
 documentToolFields.addEventListener('scroll',()=>{if(sizeChoices.hasAttribute('popover'))closeFontChoices()});
 documentTools.addEventListener('toggle',()=>{if(!documentTools.open&&documentTools.contains(sizeDetails))closeFontChoices()});
 document.addEventListener('pointerdown',event=>{if(sizeDetails.open&&!sizeDetails.contains(event.target))closeFontChoices()},true);
 sizeDetails.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&sizeDetails.open){event.preventDefault();event.stopPropagation();closeFontChoices();sizeSummary.focus({preventScroll:true})}
 });
 sizeDetails.addEventListener('focusout',event=>{if(event.relatedTarget&&!sizeDetails.contains(event.relatedTarget))closeFontChoices()});
 const palette=$r('readerHighlightColor');
 const highlightButton=button('형광펜','secondary',()=>{
  if(!palette.hidden){closePalette();return}
  palette.hidden=false;highlightButton.setAttribute('aria-expanded','true');
  const rect=highlightButton.getBoundingClientRect();
  palette.style.left=Math.max(4,Math.min(innerWidth-208,rect.left))+'px';
  palette.style.top=(innerHeight-rect.bottom>=62?rect.bottom+4:rect.top-60)+'px';
  if(palette.showPopover)palette.showPopover();
 });
 highlightButton.id='readerHighlightToggle';highlightButton.dataset.color='yellow';
 pdfEditIcon(highlightButton,'highlight','형광펜');
 highlightButton.setAttribute('aria-controls',palette.id);highlightButton.setAttribute('aria-expanded','false');
 highlightButton.disabled=palette.disabled;palette.before(highlightButton);
 palette.hidden=true;if(palette.showPopover)palette.popover='manual';
 function closePalette(){
  if(palette.hidden)return;
  if(palette.hidePopover)palette.hidePopover();
  palette.hidden=true;highlightButton.setAttribute('aria-expanded','false');
 }
 highlightButton.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')e.preventDefault()});
 document.addEventListener('pointerdown',event=>{if(!palette.hidden&&!palette.parentElement.contains(event.target))closePalette()},true);
 document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!palette.hidden){event.preventDefault();event.stopImmediatePropagation();closePalette();highlightButton.focus({preventScroll:true})}
 },true);
 window.addEventListener('resize',closePalette);
 documentToolFields.addEventListener('scroll',closePalette);
 documentTools.addEventListener('toggle',()=>{if(!documentTools.open&&documentTools.contains(palette))closePalette()});
 const annotationTools=make('div','reader-ordered-annotations study-tool-group'),documentGroup=make('div','reader-ordered-document study-tool-group');
 annotationTools.setAttribute('role','group');annotationTools.setAttribute('aria-label','주석');
 documentGroup.setAttribute('role','group');documentGroup.setAttribute('aria-label','문서 관리');
 const editTools=[undoEdit,redoEdit,root.querySelector('.reader-highlight-tools'),sticky,typewriter,savedAnnotations];
 annotationTools.append(...editTools);
 documentGroup.append(viewModes);
 fileActions.setAttribute('role','group');fileActions.setAttribute('aria-label','책갈피 및 파일');
 bookmarkButton.before(fileActions);
 fileActions.append(shadowToggle,bookmarkButton,downloadDocument,saveDocument);
 viewActions.prepend(annotationTools,documentGroup);viewActions.append(readingMore);
 quickToolbar=createStudyToolOverflow({host:quickStrip,enabled:()=>pages.length>0&&!compactStudyMedia.matches,items:[...editTools.map(node=>({node,width:44})),{node:viewModes,width:()=>fontField.details.hidden?44:94,gapBefore:10}]});
 function paintEditHistory(){
  const locked=annotationBusy||!documentId||pdfStickyEditing(pdfPane);
  undoEdit.disabled=locked||!editUndo.length;
  redoEdit.disabled=locked||!editRedo.length;
 }
 function paintSavedEdit(result){
  if(result.group==='page_notes'||Array.isArray(result.page_notes)){
   const affected=new Set((result.changes||[]).flatMap(delta=>[delta.before?.page,delta.after?.page]).filter(Boolean));
   pageNotes=result.page_notes||[];
   if(affected.size)for(const n of affected)paintPageNotes(n);else paintPageNotes();
   paintAnnotations(false);
  }else{const next=result.annotations||[];if(JSON.stringify(next)!==JSON.stringify(annotations)){annotations=next;paintAnnotations()}}
 }
 async function saveReaderEdit(action,data,{history=true}={}){
  if(!documentId||annotationBusy||!visible())return false;
  const id=documentId,identity=qaIdentity(),generation=editGeneration,valid=()=>id===documentId&&identity===qaIdentity()&&generation===editGeneration&&visible();
  const signature=JSON.stringify({action,...data,id});
  const mutation_id=pendingEdit?.signature===signature?pendingEdit.token:studyMutationId();
  pendingEdit={signature,token:mutation_id};annotationBusy=true;paintEditHistory();paintButtons();
  try{
   const result=await retryStudySave(()=>api('reader/library',{action,...data,id,mutation_id},undefined,{bookingMessage:false}),valid);
   if(!result||!valid())return false;
   pendingEdit=null;paintSavedEdit(result);
   if(history&&result.changes?.length){editUndo.push({group:result.group,changes:result.changes});if(editUndo.length>30)editUndo.shift();editRedo=[]}
   // Saving a sticky must never add a row above the line being read.
   report('저장되었습니다.',pdfStickyEditing(pdfPane)||action==='page_note'&&data.kind==='note'?'note-saved':null);
   if(action==='page_note'&&data.kind==='note'){
    const savedId=data.note_id||result.changes?.[0]?.after?.id;
    return pageNotes.find(note=>note.id===savedId)||false;
   }
   return true;
  }catch(e){if(valid()){if(e.httpStatus&&e.httpStatus<500&&![408,429].includes(e.httpStatus))pendingEdit=null;report(e.message+' · 저장되지 않았거나 응답을 확인하지 못했습니다. 다시 시도해 주세요.')}return false}
  finally{if(generation===editGeneration){annotationBusy=false;paintEditHistory();paintButtons()}}
 }
 async function replayEdit(redo){
  const from=redo?editRedo:editUndo,to=redo?editUndo:editRedo,item=from.at(-1);if(!item||annotationBusy||pdfStickyEditing(pdfPane))return;
  stop();setPlacement('');setHighlightMode('');setAreaMode('');documentTools.open=false;
  const changes=redo?item.changes:item.changes.map(({before,after})=>({before:after,after:before}));
  const generation=editGeneration;if(await saveReaderEdit('restore_edit',{group:item.group,changes},{history:false})&&generation===editGeneration){from.pop();to.push(item);paintEditHistory()}
 }
 function changePageNote(action,data){return saveReaderEdit(action,data)}
 document.addEventListener('keydown',event=>{
  if(!visible()||event.target.closest('input,textarea,select,[contenteditable],.pdf-typewriter-editor,.pdf-annotation-editor,dialog'))return;
  if(event.key==='Escape'){setPlacement('');setHighlightMode('');setAreaMode('');return}
  if((event.ctrlKey||event.metaKey)&&!event.altKey&&['z','y'].includes(event.key.toLowerCase())&&documentId){
   const redo=event.key.toLowerCase()==='y'||event.shiftKey;
   if((redo?editRedo:editUndo).length){event.preventDefault();void replayEdit(redo)}
  }
 });
 function paintNoteActions(){
  const editing=pdfStickyEditing(pdfPane);
  // Controls whose enabled state is managed independently (quota, playback,
  // saving) keep that state while the original and zoom remain interactive.
  for(const control of [sticky,typewriter,textToggle,$r('readerLibraryOpen')])control.disabled=editing;
  for(const control of [areaTools,addMenu,shadowToggle,highlightButton,palette,$r('readerOcr'),saveDocument,downloadDocument])control.inert=editing;
  savedAnnotations.disabled=!documentId||editing;
  paintEditHistory();paintButtons();
 }
 function editPageNote(n,index,mode,marker){
  if(annotationBusy||areaBusy||mode==='preview'&&(placement||areaMode||highlightMode))return;
  const id=documentId,identity=qaIdentity(),overlay=noteOverlay(n.page);
  // If a create response was lost, recover the original ID with the same
  // receipt before sending any newer draft. Never create a second marker.
  let unconfirmed=null;
  async function savePageNote({id:noteId,created,...position}){
   if(unconfirmed){
    const prior=await changePageNote('page_note',unconfirmed);
    if(!prior){if(!pendingEdit)unconfirmed=null;return false}
    unconfirmed=null;
    if(prior.text===position.text)return prior;
    noteId=prior.id;
   }
   const data={...position,page:n.page,kind:n.kind,...(noteId?{note_id:noteId}:{})};
   const result=await changePageNote('page_note',data);
   if(!result&&pendingEdit&&!noteId&&n.kind==='note')unconfirmed=data;
   return result;
  }
  openPdfAnnotationEditor({note:n,mode,marker,surface:overlay,preferenceKey:'blissful-note-size:'+identity,words:()=>overlay?.pdfWordGeometry||[],
   otherNotes:()=>pageNotes.filter(other=>other.page===n.page&&other.id!==n.id),
   isCurrent:()=>!!id&&id===documentId&&identity===qaIdentity()&&visible(),
   onOpen:()=>{setPlacement('');setHighlightMode('');setAreaMode('');stop()},
   onReady:paintNoteActions,onClose:paintNoteActions,
   onSave:savePageNote,
   onDelete:n.id||n.kind==='note'?(saved=n)=>changePageNote('delete_page_note',{note_id:saved.id}):null,
   errorMessage:()=>status.textContent});
 }
 async function openSavedPageNote(note){
  const id=documentId,identity=qaIdentity(),index=pages.findIndex(p=>p.page===note.page);
  if(!id||index<0||!visible())return;
  rememberReadingPosition(index,0);setAnnotationsOpen(false);pdfVisible=true;go(index,false,false);
  if(pdfActive)await queueOriginal(pdfActive,pdfKey);
  if(id!==documentId||identity!==qaIdentity()||!visible()||page()?.page!==note.page)return;
  const overlay=noteOverlay(note.page);
  if(!overlay){report('원본 페이지를 먼저 불러와 주세요.');return}
  editPageNote(note);
 }
 pdfImages.addEventListener('click',e=>{
  if(!placement||!visible()||e.target.closest('button,dialog,textarea,.pdf-typewriter-editor'))return;const figure=e.target.closest('[data-page]'),overlay=figure?.querySelector('.reader-pdf-overlay');if(!overlay)return;
  const rect=overlay.getBoundingClientRect();if(!rect.width||!rect.height)return;
  const point=pdfNormalizedPoint(overlay,e),x=Math.min(.98,point.x),y=Math.min(.98,point.y);
  e.preventDefault();e.stopPropagation();editPageNote({page:Number(figure.dataset.page),kind:placement,x,y});
 },true);
 async function openDocumentEdit(){
  if(!visible()||!documentId||!file||busy)return;const id=documentId,identity=qaIdentity();stop();await savePosition();if(!visible()||id!==documentId||identity!==qaIdentity())return;
  const d=make('dialog','reader-edit-dialog reader-word-editor'),form=make('form'),ed=make('div','rich-editor'),bar=make('div','rich-toolbar'),msg=make('p','message'),save=submitButton(sample?'샘플 편집본 저장':'새 DOCX 편집본 저장');
  ed.contentEditable='true';ed.setAttribute('role','textbox');ed.setAttribute('aria-label','문서 편집 내용');ed.setAttribute('aria-multiline','true');ed.spellcheck=true;
  if(editRich)ed.replaceChildren(richFragment(editRich));else ed.textContent=pages.map(p=>p.text).join('');
  const selection=richSelection([ed],()=>d.open&&id===documentId&&identity===qaIdentity());
  for(const event of ['focus','blur','keyup','mouseup','touchend','input'])ed.addEventListener(event,selection.save);
  const cmd=(name,value)=>{if(selection.restore()){document.execCommand(name,false,value);selection.save()}};
  const rows=richToolRows(bar);
  function control(label,name,values){const s=make('select');s.setAttribute('aria-label',label);s.title=label;for(const [v,t] of values)s.append(new Option(t,v));s.onpointerdown=selection.save;s.onchange=()=>cmd(name,s.value);rows.primary.append(s)}
  function action(label,name,aria,row){const b=button(label,'secondary',()=>cmd(name));b.setAttribute('aria-label',aria);b.title=aria;b.onmousedown=e=>{selection.save();e.preventDefault()};row.append(b);return b}
  control('글꼴','fontName',richFonts.slice(0,7).map(v=>[v,richFontLabel(v)]));control('글자 크기','fontSize',richSizes.map((v,i)=>[String(i+1),v+' px']));
  for(const [label,name,aria] of [['↶','undo','실행 취소'],['↷','redo','다시 실행']])studyIcon(action(label,name,aria,rows.primary),name,aria);
  for(const [label,name,aria] of [['B','bold','굵게'],['I','italic','기울임'],['U','underline','밑줄']])action(label,name,aria,rows.format).dataset.richMark=name;
  for(const [label,command,initial] of [['글자색','foreColor','#26242f'],['형광펜 색','hiliteColor','#fff1a8']])rows.format.append(richColorTool({label,command,initial,save:selection.save,apply:value=>cmd(command,value)}));
  ed.addEventListener('paste',e=>{e.preventDefault();selection.save();if(selection.restore()){insertPlainText(e.clipboardData.getData('text/plain'));selection.save()}});
  form.append(make('h2','','문서 편집'),make('p','tiny',sample?'미리보기에서만 편집본을 보관해요.':'새 DOCX 편집본으로 저장합니다. 원본 표·그림·복잡한 배치는 유지되지 않을 수 있습니다.'),bar,ed,msg,save,button('취소','secondary',()=>d.close()));
  form.onsubmit=async e=>{e.preventDefault();if(!d.open||!visible()||id!==documentId||identity!==qaIdentity()||save.disabled)return;save.disabled=true;try{const result=await api('reader/library',{action:'save_edit',id,text:ed.innerText,rich:sanitizedRichHtml(ed.innerHTML,false)});if(id!==documentId||identity!==qaIdentity()||!visible())return;d.close();await libraryAction('open',{id:result.id})}catch(e){msg.textContent=e.message;save.disabled=false}};
  d.append(form);showTemporaryDialog(d);ed.focus()
 }
 const highlightColors=['yellow','green','pink','blue'];
 const annotationColor=a=>highlightColors.includes(a.color)?a.color:'yellow';
 const noteTextColors=[['black','기본'],['blue','파랑'],['green','초록'],['red','빨강'],['purple','보라']];
 const noteTextColor=a=>noteTextColors.some(([color])=>color===a?.note_color)?a.note_color:'black';
 function annotationNoteText(a){const text=make('p','reader-note-text',a.note);text.dataset.noteColor=noteTextColor(a);return text}
 function addPdfBands(entries,color,overlay,preview=false){
  const boxes=entries.map(w=>pdfWordGeometry(w.span,w.start,w.end)),fragment=document.createDocumentFragment();
  for(const rect of pdfSelectionBands(boxes)){
   const band=make('div',preview?'reader-pdf-selection-band':'reader-pdf-mark-band');band.setAttribute('aria-hidden','true');
   if(!preview)band.dataset.color=color;
   Object.assign(band.style,{left:rect.left*100+'%',top:rect.top*100+'%',width:(rect.right-rect.left)*100+'%',height:(rect.bottom-rect.top)*100+'%'});
   fragment.append(band);
  }
  overlay.prepend(fragment);
 }
 let previewWords=[];
 function clearPdfSelection(){previewWords=[];pdfImages.querySelectorAll('.reader-pdf-selection-band').forEach(b=>b.remove())}
 function paintPdfSelection(entries){
  if(entries.length===previewWords.length&&entries.every((span,i)=>span===previewWords[i]))return;
  clearPdfSelection();previewWords=entries.slice();const byOverlay=new Map();
  for(const span of entries){
   if(!span.classList.contains('reader-pdf-word'))continue;
   const overlay=span.parentElement;
   if(!byOverlay.has(overlay))byOverlay.set(overlay,[]);
   const start=Number(span.dataset.originalOffset);byOverlay.get(overlay).push({span,start,end:start+span.textContent.length});
  }
  for(const [overlay,items] of byOverlay)addPdfBands(items,null,overlay,true);
 }
 function pdfSelectionEntries(){
  const sel=window.getSelection();if(!sel?.rangeCount||sel.isCollapsed||!pdfImages.contains(sel.anchorNode)||!pdfImages.contains(sel.focusNode))return [];
  const range=sel.getRangeAt(0);return [...pdfImages.querySelectorAll('[data-original-offset]')].filter(w=>range.intersectsNode(w));
 }
 let selectionFrame=0;
 document.addEventListener('selectionchange',()=>{
  if(!visible()||pdfPane.hidden||selectionFrame||markingGesture)return;
  selectionFrame=requestAnimationFrame(()=>{
   selectionFrame=0;if(!visible()||pdfPane.hidden||markingGesture||editingLocked())return;
   const entries=pdfSelectionEntries();
   // Native selection handles on mobile can change the range after pointerup.
   if(entries.length)originalRange(entries,false,true);
  });
 });
 pdfImages.addEventListener('pointerdown',e=>{if(!e.shiftKey&&!e.target.closest('button'))clearPdfSelection()});
 // Make ranges in source coordinates: relocated PDF words can be non-contiguous
 // in the text stream, so never save unselected intervening labels.
 function originalSelectionRanges(entries){
  if(!entries.length)return [];
  const selected=new Set(entries),ranges=[],selectedPages=new Set(entries.map(span=>Number(span.dataset.physical)));
  for(const [n,words] of originalWords){
   if(!selectedPages.has(n))continue;
   let current=null;
   for(const span of words){
    if(!selected.has(span)){current=null;continue}
    const start=Number(span.dataset.originalOffset),end=start+span.textContent.length;
    if(current)current.end=end;else{current={page:n,start,end};ranges.push(current)}
   }
  }
  ranges.sort((a,b)=>a.page-b.page||a.start-b.start);
  const first=entries[0],n=Number(first.dataset.physical),at=Number(first.dataset.originalOffset);
  const firstIndex=ranges.findIndex(r=>r.page===n&&r.start<=at&&r.end>at);
  if(firstIndex>0)ranges.unshift(...ranges.splice(firstIndex,1));return ranges;
 }
 function markAnnotationSurface(entries,physical,isPdf,ranges){
  const relevant=annotations.filter(a=>a.page===physical);
  for(const a of relevant){
   const matches=entries.filter(w=>a.start<w.end&&a.end>w.start);if(!matches.length)continue;
   const first=matches[0],last=matches.at(-1),color=annotationColor(a);
   for(const w of matches){w.span.classList.add(isPdf||w.span.classList.contains('reader-original-word')?'reader-original-mark':'reader-annotation-mark');w.span.dataset.color=color}
   if(!isPdf&&window.CSS?.highlights&&typeof Highlight!=='undefined'){
    const range=document.createRange();range.setStart(first.span.firstChild,Math.max(0,a.start-first.start));range.setEnd(last.span.firstChild,Math.min(last.end,a.end)-last.start);ranges.get(color).push(range);
   }
   if(a.note)addNoteMarker(first.span,a,isPdf);
  }
 }
 function paintSavedPdfBands(overlay){
  let group=[],color=null;
  const flush=()=>{if(group.length)addPdfBands(group,color,overlay);group=[]};
  for(const span of overlay.querySelectorAll('.reader-pdf-word')){
   const next=span.classList.contains('reader-original-mark')?span.dataset.color:null;
   if(next!==color){flush();color=next}
   if(next){const start=Number(span.dataset.originalOffset);group.push({span,start,end:start+span.textContent.length})}
  }
  flush();
 }
 function paintNewPdfPageAnnotations(physical,overlay){
  if(!annotations.some(a=>a.page===physical))return;
  const entries=(originalWords.get(physical)||[]).map(span=>{const start=Number(span.dataset.originalOffset);return {span,start,end:start+span.textContent.length}});
  markAnnotationSurface(entries,physical,true,null);paintSavedPdfBands(overlay);
 }
 function paintOriginalAnnotations(){
  if(noteMode==='preview')closeNotePopover();
  for(const host of [paper,pdfImages]){
   host.querySelectorAll('.reader-note-marker,.reader-pdf-mark-band').forEach(node=>node.remove());
   host.querySelectorAll('.reader-original-mark,.reader-annotation-mark,.reader-note-anchor').forEach(node=>{node.classList.remove('reader-original-mark','reader-annotation-mark','reader-note-anchor');delete node.dataset.color});
  }
  if(!annotations.length){if(window.CSS?.highlights)for(const color of highlightColors)CSS.highlights.delete('reader-mark-'+color);return}
  const ranges=new Map(highlightColors.map(color=>[color,[]])),sections=new Map();
  for(const span of paper.querySelectorAll('span[data-offset]')){
   const index=Number(span.dataset.section),p=pages[index];if(!p)continue;const start=p.sourceOffset+Number(span.dataset.offset);
   if(!sections.has(p.page))sections.set(p.page,[]);sections.get(p.page).push({span,start,end:start+span.textContent.length});
  }
  for(const [physical,entries] of sections)markAnnotationSurface(entries,physical,false,ranges);
  for(const [physical,entries] of originalWords){
   const mapped=entries.map(span=>{const start=Number(span.dataset.originalOffset);return {span,start,end:start+span.textContent.length}});
   const isPdf=entries[0]?.classList.contains('reader-pdf-word');markAnnotationSurface(mapped,physical,isPdf,ranges);
   if(isPdf)paintSavedPdfBands(entries[0].parentElement);
  }
  if(window.CSS?.highlights&&typeof Highlight!=='undefined')for(const [color,items] of ranges)CSS.highlights.set('reader-mark-'+color,new Highlight(...items));
 }
 function activeOriginalWord(){
  const p=page(),plan=pdfSpeechPlans.get(p);
  if(!p)return null;
  const offset=p.sourceOffset+(atPageStart&&plan?.reordered?plan.sourceAt(0):position);
  return studyWordAt(originalWordIndex.get(p.page)||[],offset)?.span||null;
 }
 function paintOriginalMarks(){
  const word=activeOriginalWord(),changed=word!==activeOriginal;
  if(!changed&&!restoreOriginalScroll)return;
  if(changed){
   activeOriginal?.classList.remove('speech-original-active');
   activeOriginal=word;word?.classList.add('speech-original-active');
  }
  if(!word||pdfPane.hidden)return;
  if(restoreOriginalScroll){
   restoreOriginalScroll=false;
   if(!follow.following&&isStudyPlaybackActive(playingState))follow.returnToTarget();else centerReadingWord(word,pdfPane);
  }else if(!markingGesture)studyFollowPlayback(word,playingState,follow,pdfPane);
 }
 function idleReadingTarget(){
  return pdfPane.hidden?studyWordAt(words,position,true)?.span:activeOriginal?.isConnected?activeOriginal:pdfActive;
 }
 function idleTargetAway(){
  const target=idleReadingTarget(),pane=pdfPane.hidden?paper:pdfPane;
  if(!visible()||!target?.isConnected)return false;
  if(target!==pdfActive)return !studyReadingTargetVisible(target,pane);
  // Word geometry is not loaded, so only a page wholly out of view counts as away.
  const bounds=studyReadingBounds(studyFollowPane(pane)),rect=target.getBoundingClientRect();
  return rect.bottom<=bounds.top||rect.top>=bounds.bottom;
 }
 const returnTarget=createStudyReturnTarget({control:backToReading,follow,
  reading:()=>isStudyPlaybackActive(playingState),ready:()=>pages.length>0,away:idleTargetAway,
  onPaint:reading=>root.classList.toggle('reader-playback-active',reading)});
 function paintFollow(){returnTarget.paint()}
 function centerReadingWord(target,pane){studyScrollTarget(target,pane,{force:true})}
 for(const pane of [paper,pdfPane])pane.tabIndex=0;
 // Capture both inner document scrolling and outer page scrolling in normal mode.
 bindStudyFollowGestures(document,follow,{pane:()=>pdfPane.hidden?paper:pdfPane,active:visible,capture:true,onDetach:()=>{if(visible())restoreOriginalScroll=false}});
 backToReading.onclick=()=>{
  if(!visible())return;
  if(!isStudyPlaybackActive(playingState)){
   if(!pdfPane.hidden&&!activeOriginal?.isConnected){
    restoreOriginalScroll=true;
    if(pdfActive)queueOriginal(pdfActive,pdfKey);
   }
   const target=idleReadingTarget();
   if(target)centerReadingWord(target,pdfPane.hidden?paper:pdfPane);
   returnTarget.returned();readerViewport=captureReaderViewport();return;
  }
  if(!follow.returnToTarget()&&!pdfPane.hidden&&!activeOriginal?.isConnected){
   // Next word geometry may still be loading. Center it when available instead
   // of treating a jump to its page placeholder as the final destination.
   restoreOriginalScroll=true;
   centerReadingWord(pdfActive,pdfPane);
   if(pdfActive)queueOriginal(pdfActive,pdfKey);
  }
  // Do not restore a detached pre-jump resize anchor after the toolbar reflows.
  readerViewport=captureReaderViewport();
 };
 function originalRange(entries,playFrom=false,selectionOnly=false){
  if(!entries.length)return;
  const selectedRanges=originalSelectionRanges(entries),first=entries[0],n=Number(first.dataset.physical),start=Number(first.dataset.originalOffset),range=selectedRanges[0];
  if(!range)return;
  const i=pages.findIndex(p=>p.page===n&&start>=p.sourceOffset&&start<p.sourceOffset+p.text.length);if(i<0)return;
  // A drag selection may be intended for highlighting, not navigation.
  // While reading/paused, leave the source cursor and audio session intact.
  const preserve=!playFrom&&(selectionOnly||highlightMode||pending||speechPlaybackRunning(playingState)||playingState==='paused');
  const resume=!preserve&&moveWordPosition(i,start-pages[i].sourceOffset,{singleWord:playFrom});
  const offset=pages[i].sourceOffset,limit=Math.min(range.end,offset+pages[i].text.length);
  // Non-contiguous PDF text runs can be reordered in the source stream.
  // Copy the visual selection without including unrelated text between runs.
  const text=selectedRanges.length===1?physicalText(n).slice(range.start,range.end):entries.map(word=>word.textContent).join(' ');
  showSelectedRange(text,start-offset,limit-offset,selectedRanges,i);
  pendingUserSelection=!playFrom;if(!preserve)void savePosition();
  if(playFrom){clearPdfSelection();if(resume)void begin(null,true)}
  else paintPdfSelection(entries);
 }
 bindWordGesture(pdfImages,'[data-original-offset]',target=>originalRange([target],true),(selectedEntries)=>{
  const entries=selectedEntries||pdfSelectionEntries();if(entries.length)originalRange(entries);
 });
 function selectPdfView(original){
  if(pdfVisible===original)return;
  if(!original&&!busy&&!savingDrop&&!libraryBusy)resetFileActivity();
  resetSelectionActions();closeNotePopover();pdfVisible=original;paintPdf();resumeOriginalRequests();
  (original?textToggle:pdfToggle).focus({preventScroll:true});
 }
 pdfToggle.onclick=()=>selectPdfView(true);textToggle.onclick=()=>selectPdfView(false);
 function paintAnnotations(repaint=true){
  savedAnnotations.disabled=!documentId||pdfStickyEditing(pdfPane);if(!documentId)setAnnotationsOpen(false);if(repaint){paintOriginalAnnotations();paintOriginalMarks()}if(annotationPanel.hidden)return;annotationList.replaceChildren();
  const q=annotationSearch.value.trim().toLowerCase(),filter=annotationFilter.value;
  const matches=(...values)=>!q||values.some(v=>String(v||'').toLowerCase().includes(q));
  const marks=annotations.filter(a=>(!filter||filter==='highlight'||(filter==='note'?!!a.note:annotationColor(a)===filter))&&matches(a.quote,a.note));
  const notes=pageNotes.filter(n=>(!filter||filter==='note')&&matches(n.text));
  const entries=[...marks.map(a=>({page:a.page,offset:a.start,mark:a})),...notes.map(n=>({page:n.page,offset:0,note:n}))].sort((a,b)=>a.page-b.page||a.offset-b.offset);
  if(!entries.length){annotationList.append(make('p','tiny',annotations.length||pageNotes.length?'검색 조건에 맞는 노트가 없습니다.':'저장된 Notes & Highlights가 없습니다.'));return}
  for(const item of entries){
   const a=item.mark,n=item.note,value=n?n.text:a.quote,kind=n?(n.kind==='type'?'Typewriter':'Sticky Note'):'Highlight';
   const row=make('div','reader-annotation-row'),content=make('div','reader-annotation-content'),actions=make('div','reader-annotation-actions');
   const entry=button('','secondary reader-annotation-entry',()=>n?void openSavedPageNote(n):jumpAnnotation(a));
   entry.append(make('span','reader-annotation-meta',item.page+'쪽 · '+kind),make('span','reader-annotation-excerpt',value.length>160?value.slice(0,160)+'…':value));
   if(n?.kind==='note'){
    entry.setAttribute('aria-label',item.page+'쪽 · Sticky Note: '+value);
    if(n.created){const time=make('time');pdfNoteTime(time,n.created);entry.append(time)}
   }else entry.title=value;
   if(a)entry.dataset.highlightColor=annotationColor(a);
   content.append(entry);if(a?.note)content.append(annotationNoteText(a));
   if(a?.note)actions.append(studyIcon(button('메모 수정','secondary',e=>editNote(a,e.currentTarget)),'edit','메모 수정'));
   const remove=studyIcon(button('삭제','secondary',()=>void (n?changePageNote('delete_page_note',{note_id:n.id}):changeAnnotation('delete_annotation',{annotation_id:a.id}))),'trash','삭제');
   actions.append(remove);row.append(content,actions);annotationList.append(row);
  }
 }
 function jumpAnnotation(a){const i=pages.findIndex(p=>p.page===a.page&&a.start>=p.sourceOffset&&a.start<p.sourceOffset+p.text.length);if(i<0)return;rememberReadingPosition(i,a.start-pages[i].sourceOffset);setAnnotationsOpen(false);go(i,false,false);setPosition(a.start-page().sourceOffset,true);if(!pdfPane.hidden)centerReadingWord(activeOriginal||pdfActive,pdfPane);void savePosition()}
 function changeAnnotation(action,extra){return saveReaderEdit(action,extra)}
 const notePopover=make('div','reader-note-popover');notePopover.hidden=true;if(notePopover.showPopover)notePopover.setAttribute('popover','manual');root.append(notePopover);
 let noteAnchor=null,noteMode='';
 function closeNotePopover(restore=false){const anchor=noteAnchor;if(notePopover.hidePopover&&notePopover.matches(':popover-open'))notePopover.hidePopover();notePopover.hidden=true;notePopover.replaceChildren();noteMode='';noteAnchor=null;if(restore&&anchor?.isConnected)anchor.focus()}
 function openNotePopover(){notePopover.hidden=false;if(notePopover.showPopover&&!notePopover.matches(':popover-open'))notePopover.showPopover();placeNotePopover()}
 function placeNotePopover(){
  if(notePopover.hidden||!noteAnchor?.isConnected)return;
  const rect=noteAnchor.getBoundingClientRect(),width=notePopover.offsetWidth,height=notePopover.offsetHeight;
  notePopover.style.left=Math.max(8,Math.min(rect.left,innerWidth-width-8))+'px';
  notePopover.style.top=Math.max(8,Math.min(rect.bottom+8+height<=innerHeight?rect.bottom+8:rect.top-height-8,innerHeight-height-8))+'px';
 }
 function previewNote(a,anchor){
  if(noteMode==='edit'||!visible())return;noteMode='preview';noteAnchor=anchor;notePopover.setAttribute('role','tooltip');notePopover.replaceChildren(annotationNoteText(a));openNotePopover();
 }
 function addNoteMarker(word,a,isPdf){
  const marker=button('','reader-note-marker',e=>{e.stopPropagation();editNote(a,marker)});
  marker.setAttribute('aria-label','메모 보기 및 수정');marker.dataset.annotationId=a.id;
  marker.addEventListener('pointerenter',()=>previewNote(a,marker));
  marker.addEventListener('focus',()=>previewNote(a,marker));
  for(const type of ['pointerleave','blur'])marker.addEventListener(type,()=>{if(noteMode==='preview'&&noteAnchor===marker)closeNotePopover()});
  if(isPdf){
   Object.assign(marker.style,{left:'calc('+word.style.left+' + '+word.style.width+' - 8px)',top:'max(12px, '+word.style.top+')'});
   word.parentElement.append(marker);
  }else{word.classList.add('reader-note-anchor');word.append(marker)}
 }
 function annotationAnchor(payload){
  if(!pdfPane.hidden){const entries=originalWords.get(payload.page)||[];return entries.find(w=>Number(w.dataset.originalOffset)+w.textContent.length>payload.start)}
  const offset=page()?.sourceOffset||0;return words.find(w=>w.end+offset>payload.start)?.span;
 }
 function editNote(annotation=null,anchor=null){
  if(!annotation?.note)return;
  const id=documentId,identity=qaIdentity();
  noteMode='edit';noteAnchor=anchor||annotationAnchor(annotation)||savedAnnotations;
  const form=make('form'),field=make('textarea','reader-note-text'),color=make('select','reader-note-color'),save=submitButton('저장'),actions=make('div','board-actions');
  field.maxLength=2000;field.rows=4;field.value=annotation?.note||'';field.setAttribute('aria-label','개인 메모');
  color.setAttribute('aria-label','메모 글자색');for(const [value,label] of noteTextColors){const option=make('option','',label);option.value=value;color.append(option)}color.value=noteTextColor(annotation);field.dataset.noteColor=color.value;color.onchange=()=>{field.dataset.noteColor=color.value};
  actions.append(color,save,button('닫기','secondary',()=>closeNotePopover(true)));form.append(field,actions);
  notePopover.setAttribute('role','dialog');notePopover.setAttribute('aria-label','개인 메모');notePopover.replaceChildren(form);openNotePopover();field.focus({preventScroll:true});
  form.onsubmit=async e=>{e.preventDefault();if(id!==documentId||identity!==qaIdentity()){closeNotePopover();return}save.disabled=true;
   if(await changeAnnotation('edit_annotation',{annotation_id:annotation.id,note:field.value,note_color:color.value}))closeNotePopover();
   else save.disabled=false;
  };
 }
 notePopover.addEventListener('keydown',e=>{if(e.key==='Escape'){e.stopPropagation();closeNotePopover(true)}});
 window.addEventListener('resize',placeNotePopover);for(const pane of [paper,pdfPane])pane.addEventListener('scroll',placeNotePopover,{passive:true});
 function highlightSelection(){
  if(!documentId||!selectedHighlightRanges.length){report('원문에서 하이라이트할 단어 또는 구간을 선택해 주세요.');return}
  const ranges=[];
  for(const range of selectedHighlightRanges){
   const source=physicalText(range.page);let start=range.start;
   while(start<range.end){
    let end=Math.min(range.end,start+6000);
    if(end<range.end){const space=source.lastIndexOf(' ',end);if(space>start+3000)end=space+1;if(/[\uD800-\uDBFF]/.test(source[end-1]||''))end--}
    if(source.slice(start,end).trim())ranges.push({page:range.page,start,end});start=end;
   }
  }
  const color=highlightMode;if(!color)return;
  const request=ranges.length===1?changeAnnotation('annotate',{...ranges[0],color}):ranges.length?changeAnnotation('annotate_ranges',{ranges,color}):null;
  if(request)void request.then(saved=>{if(saved){window.getSelection()?.removeAllRanges();selectedHighlightRanges=[];pendingUserSelection=false;clearPdfSelection()}});
 }
 function setHighlightMode(color){
  highlightMode=color;if(!color)markingGesture=false;
  closePalette();
  if(color)highlightButton.dataset.color=color;
  highlightButton.setAttribute('aria-pressed',String(!!color));
  for(const tool of $r('readerHighlightColor').querySelectorAll('button[data-color]'))tool.setAttribute('aria-pressed',String(tool.dataset.color===color));
  root.classList.toggle('reader-highlighting',!!color);paintButtons();
 }
 for(const tool of $r('readerHighlightColor').querySelectorAll('button[data-color]')){
  pdfEditIcon(tool,'highlight',tool.getAttribute('aria-label'));
  tool.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')e.preventDefault()});
  tool.onclick=()=>{
   const color=tool.dataset.color,enable=highlightMode!==color;
   if(palette.contains(document.activeElement))highlightButton.focus({preventScroll:true});
   if(enable){setAreaMode('');setPlacement('');documentTools.open=false}
   setHighlightMode(enable?color:'');
   if(enable&&window.getSelection()?.rangeCount&&!window.getSelection().isCollapsed){
    selectedHighlightRanges=[];
    if(pdfPane.hidden)readTextSelection();else selectedHighlightRanges=originalSelectionRanges(pdfSelectionEntries());
    if(selectedHighlightRanges.length)highlightSelection();
   }else if(enable&&pendingUserSelection&&selectedHighlightRanges.length)highlightSelection();
  };
 }

 let readerUsageTimer=null,readerSaveTimer=null;
 function startReaderTimers(){
  if(readerUsageTimer===null)readerUsageTimer=setInterval(()=>{if(visible())refreshUsage()},60000);
  if(readerSaveTimer===null)readerSaveTimer=setInterval(()=>{if(visible())void savePosition()},15000);
 }
 function stopReaderTimers(){
  clearInterval(readerUsageTimer);clearInterval(readerSaveTimer);readerUsageTimer=readerSaveTimer=null;
 }
 window.addEventListener('focus',refreshUsage);
 async function loadPolicy(){const form=$r('readerPolicyForm'),status=$r('readerPolicyStatus'),id=qaIdentity();form.querySelector('button').disabled=true;status.textContent='';if(id!=='teacher'||local||window.studioStudentPreview)return;try{const policy=await api('admin/reader/policy');if(qaIdentity()!==id||currentStudioView!=='teacherProfile')return;for(const key of ['student_limit','teacher_limit'])form.elements[key].value=policy[key];form.querySelector('button').disabled=false}catch(e){if(qaIdentity()===id)status.textContent=e.message}}
 $r('readerPolicyForm').onsubmit=async e=>{e.preventDefault();if(qaIdentity()!=='teacher'||currentStudioView!=='teacherProfile'||local||window.studioStudentPreview)return;const form=e.currentTarget,submit=form.querySelector('button'),status=$r('readerPolicyStatus');submit.disabled=true;try{await api('admin/reader/policy',{student_limit:Number(form.elements.student_limit.value),teacher_limit:Number(form.elements.teacher_limit.value)});if(qaIdentity()==='teacher')status.textContent='저장했습니다.'}catch(err){if(qaIdentity()==='teacher')status.textContent=err.message}finally{if(qaIdentity()==='teacher')submit.disabled=false}};
 async function openSaved(id,targetPage){
  if(!visible()||!libraryAvailable()||libraryBusy||busy)return;
  const identity=qaIdentity(),current=()=>visible()&&identity===qaIdentity();
  if(id===true){ // The app shortcut knows only that it wants the latest document.
   try{
    const {items}=await api('reader/library');
    if(!current())return;
    id=items.sort((a,b)=>b.accessed-a.accessed)[0]?.id;
   }catch(e){if(current())report(e.message);return}
  }
  // The open route checks ownership and expiry. No list or thumbnails are needed for a known ID.
  if(id&&await libraryAction('open',{id})){
   if(!current()||id!==documentId||!Number.isInteger(targetPage))return;
   const index=pages.findIndex(p=>p.page===targetPage);
   if(index>=0&&index!==pageIndex)jumpToPage(index);
  }else if(current()&&!pages.length&&!library.open){
   setLibraryOpen(true);await refreshLibrary();
   if(id&&current()&&library.open&&!libraryStatus.textContent)libraryStatus.textContent='문서를 열 수 없어요. 문서함에서 확인해 주세요.';
  }
 }
 window.teacherReader={open,openSaved,importFile,loadPolicy,stop(){resetFileActivity();resetSelectionActions();entryDialog.close();titleDialog.close();folderDialog.close();closeReaderMenus();resetReaderFileDrop();closeNotePopover();void savePosition();closeShadow();stop();cancelOriginalRequests();stopReaderTimers()},clear,syncIdentity};
})();
