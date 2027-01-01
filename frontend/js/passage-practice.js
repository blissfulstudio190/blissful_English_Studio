// Route shortcuts to a single visible Reader, including lesson dialogs with
// multiple passages. Keep browser Find available outside the reading context.
const passageSearches=new WeakMap();
let passageFindSequence=0,passageSearchOwner=null;
document.addEventListener('keydown',event=>{
 if(event.defaultPrevented||event.isComposing)return;
 const escape=event.key==='Escape';
 if(!escape&&!((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='f'))return;
 if(escape&&!passageSearchOwner)return;
 const docks=visibleStudyDocks().filter(d=>passageSearches.has(d));
 const focused=docks.find(d=>d.contains(event.target));
 const owner=docks.find(d=>passageSearches.get(d)===passageSearchOwner);
 const dock=escape?owner:focused||owner||docks.find(d=>d===floatingReader)||docks.find(d=>{
  const rect=d.getBoundingClientRect();return rect.bottom>0&&rect.top<innerHeight;
 })||(docks.length===1?docks[0]:null);
 passageSearches.get(dock)?.shortcut(event);
});

function openReadAloud(title,text,inlineParent=null,richSource=null,options={}){
 text=String(text||'');if(!text.trim())return;
 const inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'readaloud'),identity=qaIdentity();let dead=false,player=null,readingState='idle',activeTarget=null,lastTarget=null,followEvents=null;
 let seekControl=null;const diaryReader=options.diaryReader===true;const panel=make('div','learning-practice'+(inline?' inline-study read-inline':'')+(diaryReader?' diary-speech-compact':'')),controls=make('div','read-aloud-settings'),actions=make('div','learning-actions'),status=make('p','message');
 status.setAttribute('role','status');
 const liveSource=options.liveSource,wordSource=options.wordSource,source=richSource||make('p','read-aloud-passage',text),{speed,voice,volume}=createStudyAudioSettings();
 for(const [label,el] of [['속도',speed],['음성',voice],['음량',volume]]){const l=make('label','',label);l.append(el);controls.append(l)}
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,false);if(inline&&!options.externalReadingSize&&!wordSource&&!options.hideHeading)panel.append(make('h3','',diaryReader?'Reader':'읽어주기'));panel.append(controls);panel.append(actions,status);if(!richSource&&!liveSource&&!wordSource)panel.append(source);(inlineParent||learningBody).append(panel);
 const current=()=>!dead&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||qaIdentity()==='teacher'):epoch===learningEpoch)&&identity===qaIdentity();
 let finder;
 const follow=createStudyReadingFollow({canAutoResume:()=>!finder?.current,target:()=>activeTarget,enabled:()=>current()&&isStudyPlaybackActive(readingState),onChange:()=>paintFollow()});
 const back=button('이어 읽기','secondary reader-follow-position',()=>{
  if(!current())return;
  if(isStudyPlaybackActive(readingState)){if(activeTarget)follow.returnToTarget();return}
  if(!lastTarget)return;
  studyScrollTarget(lastTarget,null,{force:true});returnTarget.returned();
 });
 studyIcon(back,'target','이어 읽기');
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

 const settings=row.querySelector('.reader-dock-settings');
 const roots=wordSource||liveSource||[source];
 const field=roots.length===1&&roots[0].matches('input,textarea')?roots[0]:null;
 let marked=null;
 finder=createReaderSearch({
  id:'passageFind'+(++passageFindSequence),sections:()=>[{label:title,text}],
  visible:()=>current()&&dock.getClientRects().length,returnFocus:settings.querySelector('summary'),
  onOpen(){
   if(passageSearchOwner&&passageSearchOwner!==finder)passageSearchOwner.showFind(false);
   passageSearchOwner=finder;settings.open=false;position.ignoreRestore();
  },
  onClose(){if(passageSearchOwner===finder)passageSearchOwner=null;follow.check()},
  clear(){
   if(marked&&window.CSS?.highlights?.get('studio-reader-match')===marked)CSS.highlights.delete('studio-reader-match');
   marked=null;
  },
  visit({start,end},play){
   const {actual,positions}=field?{actual:field.value.replace(/\s/gu,'')}:visibleSpeechPositions(roots);
   const compact=value=>value.replace(/\s/gu,'');
   if(actual!==compact(text)){status.textContent='본문이 변경되었습니다. Reader를 다시 열어 주세요.';return}
   follow.detach();
   if(field){
    const base=field.value.indexOf(text);
    if(base<0)return;
    field.setSelectionRange(base+start,base+end);studyScrollTarget(field,null,{force:true});
   }else{
    const from=compact(text.slice(0,start)).length;
    const range=visibleSpeechRange(positions,from,from+compact(text.slice(start,end)).length);
    if(!range)return;
    if(window.CSS?.highlights&&typeof Highlight!=='undefined'){
     marked=new Highlight(range);marked.priority=-1;CSS.highlights.set('studio-reader-match',marked);
    }
    studyScrollTarget(range,null,{force:true});
   }
   if(!play||!player||(inline&&!activateInlineStudy(panel)))return;
   player.stop();position.update(start);follow.resume();status.textContent='';
   player.start(text,null,{offset:start});
  }
 });
 passageSearches.set(dock,finder);
 finder.findToggle.append(make('span','','문서 내 검색'));
 studySettingsHost(settings).append(finder.findToggle);
 dock.append(finder.searchTools);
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
 const control={suspend(){finder.showFind(false);void position.flush();player?.stop();resetFollowing();highlight.clear();status.textContent='';undockReader(dock)},dispose(){finder.showFind(false);passageSearches.delete(dock);readingSize?.clear();manual?.dispose();anchors?.dispose();returnTarget.dispose();sizer?.disconnect();void position.flush();dead=true;undockReader(dock);player?.dispose?player.dispose():player?.stop();resetFollowing();highlight.clear();releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;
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
  options.group?.release(wrap);options.onClose?.();
 }
 function render(next,selected,previous){
  if(!next){reset();return}
  if(!current())return false;
  options.prepare?.();
  const source=roots.filter(node=>node.isConnected&&!node.hidden);
  const visible=source.map(root=>root.matches('textarea,input')?root.value:root.innerText||root.textContent).join('\n\n').trim();
  const passage=options.text?.()??visible;
  if(!passage.trim())return false;
  if(previous){reset();options.prepare?.()}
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
function expandableStudyText(root,container,{minLength=420,close=()=>{}}={}){
 // Only the view is folded. The full text stays in the page.
 if(!root||root.textContent.trim().length<=minLength||root.querySelector('img,video,table'))return ()=>{};
 let open=false;
 const toggle=button('','study-text-expand',()=>open?fold():expand());
 function show(){root.classList.toggle('community-text-preview',!open);studioFoldControl(toggle,open)}
 function fold(){close();open=false;show()}
 function expand(){open=true;show()}
 container.append(toggle);fold();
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
  if(!active&&status?.dataset)delete status.dataset.recording;
  if(session.stream){if(session.trackEnded)for(const track of session.stream.getTracks())track.removeEventListener?.('ended',session.trackEnded);closeStream(session.stream)}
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
   if(onError)recorder.onerror=e=>{if(active!==session)return;release(session);onError(e.error);};
   recorder.onstop=()=>{
    if(active!==session)return;
    release(session);
    finish(new Blob(chunks,{type:recorder.mimeType}),Date.now()-started);
   };
   const started=Date.now();
   recorder.start();
   session.trackEnded=()=>{if(active===session)stop()};
   for(const track of session.stream.getTracks())track.addEventListener?.('ended',session.trackEnded,{once:true});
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
 if(actions&&previous){
  const changes=[['fluency','유창성'],['completeness','완성도']].flatMap(([key,label])=>{const a=pronunciationBand(previous[key]),b=pronunciationBand(metrics[key]);return a===null||b===null?[]:[label+' '+(b<a?'개선':b===a?'유지':'더 연습')]});
  if(changes.length)feedback.append(make('p','pronunciation-comparison',changes.join(' · ')));
 }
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
function openPractice(title,text,examples=[],paragraphMode=false,_reserved=false,inlineParent=null,shareItem=null,shadowByDefault=false,diaryDay=null,options={}){const steps=!diaryDay,inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'practice'),identity=qaIdentity();let speechReady=false,assessing=false,recorderResultsDisclosure=null;const current=()=>!dead&&identity===qaIdentity()&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||identity==='teacher'):epoch===learningEpoch);let refreshSharedRecording=()=>{};let listeningText='',blob=null,url=null,dead=false,recordingText='',previousAssessments=new Map();const panel=make('div','learning-practice'+(inline?' inline-study shadow-inline':'')+(diaryDay?' diary-speech-compact':''));(inlineParent||learningBody).append(panel);if(inline&&!options.externalReadingSize&&!options.hideHeading)panel.append(make('h3','',diaryDay?'Shadowing':'Shadowing · 듣기 · 녹음 · Feedback'));const source=make('p','learning-passage',text),liveRoots=options.liveSource?.length?options.liveSource:null;if(!liveRoots)panel.append(source);const units=practiceUnits(options.selectedText||text,examples,false).flatMap(u=>speechSegments(u.text,150,28).map(t=>({text:t}))),candidates=units.map(u=>u.text);const select=shadowSegmentNavigation('연습 구간',units.length,{compact:!!diaryDay});const selectedUnit=()=>units[Number(select.value)],selectedText=()=>selectedUnit()?.text||'';panel.append(select);const selectedPassage=make('p','learning-selected-passage',liveRoots?'':selectedText());selectedPassage.hidden=true;panel.append(selectedPassage);const scrollWord=target=>studyFollowPlayback(target,player?.state);
 const liveHighlight=visibleSpeechHighlighter(liveRoots||[source],text,scrollWord),sourceReader=liveRoots?null:speechHighlighter(source,scrollWord);let reader=sourceReader,readerBase=0,markedShadow=null;function clearShadowMark(){clearMarkedShadow(markedShadow);markedShadow=null}function markCurrent(){clearShadowMark();markedShadow=markShadowSource(liveRoots||[source],selectedText())}function selectReader(t){clearShadowMark();reader?.clear();if(liveRoots||(!String(text).includes(t)&&String(text).replace(/\s/gu,'').includes(t.replace(/\s/gu,'')))){readerBase=0;reader={clear:liveHighlight.clear,show:pos=>liveHighlight.show(pos,t)};selectedPassage.hidden=true;return}readerBase=String(text).indexOf(t);selectedPassage.hidden=readerBase>=0;if(readerBase>=0)reader=sourceReader;else{readerBase=0;selectedPassage.textContent=t;reader=speechHighlighter(selectedPassage,scrollWord)}}selectReader(selectedText());if(!candidates.length){panel.append(make('p','tiny','영어 문장이 없습니다.'));return}const controls=make('div','learning-controls');const {speed,volume,voice}=createStudyAudioSettings();const vl=make('label','','음량');vl.append(volume);const spl=make('label','','속도');spl.append(speed);controls.append(spl,vl);panel.append(controls);const voiceLabel=make('label','','영어 음성');voiceLabel.append(voice);panel.append(voiceLabel);
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);const status=make('p','message'),actions=make('div','learning-actions'),feedback=make('div','learning-feedback'),audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';function paintPracticeRecord(recording=false,again=false){paintRecordButton(record,recording,again)}function resetFeedback(){feedback.replaceChildren();if(diaryDay)feedback.hidden=true;if(diaryDay){feedback.append(make('h3','','Feedback'),studioFeatureDescription('녹음 후 발음 피드백을 누르면 맞춤 발음 피드백을 볼 수 있어요.'))}}resetFeedback();const recorder=createStudyRecorder(status);const speakSupported=true;let player=null,seekControl=null;const listenLabel=steps?'모범 예시 듣기':'듣기',listen=speechControlIcon('play',listenLabel,()=>{if(!player||!current())return;if(!speechPlaybackRunning(player.state)&&player.state==='paused'&&inline&&!activateInlineStudy(panel))return;toggleSpeechPlayback(player,()=>startListening(selectedText()))},steps),stop=speechControlIcon('stop','정지',()=>{if(diaryDay&&recorder?.state==='recording')recorder.stop();player?.stop();if(diaryDay)audio.pause()});function paintPlayback(state){stop.disabled=state==='idle'&&!(diaryDay&&recorder?.state==='recording');if(steps)stop.hidden=stop.disabled;paintSpeechPlaybackButton(listen,state,{play:listenLabel});if(state==='playing'&&listeningText===selectedText())void player?.prepare(units[Number(select.value)+1]?.text)}paintPlayback('idle');if(speakSupported)player=createSelectableSpeech({allowDeviceFallback:!!diaryDay||!!options.seek,onProgress:(diaryDay||options.seek)?(...args)=>seekControl?.update(...args):undefined,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>configureStudyUtterance(u,voice,speed,volume),onState:paintPlayback,onWord:pos=>reader.show(pos==null?null:readerBase+pos),onNoBoundary:()=>{if(!dead)status.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onComplete:()=>{if(!dead&&identity===qaIdentity())gardenCredit('listen',listeningText,identity)},onError:()=>{if(!dead)status.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,status);// The model voice of the current segment is fetched ahead of the listen button.
 function prepareSelected(){setTimeout(()=>{if(current()&&player?.state==='idle')void player.prepare(selectedText())})}
 function startListening(t){if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!player){status.textContent='이 브라우저는 영어 음성 재생을 지원하지 않습니다.';return}if(recorder?.state==='recording'||record.disabled)return;audio.pause();status.textContent='';listeningText=t;player.stop();selectReader(t);player.start(t)}select.onchange=()=>{if(!current()||(inline&&!activateInlineStudy(panel)))return;player?.stop();selectReader(selectedText());markCurrent();resetFeedback();if(blob){audio.pause();audio.removeAttribute('src');audio.load();audio.hidden=true;if(url)URL.revokeObjectURL(url);url=null;blob=null;assess.disabled=true;refreshSharedRecording();}status.textContent='';prepareSelected()};const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}if(selectedText().length>500){status.textContent='500자 이하 연습 구간을 선택해 주세요.';return}record.disabled=true;select.disabled=true;listen.disabled=true;try{player?.stop();audio.pause();
if(!await recorder.start(current,()=>{recordingText=selectedText();markCurrent()},(recording,elapsed)=>{player?.stop();if(diaryDay)stop.disabled=true;voice.disabled=false;if(!current())return;if(url)URL.revokeObjectURL(url);blob=recording;if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',recordingText,identity);url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;if(recorderResultsDisclosure)recorderResultsDisclosure.open=true;paintPracticeRecord(false,true);select.disabled=false;record.disabled=false;listen.disabled=false;assess.disabled=!blob.size||(!diaryDay&&!speechReady);refreshSharedRecording();status.textContent=blob.size?'':'녹음이 비어 있어요. 다시 녹음해 주세요.';resetFeedback()}))return;if(diaryDay)stop.disabled=false;refreshSharedRecording();select.disabled=true;listen.disabled=true;voice.disabled=true;paintPracticeRecord(true);record.disabled=false;assess.disabled=true;}catch(e){if(current()){status.textContent='마이크를 사용할 수 없습니다.';record.disabled=false;select.disabled=false;listen.disabled=false}}});const assess=button('발음 피드백','secondary speech-feedback-action',async()=>{if(!blob?.size||assessing||recorder?.state==='recording'||(!diaryDay&&!speechReady)||!current()||(inline&&!activateInlineStudy(panel)))return;assessing=true;assess.disabled=true;record.disabled=true;select.disabled=true;if(!await confirmPronunciationTransfer()||!current()){assessing=false;if(current()){assess.disabled=false;record.disabled=false;select.disabled=false}return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(blob);if(!current())return;const data=await learningApi('pronunciation',{reference:recordingText,audio:encoded,consent:true});if(!current())return;speechReady=true;renderPronunciationFeedback(feedback,data,previousAssessments.get(recordingText));feedback.hidden=false;previousAssessments.set(recordingText,data.metrics);status.textContent=''}catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}finally{assessing=false;if(current()){assess.disabled=!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);record.disabled=false;select.disabled=false}}});assess.disabled=true;paintPracticeRecord();if(diaryDay){assess.title='녹음한 뒤 사용할 수 있어요.';actions.append(record,stop,listen);(options.feedbackHost||actions).append(assess);}else{actions.append(listen,record,assess);stop.classList.add('practice-step-stop');}audio.setAttribute('aria-label','내 녹음');panel.append(actions,audio,status);panel.append(feedback);const diaryResults=diaryDay?make('div','learning-actions diary-recording-actions'):null;if(diaryDay){panel.insertBefore(actions,controls);controls.append(speed.parentElement);const toolbar=make('div','diary-playback-toolbar');panel.insertBefore(toolbar,actions);toolbar.append(actions,controls);seekControl=diarySeekControl(toolbar);seekControl.bind(player);panel.insertBefore(audio,status);panel.insertBefore(diaryResults,status);}record.classList.add('diary-record-icon');if(diaryDay&&identity.startsWith('student:')){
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
}if(!shadowByDefault&&shareItem&&identity.startsWith('student:'))refreshSharedRecording=studentRecordingShare(panel,shareItem,identity,()=>recorder?.state==='recording'?null:blob,()=>recordingText,current);volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=.8;speed.onchange=()=>audio.playbackRate=Number(speed.value);audio.playbackRate=Number(speed.value);audio.addEventListener('play',()=>{if(inline&&!activateInlineStudy(panel)){audio.pause();return}dockReader(shadowDock);player?.stop()});const shadowDock=diaryDay?panel.querySelector('.diary-playback-toolbar'):make('div','reader-control-dock');shadowDock.classList.add('reader-control-dock','shadow-control-dock');shadowDock.setAttribute('role','region');shadowDock.setAttribute('aria-label','Shadowing controls');if(!diaryDay)panel.insertBefore(shadowDock,audio);
 const top=make('div','reader-dock-row');shadowDock.prepend(top);if(steps){shadowDock.classList.add('practice-steps');top.append(actions,select,status,stop)}else top.append(select,actions);
 const settings=studyDockSettings(shadowDock,top),settingsHost=studySettingsHost(settings);
 studyIcon(settings.querySelector('summary'),'settings','쉐도잉 재생 설정');settingsHost.append(spl,voiceLabel,vl);
 controls.remove();shadowDock.dataset.studyTitle='Shadowing · '+title;
 const practiceReadingSize=options.externalReadingSize?null:studyReadingSizeControl(()=>liveRoots||[source]);
 if(practiceReadingSize){top.insertBefore(practiceReadingSize.element,settings);practiceReadingSize.refresh()}
 // The model voice plays from step 1. The label marks this player as the student's own take.
 if(steps)shadowDock.append(make('p','practice-take-label','내 녹음'),audio);
 if(diaryDay){
  const results=make('details','journal-practice-results'),summary=make('summary','','지난 연습');
  results.append(summary,audio,diaryResults,status);panel.append(results,feedback);
  // Saved takes can collapse. Pronunciation feedback stays outside this disclosure.
  recorderResultsDisclosure=results;
 }
 if(!diaryDay&&options.seek){seekControl=diarySeekControl(shadowDock);seekControl.bind(player);}
 panel.playExpression=()=>{if(current()&&!record.disabled&&recorder.state!=='recording')startListening(text)};
 prepareSelected();
 offerStudyDock(shadowDock);actions.addEventListener('click',e=>{if(e.target.closest('button')&&current()&&(!inline||activeInlineStudy===panel))dockReader(shadowDock)});const control={suspend(){undockReader(shadowDock);player?.stop();reader?.clear();clearShadowMark();audio.pause();if(recorder?.state==='recording')recorder.stop();else if(!recorder.capturing){recorder.dispose();record.disabled=false;select.disabled=false;listen.disabled=false}},dispose(){practiceReadingSize?.clear();dead=true;if(options.feedbackHost)assess.remove();feedback.remove();undockReader(shadowDock);player?.dispose?player.dispose():player?.stop();reader?.clear();clearShadowMark();recorder.dispose();audio.pause();audio.removeAttribute('src');if(url)URL.revokeObjectURL(url);releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;speechReady=false;(inline?inlineAssessment():learningApi('pronunciation')).then(d=>{if(!current())return;speechReady=!!d.enabled;assess.disabled=assessing||!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);if(!speechReady)assess.title='발음 평가 서비스 준비 중'}).catch(()=>{if(current()&&diaryDay){assess.disabled=assessing||!blob?.size||recorder?.state==='recording';assess.title='Feedback을 눌러 발음 평가를 다시 시도해 주세요.'}});return panel;}

// A document practice session owns its player, recorder and feedback. The Reader
// owns the bounded, account/document-local take collection, not a second UI.
function openReaderShadowing(host,title,text,units,roots,session,options){
 const identity=qaIdentity(),panel=make('section','learning-practice inline-study reader-shadow-compact');
 host.append(panel);let dead=false,requesting=false,capturing=false,assessing=false,activeTake=null,url=null,marked=null,remaining=0,compare=false,listeningText='',closeAfterTake=false,suspended=false,credited=false,recordEpoch=0,guarded=false;
 const current=()=>!dead&&panel.isConnected&&identity===qaIdentity()&&options.isCurrent();
 const active=()=>{if(!current()||!activateInlineStudy(panel))return false;if(suspended){suspended=false;paintFeedback();paint()}dockReader(dock);return true};
 const unit=()=>units[Number(nav.value)],key=()=>options.pageKey+':'+unit().start+':'+unit().text;
 const takes=()=>session.attempts.filter(t=>t.key===key()),limit=20;
 const mobile=matchMedia('(max-width:1100px)');
 function modalState(){panel.setAttribute('role',mobile.matches?'dialog':'region');panel.setAttribute('aria-label','Shadowing Studio');if(mobile.matches)panel.setAttribute('aria-modal','true');else panel.removeAttribute('aria-modal')}
 modalState();mobile.addEventListener('change',modalState);
 panel.addEventListener('keydown',e=>{if(e.key!=='Tab'||!mobile.matches)return;const controls=[...panel.querySelectorAll('button,select,input,summary,a[href],audio[controls]')].filter(el=>!el.disabled&&el.getClientRects().length&&!el.closest('[hidden]'));if(!controls.length)return;const first=controls[0],last=controls.at(-1);if(e.shiftKey&&e.target===first){e.preventDefault();last.focus()}else if(!e.shiftKey&&e.target===last){e.preventDefault();first.focus()}});
 const head=make('div','shadow-studio-heading'),heading=make('h3','','Shadowing Studio'),close=button('닫기 ×','secondary',()=>requestClose());
 close.setAttribute('aria-label','쉐도잉 닫기');head.append(heading,close);
 const dock=make('div','reader-control-dock shadow-control-dock reader-shadow-dock'),top=make('div','reader-dock-row'),nav=shadowSegmentNavigation('연습 구간',units.length,{compact:true});
 nav.value=Number.isInteger(options.resume)?options.resume:0;dock.dataset.studyTitle='Shadowing · '+title;dock.setAttribute('role','region');dock.setAttribute('aria-label','Shadowing controls');
 const sentence=make('p','shadow-studio-sentence'),progress=make('p','shadow-studio-progress');
 const {speed,volume,voice}=createStudyAudioSettings(),releaseVoice=bindStudyVoiceOptions(voice,true);
 const mode=make('select'),loops=make('select'),autoNext=make('input');autoNext.type='checkbox';autoNext.checked=!!session.autoNext;autoNext.onchange=()=>{session.autoNext=autoNext.checked};
 function field(label,input,values){
  input.setAttribute('aria-label',label);
  if(values)for(const [val,name] of values){const opt=make('option','',name);opt.value=val;input.append(opt)}
  const wrap=make('label','',label);wrap.append(input);return wrap;
 }
 const modeField=field('연습 방법',mode,[['repeat','듣고 따라 읽기'],['together','동시 쉐도잉'],['read','소리 내어 읽기']]);
 const loopField=field('반복 듣기',loops,Array.from({length:5},(_,i)=>[String(i+1),(i+1)+'회']));
 const modeHint=make('p','shadow-studio-hint');
 function reveal(el){if(current()&&!suspended&&!document.hidden)el.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}
 function exitGuard(e){e.preventDefault();e.returnValue=''}
 function syncGuard(){if(capturing===guarded)return;guarded=capturing;if(guarded)window.addEventListener('beforeunload',exitGuard);else window.removeEventListener('beforeunload',exitGuard)}
 function micMessage(error){switch(error?.name){case 'NotAllowedError':case 'SecurityError':return '마이크 권한이 꺼져 있어요. 브라우저 사이트 설정에서 마이크를 허용한 후 다시 녹음해 주세요.';case 'NotFoundError':case 'DevicesNotFoundError':return '마이크를 찾을 수 없어요. 연결 상태를 확인해 주세요.';case 'NotReadableError':case 'TrackStartError':return '마이크가 다른 앱에서 사용 중이거나 연결에 문제가 있어요. 확인 후 다시 시도해 주세요.';default:return '마이크를 사용할 수 없습니다. 연결과 권한을 확인한 후 다시 시도해 주세요.'}}
 const status=make('p','message');status.setAttribute('role','status');
 const feedback=make('div','learning-feedback reader-pronunciation-body');feedback.hidden=true;feedback.setAttribute('aria-live','polite');
 const audio=make('audio');audio.controls=true;audio.preload='none';audio.setAttribute('aria-label','내 녹음');
 const results=make('section','reader-shadow-recording-results'),resultTitle=make('h4','','내 녹음'),resultActions=make('div','studio-action-group');
 results.hidden=true;
 const history=make('details','shadow-studio-history'),historyTitle=make('summary','','이전 녹음'),historyList=make('div','shadow-studio-history-list');
 history.append(historyTitle,historyList);history.hidden=true;
 const notice=make('p','shadow-studio-hint','녹음은 이 문서를 열어 둔 동안만 보관됩니다. 필요한 녹음은 다운로드하세요.');
 const actions=make('div','learning-actions'),listen=speechControlIcon('play','모범 음성 듣기',()=>{
  if(!active()||requesting||capturing)return;
  if(player.state==='idle'){remaining=Number(loops.value);compare=false;startModel(unit().text)}
  else toggleSpeechPlayback(player,()=>startModel(unit().text));
 },true),stop=speechControlIcon('stop','정지',()=>{if(capturing)stopCapture();else stopPlayback()});
 const record=button('녹음','secondary',recordTake),compareButton=button('모범 음성 → 내 녹음','secondary',()=>{
  if(!active()||!activeTake||requesting||capturing)return;
  remaining=1;compare=true;startModel(unit().text);
 }),download=button('다운로드','secondary',()=>{
  if(!activeTake||!url)return;const link=make('a');link.href=url;const type=activeTake.blob.type;
  link.download='shadowing-'+(Number(nav.value)+1)+(type.includes('mp4')?'.m4a':type.includes('ogg')?'.ogg':type.includes('wav')?'.wav':'.webm');link.click();
 }),remove=button('녹음 삭제','secondary',()=>{
  if(!current()||!activeTake||requesting||capturing||assessing||activeTake.pending)return;
  if(!confirm('이 녹음을 삭제할까요?'))return;
  session.attempts.splice(session.attempts.indexOf(activeTake),1);selectTake(takes().at(-1)||null);
 }),assess=button('발음 피드백','primary speech-feedback-action',analyze);
 const recorder=createStudyRecorder(status,{onError:error=>{recordEpoch++;requesting=capturing=false;stopPlayback();status.textContent=micMessage(error);paint();if(closeAfterTake)options.close()}});
 const highlight=visibleSpeechHighlighter(roots,text,target=>studyFollowPlayback(target,player.state));
 const player=createSelectableSpeech({
  allowDeviceFallback:true,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),
  configure:u=>configureStudyUtterance(u,voice,speed,volume),
  onProgress:(...args)=>seek?.update(...args),
  onState:state=>{paintSpeechPlaybackButton(listen,state,{play:'모범 음성 듣기'});paint()},
  onWord:pos=>{if(listeningText===unit().text)highlight.show(pos,listeningText,unit().start)},
  onComplete:()=>{if(!current())return;
   if(listeningText!==unit().text)return;
   if(!capturing&&!credited){credited=true;gardenCredit('listen',listeningText,identity)}
   if(--remaining>0&&!capturing){player.start(listeningText);return}
   if(compare){compare=false;void audio.play().catch(()=>{if(current())status.textContent='내 녹음의 재생 버튼을 눌러 비교해 보세요.'})}
  },
  onError:()=>{compare=false;remaining=0;if(current())status.textContent='음성 재생에 실패했어요. 다시 시도해 주세요.'}
 },voice,speed,volume,status);
 let seek=null;
 function marker(){clearMarkedShadow(marked);highlight.clear();marked=markShadowSource(roots,unit().text,text,unit().start)}
 function stopPlayback(){remaining=0;compare=false;player.stop();audio.pause();paint()}
 function startModel(value){credited=false;audio.pause();player.stop();listeningText=value;status.textContent='';player.start(value)}
 function stopCapture(){if(recorder.state==='recording'){record.disabled=true;recorder.stop()}}
 function cancelRequest(){recordEpoch++;recorder.dispose();requesting=false;paint()}
 function requestClose(){if(capturing){closeAfterTake=true;stopCapture()}else{if(requesting)cancelRequest();options.close()}}
 function background(){if(document.hidden&&current()){if(capturing)stopCapture();else if(!requesting)stopPlayback()}}
 function paint(){
  const busy=requesting||capturing||assessing,full=session.attempts.length>=limit;
  nav.disabled=busy;mode.disabled=busy;voice.disabled=requesting||capturing;loops.disabled=requesting||capturing;
  listen.disabled=requesting||capturing;
  stop.disabled=!(capturing||player.state!=='idle'||!audio.paused);
  record.disabled=assessing||(!requesting&&!capturing&&full);
  paintRecordButton(record,capturing,!!activeTake);
  if(requesting){record.replaceChildren(make('span','practice-record-label','마이크 요청 취소'));record.setAttribute('aria-label','마이크 요청 취소')}
  syncGuard();
  record.title=full&&!capturing&&!requesting?'이전 녹음을 삭제하거나 다운로드하고 정리하세요.':record.getAttribute('aria-label');
  results.hidden=!activeTake||capturing||requesting;audio.hidden=results.hidden;feedback.hidden=suspended||capturing||requesting||!activeTake?.data;
  assess.disabled=busy||!activeTake||!!activeTake.data||!!activeTake.pending;
  assess.textContent=activeTake?.data?'분석 완료':assessing||activeTake?.pending?'분석 중…':'발음 피드백';
  compareButton.disabled=requesting||capturing||!activeTake;download.disabled=busy||!activeTake;remove.disabled=busy||!activeTake||!!activeTake.pending;
  history.hidden=takes().length<2;historyTitle.textContent='이전 녹음 ('+takes().length+')';
  historyList.querySelectorAll('button').forEach(b=>b.disabled=busy);
  progress.textContent=new Set(session.attempts.filter(t=>t.page===options.pageKey).map(t=>t.key)).size+'개 구간 연습 완료';
  modeHint.textContent=full?'이 문서의 임시 녹음 20개가 찼어요. 필요 없는 녹음을 삭제해 주세요.':mode.value==='together'?'헤드폰을 착용하세요. 녹음을 시작하면 모범 음성도 재생됩니다.':mode.value==='read'?'모범 음성 없이 먼저 읽고, 녹음 후 비교해 보세요.':'모범 음성을 듣고 녹음해 보세요.';
 }
 function clearAudio(){audio.pause();audio.removeAttribute('src');audio.load();if(url)URL.revokeObjectURL(url);url=null}
 function paintFeedback(){
  feedback.replaceChildren();feedback.hidden=!activeTake?.data;options.feedback.clearMarks();
  if(!activeTake?.data)return;
  renderPronunciationFeedback(feedback,activeTake.data,activeTake.previous,{
   locate:(word,kind)=>{if(current())options.feedback.locate(word,kind,unit())},
   listen:word=>{if(!active()||requesting||capturing)return;remaining=1;compare=false;startModel(word)},
   save:options.feedback.save?word=>{if(current())options.feedback.save(word)}:null
  });
  feedback.prepend(make('h4','','발음 피드백'));
  if(activeTake.data.tips?.length){
   feedback.append(make('p','shadow-studio-hint','추천 연습: 위 Learning Points의 단어를 듣고 같은 구간을 다시 녹음해 보세요.'));
   const counts=new Map(),normalized=w=>String(w||'').toLowerCase().replace(/[^\p{L}\p{N}']/gu,'');
   for(const take of session.attempts){
    const words=new Set((take.data?.words||[]).filter(w=>w.issue!=='Insertion').map(w=>normalized(w.word)).filter(Boolean));
    for(const word of words)counts.set(word,(counts.get(word)||0)+1);
   }
   const repeated=[...counts].filter(([,count])=>count>=2).sort((a,b)=>b[1]-a[1]).map(([word])=>word);
   const next=units.findIndex((u,i)=>i!==Number(nav.value)&&u.text.split(/\s+/).some(w=>repeated.includes(normalized(w))));
   if(next>=0)feedback.append(button('반복 연습 추천 · '+units[next].text,'secondary shadow-recommendation',()=>{
    if(!active()||requesting||capturing||assessing)return;nav.value=next;showUnit();
   }));
  }
  if(options.feedback.savePractice)feedback.append(button('문장과 피드백을 스크랩에 저장','secondary',event=>{if(current()&&activeTake?.data)options.feedback.savePractice(activeTake.reference,(activeTake.data.tips||[]).join('\n').slice(0,1000),event.currentTarget)}));
  options.feedback.show(activeTake.data,unit());
 }
 function selectTake(take){
  stopPlayback();clearAudio();activeTake=take;
  if(take){url=URL.createObjectURL(take.blob);audio.src=url}
  paintHistory();if(!suspended)paintFeedback();else{feedback.hidden=true;feedback.replaceChildren()}paint();
  if(take?.pending)take.pending.then(()=>{if(current()&&take===activeTake){status.textContent='';paintHistory();if(!suspended)paintFeedback();paint()}},()=>{if(current()&&take===activeTake){status.textContent='분석에 실패했어요. 다시 시도해 주세요.';paint()}});
 }
 function paintHistory(){
  historyList.replaceChildren();
  for(const [i,t] of takes().entries()){
   const b=button((i+1)+'차 · '+Math.max(1,Math.round(t.duration/1000))+'초'+(t.data?' · 분석 완료':''),'secondary',()=>{if(current()&&!requesting&&!capturing&&!assessing)selectTake(t)});
   b.setAttribute('aria-pressed',String(t===activeTake));historyList.append(b);
  }
 }
 async function recordTake(){
  if(capturing){stopCapture();return}
  if(requesting){cancelRequest();status.textContent='마이크 요청을 취소했어요.';return}
  if(!active()||requesting||assessing||session.attempts.length>=limit)return;
  if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}
  stopPlayback();const token=++recordEpoch;requesting=true;status.textContent='마이크 준비 중…';paint();
  try{
   const capturedKey=key(),reference=unit().text;
   const started=await recorder.start(()=>current()&&token===recordEpoch,()=>{if(document.hidden)throw Error('Hidden document');marker()},(blob,duration)=>{
    if(token!==recordEpoch)return;requesting=capturing=false;stopPlayback();if(!current())return;
    if(blob.size){
     const take={key:capturedKey,page:options.pageKey,reference,blob,duration,data:null,previous:takes().filter(t=>t.data).at(-1)?.data.metrics};
     session.attempts.push(take);selectTake(take);
     if(blob.size>100&&duration>=2000)gardenCredit('shadow',reference,identity);
     status.textContent='';
    }else{status.textContent='녹음이 비어 있어요. 이전 녹음은 유지됩니다.';paint()}
    if(closeAfterTake)options.close();
   });
   if(!current()||token!==recordEpoch)return;
   requesting=false;capturing=started&&recorder.state==='recording';paint();
   if(capturing&&mode.value==='together'){remaining=1;compare=false;listeningText=reference;player.start(reference)}
  }catch(e){if(current()&&token===recordEpoch){requesting=capturing=false;status.textContent=micMessage(e);paint()}}
 }
 async function analyze(){
  if(!active()||!activeTake||assessing||requesting||capturing||activeTake.data||activeTake.pending)return;
  const take=activeTake;assessing=true;stopPlayback();paint();
  try{
   if(!await confirmPronunciationTransfer()||!current())return;
   status.textContent='발음 분석 중…';
   // One in-flight assessment per take, even when closing/reopening the panel.
   take.pending=(async()=>{const encoded=await recordingWav(take.blob);if(identity!==qaIdentity())throw Error('세션이 변경되었습니다.');return learningApi('pronunciation',{reference:take.reference,audio:encoded,consent:true})})();
   try{take.data=await take.pending}finally{take.pending=null}
   if(current()&&take===activeTake){status.textContent='';paintHistory();if(!suspended)paintFeedback();paint();reveal(feedback)}
  }catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}
  finally{assessing=false;if(current())paint()}
 }
 function showUnit(){
  sentence.textContent=unit().text;options.remember(Number(nav.value));marker();selectTake(takes().at(-1)||null);
  if(mode.value!=='read')void player.prepare?.(unit().text);
 }
 nav.onchange=()=>{if(active()){status.textContent='';showUnit()}};
 mode.onchange=()=>{stopPlayback();paint();if(mode.value!=='read')void player.prepare?.(unit().text)};
 audio.addEventListener('play',()=>{if(!active()||capturing||requesting){audio.pause();return}remaining=0;compare=false;player.stop();paint()});
 audio.addEventListener('pause',paint);
 audio.addEventListener('ended',()=>{paint();if(audio.ended&&autoNext.checked&&current()&&!suspended&&!requesting&&!capturing&&!assessing&&activeTake&&activeTake===takes().at(-1)&&!activeTake.pending&&Number(nav.value)<units.length-1){nav.value=Number(nav.value)+1;nav.onchange();reveal(sentence)}});
 audio.addEventListener('error',()=>{if(current()&&activeTake&&url&&audio.error)status.textContent='녹음을 재생할 수 없어요. 다운로드하거나 다시 녹음해 주세요.'});
 volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=Number(volume.value)/100;
 speed.addEventListener('change',()=>audio.playbackRate=Number(speed.value));audio.playbackRate=Number(speed.value);
 actions.append(listen,stop);top.append(nav);dock.append(top,sentence,actions);
 const settings=make('details','shadow-studio-settings'),settingsBody=make('div','shadow-studio-settings-fields');
 settings.append(make('summary','','재생 설정'),settingsBody);settingsBody.append(field('재생 속도',speed),field('영어 음성',voice),field('음량',volume),loopField);const advance=field('녹음 재생 후 다음 구간',autoNext);advance.className='shadow-studio-autonext';settingsBody.append(advance);
 seek=diarySeekControl(dock,actions);seek.bind(player);dock.append(settings);
 resultActions.append(compareButton,assess,download,remove);results.append(resultTitle,audio,resultActions);
 const recording=make('div','shadow-studio-record');recording.append(record,status);
 panel.append(head,modeField,progress,modeHint,dock,recording,results,feedback,history,notice);
 offerStudyDock(dock);
 document.addEventListener('visibilitychange',background);
 registerInlineStudy(panel,{suspend(){undockReader(dock);suspended=true;closeAfterTake=false;stopPlayback();highlight.clear();clearMarkedShadow(marked);options.feedback.clearMarks();if(capturing)stopCapture();else if(requesting)cancelRequest()},dispose(){dead=true;recordEpoch++;capturing=false;syncGuard();document.removeEventListener('visibilitychange',background);undockReader(dock);mobile.removeEventListener('change',modalState);recorder.dispose();if(player.dispose)player.dispose();else player.stop();highlight.clear();clearMarkedShadow(marked);options.feedback.clearMarks();clearAudio();releaseVoice()}});
 panel.requestClose=requestClose;
 // The availability check is advisory: a failed check does not prevent retry.
 inlineAssessment().then(d=>{if(current()&&!d.enabled)assess.title='발음 평가 서비스 상태를 확인해 주세요.'}).catch(()=>{});
 showUnit();
 return panel;
}
