function openReadAloud(title,text,inlineParent=null,richSource=null,options={}){
 text=String(text||'');if(!text.trim())return;
 const inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'readaloud'),identity=qaIdentity();let dead=false,player=null,readingState='idle',activeTarget=null,lastTarget=null,followEvents=null;
 let seekControl=null;const diaryReader=options.diaryReader===true;const panel=make('div','learning-practice'+(inline?' inline-study read-inline':'')+(diaryReader?' diary-speech-compact':'')),controls=make('div','read-aloud-settings'),actions=make('div','learning-actions'),status=make('p','message');
 status.setAttribute('role','status');
 const liveSource=options.liveSource,wordSource=options.wordSource,source=richSource||make('p','read-aloud-passage',text),{speed,voice,volume}=createStudyAudioSettings();
 for(const [label,el] of [['속도',speed],['음성',voice],['음량',volume]]){const l=make('label','',label);l.append(el);controls.append(l)}
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,false);if(inline&&!options.externalReadingSize&&!wordSource&&!options.hideHeading)panel.append(make('h3','',diaryReader?'Reader':'Read Aloud · 읽어주기'));panel.append(controls);panel.append(actions,status);if(!richSource&&!liveSource&&!wordSource)panel.append(source);(inlineParent||learningBody).append(panel);
 const current=()=>!dead&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||qaIdentity()==='teacher'):epoch===learningEpoch)&&identity===qaIdentity();
 const follow=createStudyReadingFollow({target:()=>activeTarget,enabled:()=>current()&&isStudyPlaybackActive(readingState),onChange:()=>paintFollow()});
 const back=button('읽던 위치로 가기','secondary reader-follow-position',()=>{
  if(!current())return;
  if(isStudyPlaybackActive(readingState)){if(activeTarget)follow.returnToTarget();return}
  if(!lastTarget)return;
  studyScrollTarget(lastTarget,null,{force:true});returnTarget.returned();
 });
 studyIcon(back,'target','읽던 위치로 가기');
 const shown=target=>!!target&&!!studyFollowElement(target)?.isConnected&&!!target.getClientRects().length;
 const returnTarget=createStudyReturnTarget({control:back,follow,
  reading:()=>isStudyPlaybackActive(readingState),
  ready:()=>current()&&shown(isStudyPlaybackActive(readingState)?activeTarget:lastTarget),
  away:()=>!studyReadingTargetVisible(lastTarget),
  // The player can sit in a short panel that scrolls away with its own text.
  onPaint:(reading,available)=>{
   const box=back.closest('.reader-control-dock')?.getBoundingClientRect();
   const reachable=!box||floatingReader===dock||box.bottom>0&&box.top<innerHeight;
   back.classList.toggle('study-return-floating',available&&!reachable);
  }});
 function paintFollow(){returnTarget.paint()}
 function resetFollowing(){followEvents?.abort();followEvents=null;activeTarget=null;follow.resume();paintFollow()}
 function scrollWord(target){
  activeTarget=lastTarget=target;paintFollow();
  studyFollowPlayback(target,readingState,follow);
 }
 const highlight=wordSource?mappedSpeechHighlighter(wordSource,scrollWord):liveSource?visibleSpeechHighlighter(liveSource,text,scrollWord):richSource?richSpeechHighlighter(source,scrollWord):speechHighlighter(source,scrollWord),supported=true;if(richSource&&!liveSource)text=highlight.text||text;
 const resumeSource=!local&&!config.review&&identity.startsWith('student:')&&studioLearningInteractive()?options.resumeSource:null;
 const anchors=resumeSource&&liveSource?.length?StudioReadingPosition.textAnchor(text,liveSource):null;
 const position=StudioReadingPosition.create({text,source:resumeSource,valid:()=>identity===qaIdentity(),
   read:async source=>(await api('learning/position?'+new URLSearchParams(source))).position,
   write:source=>api('learning/position',source,undefined,{keepalive:true}),onRestore:async offset=>{
    if(!current()||!offset)return;
    // A material can have text and an attachment. Only its most recent part
    // may move the viewport; each part still retains its own playback offset.
    const latest=await api('learning/position?'+new URLSearchParams({kind:resumeSource.kind,id:resumeSource.id})).then(r=>r.position).catch(()=>null);
    if(!current()||position.interacted||position.offset!==offset||readingState!=='idle'||latest?.part!==resumeSource.part)return;
    if(anchors)anchors.restore(offset);else studyScrollTarget(highlight.show(offset));
    status.textContent='이전 읽기 위치 복원됨';
   }});
 const manual=anchors?StudioReadingPosition.trackManual({roots:()=>liveSource,active:()=>current()&&readingState==='idle',
   locate:anchors.locate,save:position.update,onGesture:position.ignoreRestore,flush:position.flush}):null;
 const play=speechControlIcon('play','읽어주기',()=>{if(!current()||!player)return;if(!speechPlaybackRunning(player.state)&&inline&&!activateInlineStudy(panel))return;toggleSpeechPlayback(player,()=>{status.textContent='';player.start(text,null,{offset:position.start()})})},true),stop=speechControlIcon('stop','정지',()=>{player?.stop();status.textContent=''});actions.append(play,stop);
 const dock=buildStudyDock('Reader',actions,speed.parentElement,options.settings?.()||[]);
 dock.dataset.studyTitle='Reader · '+title;
 const row=dock.querySelector('.reader-dock-row');
 const dockTitle=row.querySelector('.reader-dock-title');
 if(inline)dockTitle.remove();else dockTitle.title=title;
 const level=make('output','',volume.value+'%');
 volume.addEventListener('input',()=>level.textContent=volume.value+'%');
 volume.parentElement.append(level);
 row.querySelector('.reader-dock-settings').before(voice.parentElement,volume.parentElement,back);
 controls.remove();
 const readingSize=options.externalReadingSize||wordSource?null:studyReadingSizeControl(()=>liveSource?.length?liveSource:[source]);
 if(readingSize){row.insertBefore(readingSize.element,back);readingSize.refresh()}
 seekControl=diarySeekControl(dock,actions);dock.append(status);
 // A narrow player keeps full-size buttons and offers the 10-second steps in its settings.
 const skips=[...actions.querySelectorAll('.speech-skip')],skipTools=make('div','study-skip-tools');
 for(const skip of skips)skip.dataset.speechAction='skip';
 let narrow=false;
 const sizer=typeof ResizeObserver==='function'?new ResizeObserver(()=>{
  const next=dock.clientWidth>0&&dock.clientWidth<376;
  if(next===narrow||!dock.clientWidth)return;
  narrow=next;
  if(narrow){skipTools.append(...skips);studySettingsHost(dock.querySelector('.reader-dock-settings')).prepend(skipTools)}
  else{actions.append(...skips);skipTools.remove()}
 }):null;
 sizer?.observe(dock);
panel.classList.add('reader-panel');if(source.parentNode===panel)source.before(dock);else panel.append(dock);offerStudyDock(dock);
 function paint(state){
  readingState=state;options.onPlaybackState?.(state);
  if(state==='playing'&&activeTarget)studyFollowPlayback(activeTarget,state,follow);
  if(state==='idle'||state==='paused')void position.flush();
  if(state==='idle')resetFollowing()
  else if(!followEvents){followEvents=new AbortController();bindStudyFollowGestures(document,follow,{pane:()=>studyFollowPane(studyFollowElement(activeTarget)),capture:true,signal:followEvents.signal})}
  paintFollow();
  paintSpeechPlaybackButton(play,state);play.disabled=!supported;stop.disabled=state==='idle';}paint('idle');
 if(supported)player=createSelectableSpeech({allowDeviceFallback:false,prefetchAzure:true,onProgress:seekControl?.update,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':'en-US';const all=speechSynthesis.getVoices();u.voice=all.find(v=>v.voiceURI===voice.value)||all.find(v=>v.lang===lang&&v.localService)||all.find(v=>v.lang===lang)||null;u.lang=u.voice?.lang||lang;u.rate=Number(speed.value);u.volume=Number(volume.value)/100;},onState:paint,onWord:pos=>{if(!current())return;if(pos!==null&&pos!==undefined)position.update(pos);if(!highlight.show(pos)){activeTarget=null;paintFollow()}},onNoBoundary:()=>{if(current())status.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onError:()=>{if(current())status.textContent='음성 재생에 실패했습니다. 다른 음성을 선택해 주세요.'}},voice,speed,volume,status);else status.textContent='이 브라우저에서는 읽어주기를 지원하지 않습니다.';seekControl?.bind(player);
 // A saved position decides where reading starts, so only a reader without one fetches ahead.
 if(!resumeSource)setTimeout(()=>{if(current()&&player?.state==='idle')void player.prepare(text)});
 const control={suspend(){void position.flush();player?.stop();resetFollowing();highlight.clear();status.textContent='';undockReader(dock)},dispose(){readingSize?.clear();manual?.dispose();anchors?.dispose();returnTarget.dispose();sizer?.disconnect();void position.flush();dead=true;undockReader(dock);player?.dispose?player.dispose():player?.stop();resetFollowing();highlight.clear();releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;
}
// Read-only sources mount a single player on demand and release it on close.
let passagePlayerId=0;
function passagePractice(title,roots,options={}){
 const owner=qaIdentity(),wrap=make('div','source-study-tools'),bar=make('div','source-study-actions'),tools=make('div','source-study-player');
 tools.id='passage-player-'+(++passagePlayerId);
 const canShadow=options.shadowing!==false;
 const controls=studyPracticeControls(tools,options.selectionRoots||(()=>roots),render,{shadowing:canShadow});
 const {launcher,close}=controls;
 let panel=null;
 const current=()=>wrap.isConnected&&!wrap.hidden&&owner===qaIdentity()&&(owner==='teacher'||canUseVocabulary())&&(!options.isCurrent||options.isCurrent());
 function reset(){
  disposeInlineStudy(tools);tools.replaceChildren();panel=null;
  options.group?.release(wrap);
 }
 function render(next,selected,previous){
  if(!next){reset();return}
  if(!current())return false;
  options.prepare?.();
  const source=roots.filter(node=>node.isConnected&&!node.hidden);
  const visible=source.map(root=>root.matches('textarea,input')?root.value:root.innerText||root.textContent).join('\n\n').trim();
  const passage=options.text?.()??visible;
  if(!passage.trim())return false;
  if(previous)reset();
  options.group?.activate(wrap);
  if(next==='Reader'){
   openReadAloud(title,passage,tools,null,{liveSource:source,diaryReader:true,hideHeading:true,isCurrent:current,...options.reader});
  }else{
   const target=selected||options.shadowText||passage;
   panel=openPractice(title,target,selected?[]:options.examples||[],false,true,tools,null,true,null,{
    liveSource:target===visible?source:null,hideHeading:true,seek:!!options.seek,externalReadingSize:!!options.externalReadingSize,isCurrent:current
   });
   if(options.edit)tools.append(button('연습 문장 편집','secondary',()=>{
    if(!current()||!canUseVocabulary())return;
    close();options.edit(target);
   }));
  }
  if(canShadow)mountStudyModeAction(tools,controls,next);
 }
 wrap.closePractice=close;
 wrap.pronounce=()=>{
  if(!current())return;
  controls.startShadowing();
  panel?.playExpression?.();
 };
 wrap.setDisabled=disabled=>{launcher.disabled=disabled&&!controls.mode};
 wrap.setPracticeHidden=hidden=>{if(hidden)close();launcher.hidden=hidden};
 bar.append(launcher);
 wrap.append(bar,tools);return wrap;
}
// Related passages share one active player. Folding a different section
// must leave the current one alone.
function passagePracticeGroup(onStart){
 let active=null;
 function stop(scope){
  if(active&&(!scope||scope.contains(active)))active.closePractice();
 }
 return {
  stop,
  activate(tools){stop();onStart?.();active=tools},
  release(tools){if(active===tools)active=null}
 };
}
function speakingPassages(valid){
 const group=passagePracticeGroup(()=>{
  for(const audio of document.querySelectorAll('audio'))audio.pause();
 });
 function mount(heading,source,{title=heading?.textContent,save=true,origin=notebookOrigin('manual'),...options}={}){
  const study=passagePractice(title,[source],{
   ...options,group,seek:true,reader:{externalReadingSize:true},isCurrent:valid
  });
  study.classList.add('speaking-passage');
  if(save&&canUseVocabulary()&&studioLearningInteractive()){
   const row=make('div','speaking-passage-heading');
   heading.before(row);row.append(heading);
   source.after(notebookSelectionTools([source],origin,{
    bookmarkHost:row,wholePost:source.textContent.trim()
   }),study);
  }else source.after(study);
  return study;
 }
 return {stop:group.stop,mount};
}
function notebookPractice(title,expression,examples=[]){
 const text=expression.textContent;
 const wrap=passagePractice(title,[expression],{examples,isCurrent:()=>!expression.hidden&&canUseVocabulary()});
 wrap.classList.add('notebook-practice');
 expression.classList.add('notebook-pronounce');expression.tabIndex=0;
 expression.setAttribute('role','button');expression.title='발음 듣기';
 expression.setAttribute('aria-label',text+' · 발음 듣기');
 expression.addEventListener('click',()=>{
  if(window.getSelection()?.toString()&&window.getSelection().containsNode(expression,true))return;
  wrap.pronounce();
 });
 expression.addEventListener('keydown',event=>{
  if(event.key==='Enter'||event.key===' '){event.preventDefault();if(!event.repeat)wrap.pronounce()}
 });
 return wrap;
}
// A single deliberate expansion for long text. Study tools expand the same
// DOM source before reading it; folding closes any active embedded player.
function expandableStudyText(root,container,{minLength=420,close=()=>{},card}={}){
 // Only the view is folded. The full text stays in the page. A shared journal shows short
 // writing whole, with its photos and stickers. Longer writing folds to five lines, with the
 // first photo kept visible on the right.
 if(!root||(!card&&(root.textContent.trim().length<=minLength||root.querySelector('img,video,table'))))return ()=>{};
 let open=false,whole=false,measured='';
 const toggle=button('','study-text-expand',()=>open?fold():expand());
 const first=card&&root.querySelector('img:not([data-journal-sticker],[data-journal-sticker] img)');
 const photo=first?make('img','community-photo-preview'):null;
 if(photo){photo.src=first.src;photo.alt=first.alt;root.before(photo)}
 const preview=on=>{root.classList.toggle('community-text-preview',on);if(photo)photo.hidden=!on};
 function show(){
  preview(!open);
  studioFoldControl(toggle,open);
 }
 function fold(){close();open=false;measured='';show();measure()}
 function expand(){if(!toggle.hidden){open=true;show()}}
 function measure(){
  if(!card||whole||open||!root.clientWidth)return;
  // Measure again only when the available width or the text size changes.
  const size=root.clientWidth+'/'+getComputedStyle(root).fontSize;
  if(size===measured)return;
  measured=size;preview(true);
  toggle.hidden=root.scrollHeight<=root.clientHeight+1;
  preview(!toggle.hidden);
 }
 // The gallery shows each entry whole, as in the writer's own journal.
 expand.showWhole=on=>{
  whole=on;
  if(on){preview(false);toggle.hidden=true}
  else{toggle.hidden=false;fold()}
 };
 container.append(toggle);fold();
 if(card){
  new ResizeObserver(measure).observe(root);
  root.addEventListener('click',event=>{
   if(toggle.hidden||!root.classList.contains('community-text-preview')||getSelection()?.toString()||event.target.closest('a,button,input,select'))return;
   expand();
  });
 }
 return expand;
}
function startRecordingClock(status,seconds=30){const started=performance.now();const format=s=>String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');const update=()=>{const s=Math.min(seconds||Infinity,Math.floor((performance.now()-started)/1000));status.textContent='녹음 중 · '+format(s)+(seconds?' / '+format(seconds):'');if(seconds)status.style?.setProperty('--recorded',s/seconds);};update();return setInterval(update,200);}
// Each practice surface owns one capture. Late permission grants and delayed
// stop events must never touch a replacement recording or another owner's UI.
// A caller that records many times can lend one microphone stream instead of asking again.
function createStudyRecorder(status,{durationMs=29000,clockSeconds=30,onError,onStream,
 openStream=()=>navigator.mediaDevices.getUserMedia({audio:true}),
 closeStream=stream=>stream.getTracks().forEach(track=>track.stop())}={}){
 let active=null;
 function release(session){
  if(active===session)active=null;
  clearTimeout(session.timer);
  clearInterval(session.clock);
  if(status?.dataset)delete status.dataset.recording;
  if(session.stream)closeStream(session.stream);
  session.stream=null;
 }
 function stop(){
  if(active?.recorder?.state==='recording')active.recorder.stop();
 }
 function dispose(){
  const session=active;
  if(!session)return;
  active=null;
  try{if(session.recorder?.state==='recording')session.recorder.stop()}
  finally{release(session)}
 }
 async function start(valid,prepare,finish){
  if(active)return false;
  const session=active={};
  try{
   if(globalThis.studioSampleSession){
    if(!valid()){release(session);return false}
    prepare();
    session.recorder=studioSampleRecorder(status,(blob,duration)=>{
     if(active!==session)return;
     release(session);if(valid())finish(blob,duration);
    });
    session.timer=setTimeout(()=>{if(active===session)stop()},durationMs);
    return true;
   }
   session.stream=await openStream();
   if(active!==session||!valid()){release(session);return false}
   prepare();
   const chunks=[],recorder=session.recorder=new MediaRecorder(session.stream);
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   if(onError)recorder.onerror=()=>{if(active!==session)return;release(session);onError();};
   recorder.onstop=()=>{
    if(active!==session)return;
    release(session);
    finish(new Blob(chunks,{type:recorder.mimeType}),Date.now()-started);
   };
   const started=Date.now();
   recorder.start();
   if(status?.dataset&&clockSeconds)status.dataset.recording='true';
   session.clock=startRecordingClock(status,clockSeconds);
   onStream?.(session.stream);
   session.timer=setTimeout(()=>{if(active===session)stop()},durationMs);
   return true;
  }catch(error){
   const current=active===session;
   release(session);
   if(current)throw error;
   return false;
  }
 }
 return {start,stop,dispose,get state(){return active?.recorder?.state},get capturing(){return !!active?.recorder}};
}

function paintRecordButton(b,recording=false,again=false){b.classList.add('practice-record');b.dataset.recording=recording?'true':'false';const label=recording?'녹음 종료':again?'다시 녹음':'녹음';b.replaceChildren(make('span','practice-record-label',label));b.setAttribute('aria-label',label);b.title=label;}
function pronunciationBand(n){if(typeof n!=='number'||!Number.isFinite(n))return null;return n>=95?0:n>=85?1:n>=75?2:n>=60?3:n>=40?4:5;}
const pronunciationComments=[
 ['Excellent!','매우 자연스러운 발음이에요.','말의 흐름이 매우 자연스러워요.','원문을 매우 충실하게 읽었어요.'],
 ['Very good!','발음이 명확해요.','말의 흐름이 명확하고 매끄러워요.','원문을 대부분 정확히 읽었어요.'],
 ['Good effort!','조금만 다듬으면 더 자연스러워요.','조금만 다듬으면 더 매끄럽게 읽을 수 있어요.','원문과 비교하며 빠진 부분을 확인해 보세요.'],
 ['Keep practicing!','해당 단어의 발음을 다시 연습해 보세요.','문장을 의미 단위로 나누어 다시 읽어 보세요.','빠뜨린 단어를 확인하고 문장을 다시 읽어 보세요.'],
 ['Needs more practice','원어민 음성을 천천히 듣고 따라 해 보세요.','원어민 음성을 천천히 듣고 말의 흐름을 따라 해 보세요.','원문을 한 문장씩 확인하며 읽어 보세요.'],
 ['Try again','음절을 나누어 천천히 발음해 보세요.','짧은 구절로 나누어 천천히 다시 읽어 보세요.','원문을 한 단어씩 확인하며 다시 읽어 보세요.']
];
function groupedPronunciationTips(tips){const groups=new Map(),other=[];for(const value of tips||[]){const text=String(value).replace(/\s*\(\s*\d+(?:\.\d+)?\s*\/\s*100\s*\)/g,'');const ix=text.indexOf(' — ');if(ix<0){if(!other.includes(text))other.push(text);continue}const names=text.slice(0,ix).trim(),advice=text.slice(ix+3).trim();if(!groups.has(advice))groups.set(advice,new Set());for(const name of names.split(',').map(x=>x.trim()).filter(Boolean))groups.get(advice).add(name)}return [...Array.from(groups,([advice,names])=>Array.from(names).join(', ')+' — '+advice),...other]}
function renderPronunciationFeedback(feedback,data,previous,actions=null){
 feedback.replaceChildren();if(!actions)feedback.append(make('h3','','발음 피드백'));feedback.classList.add('pronunciation-results');

 const metrics=data.metrics||{},summary=make('div','pronunciation-summary'),details=make('details','pronunciation-details'),detailList=make('div','pronunciation-detail-list');
 details.append(make('summary','','평가 자세히 보기'),detailList);
 for(const [key,label,column] of [['accuracy','발음 정확도',1],['fluency','유창성',2],['completeness','완성도',3]]){
  const band=pronunciationBand(metrics[key]);if(band===null)continue;const comment=pronunciationComments[band],row=make('div','pronunciation-comment');
  row.dataset.band=String(band);row.append(make('span','pronunciation-label',label),make('span','pronunciation-band',comment[0]));summary.append(row);
  const detail=make('div','pronunciation-metric-detail');detail.append(make('span','pronunciation-label',label),make('p','',comment[column]));detailList.append(detail);
 }
 if(summary.children.length)feedback.append(summary);
 const before=pronunciationBand(previous?.accuracy),after=pronunciationBand(metrics.accuracy);
 if(before!==null&&after!==null){const text=after<before?'이전보다 발음이 좋아졌어요.':after===before?'이전과 비슷한 발음 수준을 유지하고 있어요.':'이번에는 발음이 이전보다 덜 명확하게 인식됐어요.';feedback.append(make('p','pronunciation-comparison',text))}
 const tips=groupedPronunciationTips(data.tips);
 // The Reader's selected word has one compact action row, shared by all tips.
 let selectedWord='',selectionLabel=null,listenWord=null;
 const wordButtons=[];
 if(actions){
  const wordTools=make('div','pronunciation-word-tools');wordTools.hidden=true;
  selectionLabel=make('strong','pronunciation-selected-word');
  listenWord=button('듣기','secondary compact-action',()=>selectedWord&&actions.listen(selectedWord));
  studyIcon(listenWord,'play','선택 단어 듣기');
  wordTools.append(selectionLabel,listenWord);
  if(actions.save)wordTools.append(notebookDialogButton('vocab',()=>selectedWord&&actions.save(selectedWord)));
  feedback.append(wordTools);
  function chooseWord(word,kind){
   selectedWord=word;selectionLabel.textContent=word;
   for(const b of wordButtons)b.setAttribute('aria-pressed',String(b.dataset.word===word&&b.dataset.kind===kind));
   wordTools.hidden=false;actions.locate(word,kind);
  }
  actions={...actions,chooseWord};
 }
 function tipRow(tip,compact){
  const row=make('div','pronunciation-tip'),ix=tip.indexOf(' — ');let advice=tip;
  if(ix>=0){
   const names=tip.slice(0,ix).split(',').map(x=>x.trim()).filter(Boolean),shown=compact?names.slice(0,4):names;advice=tip.slice(ix+3);
   if(actions){
    const kind=advice.startsWith('원문에 없는 단어')?'inserted':advice.startsWith('빠진 단어')?'omitted':'practice';
    row.dataset.kind=kind;row.append(make('span','pronunciation-kind',kind==='inserted'?'추가된 단어':kind==='omitted'?'누락된 단어':'발음 연습'));
    const links=make('div','pronunciation-tip-words');
    for(const word of shown){
     const b=button(word,'pronunciation-word',()=>actions.chooseWord(word,kind));b.dataset.word=word;b.dataset.kind=kind;b.setAttribute('aria-pressed','false');b.title=kind==='inserted'?'원문에 없는 단어':word+' · 원문에서 확인';wordButtons.push(b);links.append(b);
    }
    if(shown.length<names.length)links.append(make('span','tiny','외 '+(names.length-shown.length)+'개'));row.append(links);
   }else row.append(make('p','pronunciation-tip-words',shown.join(' · ')+(shown.length<names.length?' 외 '+(names.length-shown.length)+'개':'')));
  }
  row.append(studioFeedbackNote(advice,'pronunciation-tip-advice',{learning:true}));return row;
 }
 if(tips.length){const focus=studioLearningPoint('Learning Points');focus.classList.add('pronunciation-focus');for(const tip of tips.slice(0,3))focus.append(tipRow(tip,true));feedback.append(focus);
  const remaining=[...tips.slice(0,3).flatMap(t=>{
   const ix=t.indexOf(' — ');if(ix<0)return [];const names=t.slice(0,ix).split(',').map(x=>x.trim());
   return names.length>4?[names.slice(4).join(', ')+t.slice(ix)]:[];
  }),...tips.slice(3)];
  if(remaining.length){const more=make('details','pronunciation-details');more.append(make('summary','','추가 개선 팁 ('+remaining.length+'개)'));for(const tip of remaining)more.append(tipRow(tip,false));feedback.append(more)}
 }
 if(detailList.children.length)feedback.append(details);
 feedback.append(make('p','tiny','자동 평가 결과는 실제 발음과 차이가 있을 수 있습니다.'));
}
function confirmPronunciationTransfer(){return requestStudyNotice('shadowing')}
function openParallelReading(title,text){
 const epoch=learningOpen(title,'practice'),identity=qaIdentity();let dead=false,busy=null,speechEnabled=false,player=null;const rows=[],toolbars=[],chooser=shadowSegmentNavigation('문단');let listeningText='',listeningKey='',highlight=null,highlightOffset=0,selectedRow=null,dock=null,seekControl=null,dockListen=null,dockRecord=null,dockFeedback=null,dockAudio=null;
 const panel=make('div','learning-practice parallel-reading');learningBody.append(panel);const anchor=make('div','reading-anchor');anchor.tabIndex=-1;panel.append(anchor);
 const {speed,volume,voice}=createStudyAudioSettings();
 const speechStatus=make('p','message');const supported=true;
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);
 function current(){return !dead&&epoch===learningEpoch&&identity===qaIdentity()}
 function paint(){chooser.disabled=!!busy;const state=player?.state||'idle';for(const t of toolbars)t.stop.disabled=state==='idle';for(const r of rows)r.update();if(selectedRow&&dockListen){dockRecord.dataset.recording=selectedRow.record.dataset.recording;dockListen.disabled=selectedRow.listen.disabled;paintSpeechPlaybackButton(dockListen,selectedRow.listen.dataset.playbackState==='stopped'?'idle':selectedRow.listen.dataset.playbackState,{play:'듣기'});for(const [proxy,actual] of [[dockRecord,selectedRow.record],[dockFeedback,selectedRow.assess]]){proxy.disabled=actual.disabled;proxy.textContent=actual.textContent;proxy.setAttribute('aria-label',actual.getAttribute('aria-label')||actual.textContent.trim());proxy.title=proxy.getAttribute('aria-label')}dockAudio.disabled=selectedRow.audio.hidden||!!busy;dockAudio.textContent=selectedRow.audio.paused?'녹음 듣기':'녹음 일시정지';}}
 function pauseRecordings(except){for(const r of rows)if(r.audio!==except)r.audio.pause()}
 function speak(t,reader,base,key){if(!supported||busy||!current())return;pauseRecordings();player?.stop();highlight?.clear();highlight=reader;highlightOffset=base;listeningKey=key;listeningText=t;speechStatus.textContent='';player.start(t)}
 if(supported)player=createSelectableSpeech({allowDeviceFallback:true,onProgress:(...args)=>seekControl?.update(...args),synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>configureStudyUtterance(u,voice,speed,volume),onState:paint,onWord:pos=>highlight?.show(pos==null?null:highlightOffset+pos),onNoBoundary:()=>{if(current())speechStatus.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onComplete:()=>{if(current())gardenCredit('listen',listeningText,identity)},onError:()=>{if(current())speechStatus.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,speechStatus);
 function toolbar(top){const box=make('div','passage-toolbar'),actions=make('div','learning-actions');const stop=speechControlIcon('stop','정지',()=>player?.stop());actions.append(stop);box.append(actions);toolbars.push({stop});if(top){const controls=make('div','learning-controls'),sl=make('label','','속도'),vl=make('label','','음량'),el=make('label','','영어 음성');sl.append(speed);vl.append(volume);el.append(voice);controls.append(sl,vl);controls.append(el);box.append(controls);box.append(speechStatus)}return box}
 const legacy=toolbar(true),actions=legacy.querySelector('.learning-actions'),controls=legacy.querySelector('.learning-controls');
 chooser.onchange=()=>{selectedRow=rows[Number(chooser.value)]||null;selectedRow?.mark();paint()};
 dockListen=speechControlIcon('play','듣기',()=>selectedRow?.listen.click());dockRecord=button('녹음','secondary',()=>selectedRow?.record.click());dockFeedback=button('Feedback','secondary',()=>selectedRow?.assess.click());dockAudio=button('녹음 듣기','secondary',()=>{const audio=selectedRow?.audio;if(!audio||audio.hidden)return;if(audio.paused)audio.play().catch(()=>{});else audio.pause();paint()});for(const b of [dockListen,dockRecord,dockFeedback,dockAudio])b.disabled=true;
 for(const b of [dockAudio,dockFeedback])b.dataset.studySecondary='';studyIcon(dockRecord,'mic','녹음');actions.prepend(dockListen);actions.append(dockRecord,dockAudio,dockFeedback);
 dock=buildStudyDock('Shadowing',actions,speed.parentElement,[controls],[chooser,speechStatus]);dock.classList.add('shadow-control-dock');dock.dataset.studyTitle='Shadowing · '+title;seekControl=diarySeekControl(dock);seekControl.bind(player);panel.append(dock);offerStudyDock(dock);
 function chooseRow(entry){dockReader(dock);selectedRow=entry;chooser.value=String(rows.indexOf(entry));paint()}
 const paragraphs=String(text||'').split(/\r?\n\s*\r?\n|\r?\n/).map(p=>p.trim()).filter(Boolean);
 for(const [i,p] of paragraphs.entries()){
  const row=make('section','reading-row'),left=make('div','reading-copy'),right=make('div','shadow-panel');const passage=make('p','learning-passage',p);left.append(make('p','tiny','Paragraph '+(i+1)),passage);right.append(make('h3','','따라 말하기 연습'));row.append(left,right);panel.append(row);
  const partRanges=/[A-Za-z]/.test(p)&&!/[가-힣]/.test(p)?speechSlices(p,500,45):[],parts=partRanges.map(r=>r.text),reader=parts.length?speechHighlighter(passage,target=>studyFollowPlayback(target,player?.state)):null;
  if(!parts.length){right.append(make('p','tiny','영어 연습 문장이 없습니다.'));continue}
  const select=shadowSegmentNavigation('연습 구간',parts.length);right.append(select);
  const audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';audio.volume=Number(volume.value)/100;audio.playbackRate=Number(speed.value);const status=make('p','message'),feedback=make('div','learning-feedback'),actions=make('div','learning-actions');const recorder=createStudyRecorder(status);let recordingPart=0,pending=false;const recordings=new Map();
  const selected=()=>Number(select.value)||0;const state=()=>recordings.get(selected());
  const listen=speechControlIcon('play','듣기',()=>{chooseRow(entry);const t=parts[selected()];const key=i+':'+selected();if(listeningKey===key&&speechPlaybackRunning(player?.state))player.pause();else if(listeningKey===key&&player?.state==='paused')player.resume();else speak(t,reader,partRanges[selected()].start,key)});
  const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(busy||!current())return;chooseRow(entry);if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='HTTPS 및 마이크 권한을 확인해 주세요.';return}busy=entry;pending=true;paint();try{player?.stop();pauseRecordings();if(!await recorder.start(current,()=>{recordingPart=selected();entry.mark()},(blob,elapsed)=>{pending=false;if(busy===entry)busy=null;if(!current())return;const prior=recordings.get(recordingPart);if(prior?.url)URL.revokeObjectURL(prior.url);recordings.set(recordingPart,{blob,url:URL.createObjectURL(blob),previous:prior?.metrics||prior?.previous});if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',parts[recordingPart],identity);status.textContent='';showPart();paint()}))return;pending=false;paint()}catch(e){pending=false;if(busy===entry)busy=null;if(current()){status.textContent='마이크를 사용할 수 없습니다.';paint()}}});
  const assess=button('Feedback','secondary',async()=>{const item=state(),part=selected();if(!item?.blob||!speechEnabled||busy||!current())return;chooseRow(entry);busy=entry;paint();if(!await confirmPronunciationTransfer()||!current()){if(busy===entry)busy=null;if(current())paint();return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(item.blob);if(!current())return;const data=await learningApi('pronunciation',{reference:parts[part],audio:encoded,consent:true});if(!current())return;item.result=data;item.metrics=data.metrics;showFeedback(item);status.textContent=''}catch(e){if(current())status.textContent=e.message}finally{if(busy===entry)busy=null;if(current())paint()}});
  function showFeedback(item){feedback.replaceChildren();if(item?.result)renderPronunciationFeedback(feedback,item.result,item.previous)}
  function showPart(){audio.pause();const item=state();if(item?.url){audio.src=item.url;audio.hidden=false}else{audio.removeAttribute('src');audio.load();audio.hidden=true}showFeedback(item)}
  let markedShadow=null;
  const entry={audio,listen,record,assess,mark(){clearMarkedShadow(markedShadow);markedShadow=markShadowSource([passage],parts[selected()])},update(){const recording=recorder?.state==='recording';select.disabled=!!busy;listen.disabled=!!busy||!supported;record.disabled=!!busy&&!(busy===entry&&recording&&!pending);paintRecordButton(record,recording,!!state()?.blob);paintSpeechPlaybackButton(listen,listeningKey===i+':'+selected()?player?.state||'idle':'idle',{play:'듣기'});assess.disabled=!!busy||!state()?.blob||!speechEnabled;assess.title=speechEnabled?'':'발음 평가 서비스 준비 중';audio.controls=!busy},dispose(){clearMarkedShadow(markedShadow);recorder.dispose();audio.pause();audio.removeAttribute('src');for(const item of recordings.values())if(item.url)URL.revokeObjectURL(item.url);recordings.clear()}};
  rows.push(entry);chooser.setCount(rows.length);if(!selectedRow)selectedRow=entry;select.onchange=()=>{if(busy)return;chooseRow(entry);player?.stop();entry.mark();status.textContent='';showPart();paint()};audio.addEventListener('play',()=>{if(busy){audio.pause();return}chooseRow(entry);player?.stop();pauseRecordings(audio);paint()});audio.addEventListener('pause',paint);audio.addEventListener('ended',paint);actions.append(listen,record,assess);right.append(actions,audio,status,feedback);
 }
 const readDone=make('div','garden-read');readDone.append(button('읽기 완료 ✓','secondary',()=>{gardenCredit('read',text,identity);readDone.querySelector('button').disabled=true}));panel.append(readDone);const bottom=make('div','bottom-tools');bottom.append(button('↑ Move to top','secondary',()=>{learningDialog.scrollTo({top:0,behavior:'smooth'});anchor.focus({preventScroll:true})}));panel.append(bottom);
 volume.oninput=()=>{for(const r of rows)r.audio.volume=Number(volume.value)/100};speed.onchange=()=>{for(const r of rows)r.audio.playbackRate=Number(speed.value)};
 activePractice={dispose(){dead=true;undockReader(dock);player?.dispose?player.dispose():player?.stop();for(const r of rows)r.dispose();releaseVoiceOptions()}};paint();learningApi('pronunciation').then(d=>{if(!current())return;speechEnabled=!!d.enabled;paint()}).catch(()=>{});
}

function sharedRecordingPlayer(parent,itemId,recording){
 if(!recording)return;parent.append(make('p','tiny','Shared recording · '+qaTimestamp(recording.created)),make('p','tiny',recording.reference));const audio=make('audio');audio.controls=true;audio.preload='none';audio.src=window.studioSampleSession?recording.sample_audio:'/api/studio/shared-recording/'+encodeURIComponent(itemId)+'?audio=1&v='+encodeURIComponent(recording.created);audio.setAttribute('aria-label','공유 녹음');parent.append(audio);
}
function studentRecordingShare(panel,item,identity,getBlob,getText,isCurrent){
 const box=make('div','shared-recording-box'),saved=make('div'),status=make('p','message');let busy=false,metadata=null,touched=false;const path='studio/shared-recording/'+encodeURIComponent(item.id);const valid=()=>isCurrent()&&identity===qaIdentity()&&canUseVocabulary()&&panel.isConnected;
 const share=button('녹음 공유','secondary',async()=>{const blob=getBlob(),text=getText();if(!valid()||!blob||busy)return;if(!confirm('이 녹음을 수업 담당자에게 공유할까요? 기존 공유 녹음은 교체되며 언제든지 삭제할 수 있습니다.'))return;busy=true;touched=true;refresh();status.textContent='녹음 저장 중…';try{const encoded=await recordingWav(blob);if(!valid())return;const r=await api(path,{action:'share',consent:true,reference:text,audio:encoded});if(!valid())return;metadata=r.recording;paint();status.textContent='녹음이 공유되었습니다.'}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}});
 function refresh(){share.disabled=busy||!getBlob()||local;share.hidden=!getBlob()}
 function paint(){saved.replaceChildren();if(!metadata)return;sharedRecordingPlayer(saved,item.id,metadata);saved.append(button('공유 녹음 삭제','secondary',async()=>{if(!valid()||busy||!confirm('공유 녹음을 삭제할까요?'))return;busy=true;touched=true;refresh();try{await api(path,{action:'delete'});if(valid()){metadata=null;paint();status.textContent='공유 녹음이 삭제되었습니다.'}}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}}))}
 box.append(make('p','tiny','공유한 녹음만 수업 담당자가 확인할 수 있습니다. 항목당 최신 1개가 저장됩니다.'),share,saved,status);panel.append(box);refresh();if(!local)api(path).then(r=>{if(valid()&&!touched){metadata=r.recording;paint()}}).catch(e=>{if(valid())status.textContent=e.message});return refresh;
}
function openPractice(title,text,examples=[],paragraphMode=false,_reserved=false,inlineParent=null,shareItem=null,shadowByDefault=false,diaryDay=null,options={}){if(paragraphMode)return openParallelReading(title,text);const documentMode=Array.isArray(options.sourceRanges),steps=!documentMode&&!diaryDay,inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'practice'),identity=qaIdentity();let speechReady=false,assessing=false,recorderResultsDisclosure=null;const current=()=>!dead&&identity===qaIdentity()&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||identity==='teacher'):epoch===learningEpoch);let refreshSharedRecording=()=>{};let listeningText='',blob=null,url=null,dead=false,recordingText='',previousAssessments=new Map();const panel=make('div','learning-practice'+(inline?' inline-study shadow-inline':'')+(diaryDay?' diary-speech-compact':'')+(documentMode?' reader-shadow-compact':''));(inlineParent||learningBody).append(panel);if(inline&&!documentMode&&!options.externalReadingSize&&!options.hideHeading)panel.append(make('h3','',diaryDay?'Shadowing':'Shadowing · 듣기 · 녹음 · Feedback'));const source=make('p','learning-passage',text),liveRoots=options.liveSource?.length?options.liveSource:null;if(!liveRoots)panel.append(source);const units=documentMode?options.sourceRanges:practiceUnits(options.selectedText||text,examples,false).flatMap(u=>speechSegments(u.text,150,28).map(t=>({text:t}))),candidates=units.map(u=>u.text);const select=shadowSegmentNavigation('연습 구간',units.length,{compact:documentMode||!!diaryDay});const selectedUnit=()=>units[Number(select.value)],selectedText=()=>selectedUnit()?.text||'';const selectedOffset=()=>documentMode?selectedUnit()?.start??null:null;panel.append(select);const selectedPassage=make('p','learning-selected-passage',liveRoots?'':selectedText());selectedPassage.hidden=true;panel.append(selectedPassage);const scrollWord=target=>studyFollowPlayback(target,player?.state);
 const liveHighlight=visibleSpeechHighlighter(liveRoots||[source],text,scrollWord),sourceReader=liveRoots?null:speechHighlighter(source,scrollWord);let reader=sourceReader,readerBase=0,markedShadow=null;function clearShadowMark(){clearMarkedShadow(markedShadow);markedShadow=null}function markCurrent(){clearShadowMark();markedShadow=markShadowSource(liveRoots||[source],selectedText(),documentMode?text:null,selectedOffset())}function selectReader(t){clearShadowMark();reader?.clear();if(liveRoots||(!String(text).includes(t)&&String(text).replace(/\s/gu,'').includes(t.replace(/\s/gu,'')))){readerBase=0;reader={clear:liveHighlight.clear,show:pos=>liveHighlight.show(pos,t,selectedOffset())};selectedPassage.hidden=true;return}readerBase=String(text).indexOf(t);selectedPassage.hidden=readerBase>=0;if(readerBase>=0)reader=sourceReader;else{readerBase=0;selectedPassage.textContent=t;reader=speechHighlighter(selectedPassage,scrollWord)}}selectReader(selectedText());if(!candidates.length){panel.append(make('p','tiny','영어 문장이 없습니다.'));return}const controls=make('div','learning-controls');const {speed,volume,voice}=createStudyAudioSettings();const vl=make('label','','음량');vl.append(volume);const spl=make('label','','속도');spl.append(speed);controls.append(spl,vl);panel.append(controls);const voiceLabel=make('label','','영어 음성');voiceLabel.append(voice);panel.append(voiceLabel);
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);const status=make('p','message'),actions=make('div','learning-actions'),feedback=make('div','learning-feedback'),audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';const recordingResults=documentMode?make('div','reader-shadow-recording-results'):null,recordingNotice=documentMode?make('p','tiny reader-shadow-recording-notice','임시 녹음 · 구간 이동 또는 닫기 시 삭제'):null;if(recordingResults)recordingResults.hidden=true;
 const feedbackReveal=options.feedbackView?button('결과 보기','secondary',()=>options.feedbackView.reveal()):null;
 const syncFeedbackReveal=()=>{if(feedbackReveal)feedbackReveal.hidden=options.feedbackView.drawer.hidden||options.feedbackView.drawer.open};
 if(feedbackReveal){feedbackReveal.hidden=true;feedbackReveal.setAttribute('aria-controls',options.feedbackView.drawer.id);options.feedbackView.drawer.addEventListener('toggle',syncFeedbackReveal)}function paintRecordingResults(){if(!recordingResults)return;const ready=!!blob?.size&&recorder?.state!=='recording';recordingResults.hidden=!ready;assess.hidden=!ready;audio.hidden=!ready;}function paintPracticeRecord(recording=false,again=false){paintRecordButton(record,recording,again);if(documentMode)record.title=(record.getAttribute('aria-label')||record.textContent)+' · 임시 녹음, 구간 이동 또는 닫기 시 삭제'}function resetFeedback(){feedback.replaceChildren();if(diaryDay)feedback.hidden=true;options.feedbackView?.reset();syncFeedbackReveal();if(diaryDay){feedback.append(make('h3','','Feedback'),studioFeatureDescription('녹음 후 발음 피드백을 누르면 맞춤 발음 피드백을 볼 수 있어요.'))}}resetFeedback();const recorder=createStudyRecorder(status);const speakSupported=true;let player=null,seekControl=null;const listenLabel=steps?'모범 예시 듣기':'듣기',listen=speechControlIcon('play',listenLabel,()=>{if(!player||!current())return;if(!speechPlaybackRunning(player.state)&&player.state==='paused'&&inline&&!activateInlineStudy(panel))return;toggleSpeechPlayback(player,()=>startListening(selectedText()))},steps),stop=speechControlIcon('stop','정지',()=>{if((diaryDay||documentMode)&&recorder?.state==='recording')recorder.stop();player?.stop();if(diaryDay||documentMode)audio.pause()});function paintPlayback(state){stop.disabled=state==='idle'&&!((diaryDay||documentMode)&&recorder?.state==='recording');if(steps)stop.hidden=stop.disabled;paintSpeechPlaybackButton(listen,state,{play:listenLabel});if(state==='playing'&&listeningText===selectedText())void player?.prepare(units[Number(select.value)+1]?.text)}paintPlayback('idle');if(speakSupported)player=createSelectableSpeech({allowDeviceFallback:!!diaryDay||!!options.seek,onProgress:(diaryDay||options.seek)?(...args)=>seekControl?.update(...args):undefined,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>configureStudyUtterance(u,voice,speed,volume),onState:paintPlayback,onWord:pos=>reader.show(pos==null?null:readerBase+pos),onNoBoundary:()=>{if(!dead)status.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onComplete:()=>{if(!dead&&identity===qaIdentity())gardenCredit('listen',listeningText,identity)},onError:()=>{if(!dead)status.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,status);// The model voice of the current segment is fetched ahead of the listen button.
 function prepareSelected(){setTimeout(()=>{if(current()&&player?.state==='idle')void player.prepare(selectedText())})}
 function startListening(t){if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!player){status.textContent='이 브라우저는 영어 음성 재생을 지원하지 않습니다.';return}if(recorder?.state==='recording'||record.disabled)return;audio.pause();status.textContent='';listeningText=t;player.stop();selectReader(t);player.start(t)}select.onchange=()=>{if(!current()||(inline&&!activateInlineStudy(panel)))return;player?.stop();selectReader(selectedText());markCurrent();if(documentMode)dockReader(shadowDock);resetFeedback();if(blob){audio.pause();audio.removeAttribute('src');audio.load();audio.hidden=true;if(url)URL.revokeObjectURL(url);url=null;blob=null;assess.disabled=true;refreshSharedRecording();}paintRecordingResults();if(documentMode)paintPracticeRecord();status.textContent='';prepareSelected()};const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}if(selectedText().length>500){status.textContent='500자 이하 연습 구간을 선택해 주세요.';return}record.disabled=true;select.disabled=true;listen.disabled=true;try{player?.stop();audio.pause();
if(!await recorder.start(current,()=>{recordingText=selectedText();markCurrent()},(recording,elapsed)=>{player?.stop();if(diaryDay||documentMode)stop.disabled=true;voice.disabled=false;if(!current())return;if(url)URL.revokeObjectURL(url);blob=recording;if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',recordingText,identity);url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;if(recorderResultsDisclosure)recorderResultsDisclosure.open=true;paintPracticeRecord(false,true);select.disabled=false;record.disabled=false;listen.disabled=false;assess.disabled=!blob.size||(!diaryDay&&!speechReady);refreshSharedRecording();paintRecordingResults();status.textContent=blob.size?'':'녹음이 비어 있어요. 다시 녹음해 주세요.';resetFeedback()}))return;if(diaryDay||documentMode)stop.disabled=false;refreshSharedRecording();select.disabled=true;listen.disabled=true;voice.disabled=true;paintPracticeRecord(true);record.disabled=false;assess.disabled=true;paintRecordingResults();if(documentMode)resetFeedback();}catch(e){if(current()){status.textContent='마이크를 사용할 수 없습니다.';record.disabled=false;select.disabled=false;listen.disabled=false}}});const assess=button('발음 피드백','secondary speech-feedback-action',async()=>{if(!blob?.size||assessing||recorder?.state==='recording'||(!diaryDay&&!speechReady)||!current()||(inline&&!activateInlineStudy(panel)))return;assessing=true;assess.disabled=true;record.disabled=true;select.disabled=true;if(!await confirmPronunciationTransfer()||!current()){assessing=false;if(current()){assess.disabled=false;record.disabled=false;select.disabled=false}return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(blob);if(!current())return;const data=await learningApi('pronunciation',{reference:recordingText,audio:encoded,consent:true});if(!current())return;speechReady=true;const feedbackActions=options.feedbackView?{
 locate:(word,kind)=>{if(current())options.feedbackView.locate(word,kind,selectedUnit())},
 listen:word=>{if(!current()||assessing||recorder.state==='recording'||record.disabled||(inline&&!activateInlineStudy(panel)))return;audio.pause();player?.stop();clearShadowMark();reader?.clear();reader={clear(){},show(){}};listeningText=word;player?.start(word)},
 save:options.feedbackView.save?word=>{if(current())options.feedbackView.save(word)}:null
}:null;renderPronunciationFeedback(feedback,data,previousAssessments.get(recordingText),feedbackActions);feedback.hidden=false;options.feedbackView?.show(data,selectedUnit());syncFeedbackReveal();previousAssessments.set(recordingText,data.metrics);status.textContent=''}catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}finally{assessing=false;if(current()){assess.disabled=!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);record.disabled=false;select.disabled=false}}});assess.disabled=true;paintPracticeRecord();if(diaryDay){assess.title='녹음한 뒤 사용할 수 있어요.';actions.append(record,stop,listen);(options.feedbackHost||actions).append(assess);}else if(documentMode){actions.append(listen,stop,record);assess.hidden=true;}else{actions.append(listen,record,assess);stop.classList.add('practice-step-stop');}audio.setAttribute('aria-label','내 녹음');panel.append(actions,audio,status);(options.feedbackView?.host||panel).append(feedback);const diaryResults=diaryDay?make('div','learning-actions diary-recording-actions'):null;if(diaryDay){panel.insertBefore(actions,controls);controls.append(speed.parentElement);const toolbar=make('div','diary-playback-toolbar');panel.insertBefore(toolbar,actions);toolbar.append(actions,controls);seekControl=diarySeekControl(toolbar);seekControl.bind(player);panel.insertBefore(audio,status);panel.insertBefore(diaryResults,status);}record.classList.add('diary-record-icon');if(diaryDay&&identity.startsWith('student:')){
 const saveRecording=button('녹음 저장','secondary',async()=>{
  if(!blob||recorder?.state==='recording'||!current())return;
  if(!confirm('이 녹음을 7 Days of Beatitudes에 비공개로 저장할까요?'))return;
  const captured=blob,reference=recordingText;saveRecording.disabled=true;
  try{const encoded=await recordingWav(captured);if(!current()||captured!==blob)return;const d=await studioJsonRequest('student/diary/recordings',{action:'save',day:diaryDay,entry_id:options.diaryEntryId||diaryDay,reference,audio:encoded,consent:true},undefined,{noStore:true,failureMessage:'녹음을 저장하지 못했어요.'});if(current())panel.closest('#studentJournalPage,dialog')?.querySelector('.diary-saved-recordings')?.dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:diaryDay,entry_id:options.diaryEntryId||diaryDay,items:d.items}}));if(current()&&captured===blob){status.textContent='7 Days of Beatitudes에 녹음이 저장되었어요.';saveRecording.dataset.saved='1'}}
  catch(err){if(current())status.textContent=err.message}
  finally{if(current())saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'}
 });
 saveRecording.disabled=true;(diaryResults||actions).prepend(saveRecording);
 let previousBlob=null;refreshSharedRecording=()=>{if(previousBlob!==blob){previousBlob=blob;delete saveRecording.dataset.saved}saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'};
}if(!shadowByDefault&&shareItem&&identity.startsWith('student:'))refreshSharedRecording=studentRecordingShare(panel,shareItem,identity,()=>recorder?.state==='recording'?null:blob,()=>recordingText,current);volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=.8;speed.onchange=()=>audio.playbackRate=Number(speed.value);audio.playbackRate=Number(speed.value);audio.addEventListener('play',()=>{if(inline&&!activateInlineStudy(panel)){audio.pause();return}dockReader(shadowDock);player?.stop()});const shadowDock=diaryDay?panel.querySelector('.diary-playback-toolbar'):make('div','reader-control-dock');shadowDock.classList.add('reader-control-dock','shadow-control-dock');if(documentMode)shadowDock.classList.add('reader-shadow-dock');shadowDock.setAttribute('role','region');shadowDock.setAttribute('aria-label','Shadowing controls');if(!diaryDay)panel.insertBefore(shadowDock,audio);
 const top=make('div','reader-dock-row');shadowDock.prepend(top);if(steps){shadowDock.classList.add('practice-steps');top.append(actions,select,status,stop)}else top.append(select,actions);
 const settings=studyDockSettings(shadowDock,top),settingsHost=studySettingsHost(settings);
 studyIcon(settings.querySelector('summary'),'settings','쉐도잉 재생 설정');settingsHost.append(spl,voiceLabel,vl);
 controls.remove();shadowDock.dataset.studyTitle='Shadowing · '+title;
 const practiceReadingSize=documentMode||options.externalReadingSize?null:studyReadingSizeControl(()=>liveRoots||[source]);
 if(practiceReadingSize){top.insertBefore(practiceReadingSize.element,settings);practiceReadingSize.refresh()}
 // The model voice plays from step 1. The label marks this player as the student's own take.
 if(steps)shadowDock.append(make('p','practice-take-label','내 녹음'),audio);
 if(diaryDay){
  const results=make('details','journal-practice-results'),summary=make('summary','','지난 연습');
  results.append(summary,audio,diaryResults,status);panel.append(results,feedback);
  // Saved takes can collapse. Pronunciation feedback stays outside this disclosure.
  recorderResultsDisclosure=results;
 }
 if(!diaryDay&&options.seek){seekControl=diarySeekControl(shadowDock,documentMode?actions:null);seekControl.bind(player);}
 if(documentMode){
  const pair=make('div','studio-action-group');
  pair.append(assess);
  if(feedbackReveal)pair.append(feedbackReveal);
  recordingResults.append(audio,pair,recordingNotice);
  shadowDock.append(recordingResults,status);
  paintRecordingResults();
 }
 panel.playExpression=()=>{if(current()&&!record.disabled&&recorder.state!=='recording')startListening(text)};
 prepareSelected();
 offerStudyDock(shadowDock);actions.addEventListener('click',e=>{if(e.target.closest('button')&&current()&&(!inline||activeInlineStudy===panel))dockReader(shadowDock)});const control={suspend(){options.feedbackView?.clearMarks();undockReader(shadowDock);player?.stop();reader?.clear();clearShadowMark();audio.pause();if(recorder?.state==='recording')recorder.stop();else if(!recorder.capturing){recorder.dispose();record.disabled=false;select.disabled=false;listen.disabled=false}},dispose(){practiceReadingSize?.clear();dead=true;if(options.feedbackHost)assess.remove();options.feedbackView?.reset();if(feedbackReveal)options.feedbackView.drawer.removeEventListener('toggle',syncFeedbackReveal);feedback.remove();undockReader(shadowDock);player?.dispose?player.dispose():player?.stop();reader?.clear();clearShadowMark();recorder.dispose();audio.pause();audio.removeAttribute('src');if(url)URL.revokeObjectURL(url);releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;if(documentMode)markCurrent();speechReady=false;(inline?inlineAssessment():learningApi('pronunciation')).then(d=>{if(!current())return;speechReady=!!d.enabled;assess.disabled=assessing||!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);if(!speechReady)assess.title='발음 평가 서비스 준비 중'}).catch(()=>{if(current()&&diaryDay){assess.disabled=assessing||!blob?.size||recorder?.state==='recording';assess.title='Feedback을 눌러 발음 평가를 다시 시도해 주세요.'}});return panel;}
