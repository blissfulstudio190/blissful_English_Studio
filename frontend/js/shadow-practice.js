// The practice engine: listen, read aloud, record, compare and ask for feedback, all optional.
// It owns its player, recorder and temporary takes. The page that opens it owns the saved list.
const shadowWordMarks=['studio-pronunciation-omitted','studio-pronunciation-practice','studio-pronunciation-current'];
function createShadowSentence(){
 const element=make('p','shadow-studio-sentence'),highlights=()=>window.CSS?.highlights&&typeof Highlight!=='undefined'?CSS.highlights:null;
 element.lang='en';let spoken=null,text='';
 const normalized=value=>String(value||'').normalize('NFKC').toLowerCase().replace(/’/g,"'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu,'');
 const ranges=word=>{
  const key=normalized(word);
  return [...element.querySelectorAll('[data-offset]')].filter(el=>key&&normalized(el.textContent)===key)
   .map(el=>{const range=document.createRange();range.selectNodeContents(el);return range});
 };
 const mark=(name,found)=>{if(found.length)highlights()?.set(name,new Highlight(...found));else highlights()?.delete(name)};
 const clearMarks=()=>shadowWordMarks.forEach(name=>highlights()?.delete(name));
 return {element,clearMarks,
  show(unit){
   clearMarks();spoken?.clear();text=unit.text;element.replaceChildren();let at=0;
   for(const m of text.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){
    const word=make('span','',m[0]);word.dataset.offset=String(unit.start+m.index);
    element.append(text.slice(at,m.index),word);at=m.index+m[0].length;
   }
   element.append(text.slice(at));
   spoken=visibleSpeechHighlighter([element],text,()=>{});
  },
  speak(position){spoken?.show(position,text,0)},
  quiet(){spoken?.clear()},
  feedback(data){
   clearMarks();const words=(data.words||[]).filter(w=>w.issue!=='Insertion'),of=omitted=>words.filter(w=>(w.issue==='Omission')===omitted).flatMap(w=>ranges(w.word));
   mark(shadowWordMarks[0],of(true));mark(shadowWordMarks[1],of(false));
  },
  locate(word,kind){mark(shadowWordMarks[2],kind==='inserted'?[]:ranges(word))}
 };
}
const shadowTakeLimit=20;
// options: key, resume, remember(index), practiced(), advance(), isLast, close(), isCurrent(), save(word), savePractice(...)
function openShadowPractice(host,title,units,session,options){
 const identity=qaIdentity(),panel=make('section','learning-practice inline-study reader-shadow-compact');
 panel.setAttribute('aria-label','쉐도잉 연습');
 host.append(panel);let dead=false,requesting=false,capturing=false,assessing=false,activeTake=null,url=null,remaining=0,compare=false,listeningText='',closeAfterTake=false,suspended=false,credited=false,reported=false,recordEpoch=0,guarded=false;
 const current=()=>!dead&&panel.isConnected&&identity===qaIdentity()&&options.isCurrent();
 const active=()=>{if(!current()||!activateInlineStudy(panel))return false;if(suspended){suspended=false;paintFeedback();paint()}dockReader(dock);return true};
 const unit=()=>units[Number(nav.value)],key=()=>options.key+':'+unit().start+':'+unit().text;
 const takes=()=>session.attempts.filter(t=>t.key===key()),atEnd=()=>Number(nav.value)>=units.length-1;
 const dock=make('div','reader-control-dock shadow-control-dock reader-shadow-dock'),nav=shadowSegmentNavigation('연습 구간',units.length,{compact:true}),sentence=createShadowSentence();
 nav.value=options.resume||0;nav.hidden=units.length<2;dock.dataset.studyTitle='Shadowing · '+title;dock.setAttribute('role','region');dock.setAttribute('aria-label','쉐도잉 컨트롤');
 const {speed,volume,voice}=createStudyAudioSettings(),releaseVoice=bindStudyVoiceOptions(voice,true);
 const mode=make('select'),loops=make('select'),autoNext=make('input');autoNext.type='checkbox';autoNext.checked=!!session.autoNext;autoNext.onchange=()=>{session.autoNext=autoNext.checked};
 function field(label,input,values){
  input.setAttribute('aria-label',label);
  if(values)for(const [val,name] of values){const opt=make('option','',name);opt.value=val;input.append(opt)}
  const wrap=make('label','',label);wrap.append(input);return wrap;
 }
 const modeField=field('연습 방법',mode,[['repeat','듣고 따라 읽기'],['together','동시 쉐도잉'],['read','소리 내어 읽기']]);
 const loopField=field('반복 듣기',loops,Array.from({length:5},(_,i)=>[String(i+1),(i+1)+'회']));
 if(session.mode)mode.value=session.mode;if(session.loops)loops.value=session.loops;
 const hint=make('p','shadow-studio-hint');
 function exitGuard(e){e.preventDefault();e.returnValue=''}
 function syncGuard(){if(capturing===guarded)return;guarded=capturing;if(guarded)window.addEventListener('beforeunload',exitGuard);else window.removeEventListener('beforeunload',exitGuard)}
 function micMessage(error){switch(error?.name){case 'NotAllowedError':case 'SecurityError':return '마이크 권한이 꺼져 있어요. 브라우저 사이트 설정에서 마이크를 허용한 후 다시 녹음해 주세요.';case 'NotFoundError':case 'DevicesNotFoundError':return '마이크를 찾을 수 없어요. 연결 상태를 확인해 주세요.';case 'NotReadableError':case 'TrackStartError':return '마이크가 다른 앱에서 사용 중이거나 연결에 문제가 있어요. 확인 후 다시 시도해 주세요.';default:return '마이크를 사용할 수 없습니다. 연결과 권한을 확인한 후 다시 시도해 주세요.'}}
 const status=make('p','message');status.setAttribute('role','status');
 const feedback=make('div','learning-feedback reader-pronunciation-body');feedback.hidden=true;feedback.setAttribute('aria-live','polite');
 const audio=make('audio');audio.controls=true;audio.preload='none';audio.setAttribute('aria-label','내 녹음');
 const results=make('section','reader-shadow-recording-results'),resultActions=make('div','studio-action-group');
 results.hidden=true;results.setAttribute('aria-label','내 녹음과 피드백');
 const history=make('details','shadow-studio-history'),historyTitle=make('summary','','이전 녹음'),historyList=make('div','shadow-studio-history-list');
 history.append(historyTitle,historyList);history.hidden=true;
 const actions=make('div','learning-actions'),transport=createStudyTransport('모범 음성 듣기',()=>{
  if(!active()||requesting||capturing)return;
  if(player.state==='idle'){remaining=Number(loops.value);compare=false;startModel(unit().text)}
  else toggleSpeechPlayback(player,()=>startModel(unit().text));
 },()=>{if(capturing)stopCapture();else stopPlayback()},{showLabel:true});
 const record=button('녹음','secondary',recordTake),next=button('다음 문장','secondary shadow-studio-next',()=>{
  if(!active()||requesting||capturing||assessing)return;
  stopPlayback();step();
 }),compareButton=button('모범 음성 → 내 녹음','secondary',()=>{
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
 const player=createSelectableSpeech({
  allowDeviceFallback:true,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),
  configure:u=>configureStudyUtterance(u,voice,speed,volume),
  onProgress:(...args)=>seek?.update(...args),
  onState:()=>paint(),
  onWord:pos=>{if(listeningText===unit().text)sentence.speak(pos)},
  onComplete:()=>{if(!current())return;
   if(listeningText!==unit().text)return;
   if(!capturing&&!credited){credited=true;gardenCredit('listen',listeningText,identity);reportPractice()}
   if(--remaining>0&&!capturing){player.start(listeningText);return}
   if(compare){compare=false;void audio.play().catch(()=>{if(current())status.textContent='내 녹음의 재생 버튼을 눌러 비교해 보세요.'})}
  },
  onError:()=>{compare=false;remaining=0;if(current())status.textContent='음성 재생에 실패했어요. 다시 시도해 주세요.'}
 },voice,speed,volume,status);
 let seek=null;
 // The saved list hears about one practice per visit. Treedays counts the same text once a day.
 function reportPractice(){if(!reported){reported=true;options.practiced()}}
 function step(){if(atEnd())options.advance();else{nav.value=Number(nav.value)+1;nav.onchange()}}
 function stopPlayback(){remaining=0;compare=false;player.stop();audio.pause();paint()}
 function startModel(value){credited=false;audio.pause();player.stop();listeningText=value;status.textContent='';player.start(value)}
 function stopCapture(){if(recorder.state==='recording'){record.disabled=true;recorder.stop()}}
 function cancelRequest(){recordEpoch++;recorder.dispose();requesting=false;paint()}
 function requestClose(){if(capturing){closeAfterTake=true;stopCapture()}else{if(requesting)cancelRequest();options.close()}}
 function background(){if(document.hidden&&current()){if(capturing)stopCapture();else if(!requesting)stopPlayback()}}
 // Takes are temporary, so a full set gives up its oldest one from another sentence.
 const spareTake=()=>session.attempts.find(t=>t.key!==key()&&!t.pending);
 const full=()=>session.attempts.length>=shadowTakeLimit&&!spareTake();
 function paint(){
  const busy=requesting||capturing||assessing;
  nav.disabled=busy;mode.disabled=busy;voice.disabled=requesting||capturing;loops.disabled=requesting||capturing;
  transport.paint(player.state,{playDisabled:requesting||capturing,stopEnabled:capturing||player.state!=='idle'||!audio.paused});
  record.disabled=assessing||(!requesting&&!capturing&&full());
  paintRecordButton(record,capturing,!!activeTake);
  if(requesting){record.replaceChildren(make('span','practice-record-label','마이크 요청 취소'));record.setAttribute('aria-label','마이크 요청 취소')}
  next.disabled=busy;next.textContent=atEnd()&&options.isLast?'마치기':'다음 문장';
  syncGuard();
  results.hidden=!activeTake||capturing||requesting;audio.hidden=results.hidden;feedback.hidden=suspended||capturing||requesting||!activeTake?.data;
  assess.disabled=busy||!activeTake||!!activeTake.data||!!activeTake.pending;
  assess.textContent=activeTake?.data?'분석 완료':assessing||activeTake?.pending?'분석 중…':'발음 피드백';
  compareButton.disabled=requesting||capturing||!activeTake;download.disabled=busy||!activeTake;remove.disabled=busy||!activeTake||!!activeTake.pending;
  history.hidden=takes().length<2;historyTitle.textContent='이전 녹음 ('+takes().length+')';
  historyList.querySelectorAll('button').forEach(b=>b.disabled=busy);
  hint.textContent=full()?'이 문장의 임시 녹음이 가득 찼어요. 필요 없는 녹음을 삭제해 주세요.':mode.value==='together'?'헤드폰을 착용하세요. 녹음과 함께 모범 음성이 나와요.':'';
  hint.hidden=!hint.textContent;
 }
 function clearAudio(){audio.pause();audio.removeAttribute('src');audio.load();if(url)URL.revokeObjectURL(url);url=null}
 // Another part of this passage with a word that needed work in two or more takes.
 function repeatedUnit(){
  const normalized=w=>String(w||'').toLowerCase().replace(/[^\p{L}\p{N}']/gu,''),counts=new Map();
  for(const take of session.attempts)for(const word of new Set((take.data?.words||[]).filter(w=>w.issue!=='Insertion').map(w=>normalized(w.word)).filter(Boolean)))counts.set(word,(counts.get(word)||0)+1);
  return units.findIndex((u,i)=>i!==Number(nav.value)&&u.text.split(/\s+/).some(w=>counts.get(normalized(w))>=2));
 }
 function paintFeedback(){
  feedback.replaceChildren();feedback.hidden=!activeTake?.data;sentence.clearMarks();
  if(!activeTake?.data)return;
  renderPronunciationFeedback(feedback,activeTake.data,activeTake.previous,{
   locate:(word,kind)=>{if(current())sentence.locate(word,kind)},
   listen:word=>{if(!active()||requesting||capturing)return;remaining=1;compare=false;startModel(word)},
   save:options.save?word=>{if(current())options.save(word)}:null
  });
  feedback.prepend(make('h4','','발음 피드백'));
  const next=repeatedUnit();
  if(next>=0)feedback.append(button('반복 연습 추천 · '+units[next].text,'secondary shadow-recommendation',()=>{
   if(!active()||requesting||capturing||assessing)return;nav.value=next;nav.onchange();
  }));
  if(options.savePractice)feedback.append(button('문장과 피드백을 스크랩에 저장','secondary',event=>{if(current()&&activeTake?.data)options.savePractice(activeTake.reference,(activeTake.data.tips||[]).join('\n').slice(0,1000),event.currentTarget)}));
  sentence.feedback(activeTake.data);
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
  if(!active()||requesting||assessing||full())return;
  if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}
  stopPlayback();const token=++recordEpoch;requesting=true;status.textContent='마이크 준비 중…';paint();
  try{
   const capturedKey=key(),reference=unit().text;
   const started=await recorder.start(()=>current()&&token===recordEpoch,()=>{if(document.hidden)throw Error('Hidden document');sentence.quiet()},(blob,duration)=>{
    if(token!==recordEpoch)return;requesting=capturing=false;stopPlayback();if(!current())return;
    if(blob.size){
     const take={key:capturedKey,reference,blob,duration,data:null,previous:takes().filter(t=>t.data).at(-1)?.data.metrics};
     if(session.attempts.length>=shadowTakeLimit)session.attempts.splice(session.attempts.indexOf(spareTake()),1);
     session.attempts.push(take);selectTake(take);
     if(blob.size>100&&duration>=2000){gardenCredit('shadow',reference,identity);reportPractice()}
     status.textContent='';
    }else{status.textContent='녹음이 비어 있어요. 이전 녹음은 유지됩니다.';paint()}
    if(closeAfterTake)options.close();
   });
   if(!current()||token!==recordEpoch)return;
   requesting=false;capturing=started&&recorder.state==='recording';paint();
   if(capturing&&mode.value==='together'){remaining=1;compare=false;listeningText=reference;player.start(reference)}
  }catch(e){if(current()&&token===recordEpoch){requesting=capturing=false;status.textContent=micMessage(e);paint()}}
 }
 // Only this button sends a take out. It opens directly above its answer, so nothing scrolls.
 async function analyze(){
  if(!active()||!activeTake||assessing||requesting||capturing||activeTake.data||activeTake.pending)return;
  const take=activeTake;assessing=true;stopPlayback();paint();
  try{
   if(!await confirmPronunciationTransfer()||!current())return;
   status.textContent='발음 분석 중…';
   // One in-flight assessment per take, even when closing/reopening the panel.
   take.pending=(async()=>{const encoded=await recordingWav(take.blob);if(identity!==qaIdentity())throw Error('세션이 변경되었습니다.');return learningApi('pronunciation',{reference:take.reference,audio:encoded,consent:true})})();
   try{take.data=await take.pending}finally{take.pending=null}
   if(current()&&take===activeTake){status.textContent='';paintHistory();if(!suspended)paintFeedback();paint()}
  }catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}
  finally{assessing=false;if(current())paint()}
 }
 function showUnit(){
  sentence.show(unit());options.remember(Number(nav.value));selectTake(takes().at(-1)||null);
  if(mode.value!=='read')void player.prepare?.(unit().text);
 }
 nav.onchange=()=>{if(active()){status.textContent='';showUnit()}};
 mode.onchange=()=>{session.mode=mode.value;stopPlayback();paint();if(mode.value!=='read')void player.prepare?.(unit().text)};
 loops.onchange=()=>{session.loops=loops.value};
 audio.addEventListener('play',()=>{if(!active()||capturing||requesting){audio.pause();return}remaining=0;compare=false;player.stop();paint()});
 audio.addEventListener('pause',paint);
 audio.addEventListener('ended',()=>{paint();if(audio.ended&&autoNext.checked&&current()&&!suspended&&!requesting&&!capturing&&!assessing&&activeTake&&activeTake===takes().at(-1)&&!activeTake.pending&&!(atEnd()&&options.isLast))step()});
 audio.addEventListener('error',()=>{if(current()&&activeTake&&url&&audio.error)status.textContent='녹음을 재생할 수 없어요. 다운로드하거나 다시 녹음해 주세요.'});
 volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=Number(volume.value)/100;
 speed.addEventListener('change',()=>audio.playbackRate=Number(speed.value));audio.playbackRate=Number(speed.value);
 const top=make('div','reader-dock-row');top.append(nav,next);
 actions.append(record);transport.mount(actions);dock.append(top,sentence.element,actions);
 const settings=make('details','shadow-studio-settings'),settingsBody=make('div','shadow-studio-settings-fields');
 settings.append(make('summary','','연습 설정'),settingsBody);settingsBody.append(modeField,loopField,field('재생 속도',speed),field('영어 음성',voice),field('음량',volume));const advance=field('녹음 재생 후 다음 문장',autoNext);advance.className='shadow-studio-autonext';settingsBody.append(advance);
 seek=diarySeekControl(dock);seek.bind(player);dock.append(settings);
 resultActions.append(compareButton,assess,download,remove);
 results.append(audio,resultActions,feedback,history,make('p','shadow-studio-hint','녹음은 이 화면을 나가면 사라져요.'));
 panel.append(dock,hint,status,results);
 offerStudyDock(dock);
 document.addEventListener('visibilitychange',background);
 registerInlineStudy(panel,{suspend(){undockReader(dock);suspended=true;closeAfterTake=false;stopPlayback();sentence.quiet();sentence.clearMarks();if(capturing)stopCapture();else if(requesting)cancelRequest()},dispose(){dead=true;recordEpoch++;capturing=false;syncGuard();document.removeEventListener('visibilitychange',background);undockReader(dock);recorder.dispose();if(player.dispose)player.dispose();else player.stop();sentence.quiet();sentence.clearMarks();clearAudio();releaseVoice()}});
 panel.requestClose=requestClose;
 // The availability check is advisory: a failed check does not prevent retry.
 inlineAssessment().then(d=>{if(current()&&!d.enabled)assess.title='발음 평가 서비스 상태를 확인해 주세요.'}).catch(()=>{});
 showUnit();
 return panel;
}
