// Private, server-backed drafts. The existing Save button is the only publishing action.
const activeNoteDrafts=new Map(), pendingNoteDrafts=new Set();
$('#teacherActivityLog').addEventListener('toggle',async()=>{if(!$('#teacherActivityLog').open||!admin||student||local||config.review)return;const identity=qaIdentity(),host=$('#teacherActivityItems'),status=$('#teacherActivityStatus');host.replaceChildren();status.textContent='불러오는 중…';try{const r=await api('admin/activity-log');if(identity!==qaIdentity()||currentStudioView!=='teacherProfile')return;for(const item of r.items)host.append(extraCard(item.action+' · '+item.student,seoulTimestamp(item.created)+' · '+item.detail));pageStudentCards(host,5);status.textContent=r.items.length?'':'변경 기록이 없습니다.'}catch(e){if(identity===qaIdentity())status.textContent=e.message}});

function noteDraftSnapshot(f){return {...StudioLessonNoteFields.snapshot(f,richValue(f)),...privateNoteChange(f)}}
// A private note may be saved before the lesson content exists. The refreshed draft
// no longer carries it once it equals the saved text.
async function savePrivateNoteOnly(f,owner,booking,text){
 await extraAction({action:'teacher_lesson_note',owner,booking,text});
 f.dataset.privateSaved=text;
 const draft=activeNoteDrafts.get(f);if(draft)queueNoteDraft(draft);
}
function noteDraftKey(x){return JSON.stringify(x)}
// Drafts save by themselves, so the ordinary states stay out of sight. Problems and a restored draft still show.
const quietNoteDraftStatus=/^(저장 중…|자동저장 준비됨|초안 불러오는 중…|✓ 초안 저장됨.*)$/;
function noteDraftStatus(s,message){if(activeNoteDrafts.get(s.form)===s){s.status.textContent=message;s.status.hidden=quietNoteDraftStatus.test(message);const failed=/실패|사용 불가/.test(message);if(s.retry)s.retry.hidden=!failed||!!s.loadFailed;if(s.copy)s.copy.hidden=!failed;s.keep.hidden=!s.conflict;s.load.hidden=!s.conflict?.draft;}}
function applyNoteDraft(s,d){StudioLessonNoteFields.applyDraft(s.form,d);s.form.elements.teacher_private.value=Object.hasOwn(d,'teacher_private')?d.teacher_private:s.form.dataset.privateSaved||'';syncPrivateNote(s.form);setRichEditor(s.form,d.text||'',d.rich);syncNoteWritingSummaries(s.form);showPreviousHomework(s.form);s.last=noteDraftKey(noteDraftSnapshot(s.form));}
// Homework saved after this draft fills the draft's empty field.
function draftWithHomework(s,d){
 const draft=d.draft;
 if(s.form.id!=='inlineNoteForm'||hasLessonHomework(draft.hw_previous))return draft;
 const when=s.booking==='new-date-note'&&draft.lesson_date?{date:draft.lesson_date,start:draft.lesson_start||'00:00'}:null;
 const value=lateHomework(previousHomeworkSource(allNotesData,allNoteBookings,s.owner,s.booking,Date.now(),when),d.history?.[0]?.updated);
 return value?{...draft,hw_previous:value}:draft;
}
function noteDraftHistory(s,history){if(activeNoteDrafts.get(s.form)!==s)return;s.versions.replaceChildren();for(const v of history||[])s.versions.add(new Option(seoulTimestamp(v.updated),String(v.id)));s.history.hidden=!s.versions.options.length;}
function stopDraftWatch(s){s.saves.cancel();s.observer?.disconnect();s.form.removeEventListener('input',s.onInput);s.paused=true;}
function watchNoteDraft(s){s.paused=false;s.form.addEventListener('input',s.onInput);const editor=s.form.querySelector('.rich-editor');if(editor){s.observer=new MutationObserver(s.onInput);s.observer.observe(editor,{childList:true,subtree:true,characterData:true,attributes:true});}}
function queueNoteDraft(s){if(s.paused||!admin||student||activeNoteDrafts.get(s.form)!==s)return;try{const draft=noteDraftSnapshot(s.form),key=noteDraftKey(draft);if(key===s.last&&!s.pending&&!s.saves.flight)return;s.pending=draft;pendingNoteDrafts.add(s);if(s.conflict)return;noteDraftStatus(s,'저장 중…');s.saves.schedule();}catch(e){noteDraftStatus(s,e.message);}}
// A second window changed this draft. Nothing is overwritten until the teacher chooses.
function noteDraftConflictMessage(s){return s.conflict.draft?'다른 창에서 이 일지의 초안이 바뀌었습니다. 남길 내용을 골라 주세요.':'다른 창에서 이미 저장했거나 삭제한 초안입니다. 일지 목록을 확인해 주세요.'}
function noteDraftConflictError(s){return Object.assign(Error(noteDraftConflictMessage(s)),{draftConflict:true})}
function showNoteDraftConflict(s,latest){s.conflict=latest;noteDraftHistory(s,latest.history);noteDraftStatus(s,noteDraftConflictMessage(s));}
function readNoteDraft(s){return api('admin/lesson-note-draft',{action:'get',owner:s.owner,booking:s.booking})}
async function sendNoteDraft(s,draft){
 const send=()=>api('admin/lesson-note-draft',{action:'save',owner:s.owner,booking:s.booking,expected:s.version,editor:s.editor,save_number:++s.saveNumber,draft});
 try{return await send()}
 catch(e){
  if(e.httpStatus!==409)throw e;
  const latest=await readNoteDraft(s);
  // Saving the lesson note clears its draft. When only that answer was lost, start a new draft.
  if(!latest.version&&s.published){s.version=0;return send()}
  showNoteDraftConflict(s,latest);
  throw noteDraftConflictError(s);
 }
}
// Both choices keep the other version in 수정 기록.
async function resolveNoteDraftConflict(s,useOther){
 if(!s.conflict||s.resolving||activeNoteDrafts.get(s.form)!==s)return;
 s.resolving=true;s.keep.disabled=s.load.disabled=true;
 const other=s.conflict;
 try{
  s.pending=noteDraftSnapshot(s.form);s.last='';s.version=other.version;s.conflict=null;
  noteDraftStatus(s,'저장 중…');
  await flushNoteDraft(s);
  if(!useOther||activeNoteDrafts.get(s.form)!==s)return;
  stopDraftWatch(s);applyNoteDraft(s,other.draft);s.last='';watchNoteDraft(s);queueNoteDraft(s);
 }catch(e){if(!s.conflict)showNoteDraftConflict(s,other);}
 finally{s.resolving=false;s.keep.disabled=s.load.disabled=false}
}
async function writeNoteDraft(s){
 if(!s.loaded)await s.ready;
 if(!s.pending||!admin||student)return false;
 if(s.loadFailed)throw Error('초안 버전을 확인하지 못했습니다. 편집 내용을 보관하고 다시 열어 주세요.');
 if(s.conflict)throw noteDraftConflictError(s);
 const draft=s.pending,key=noteDraftKey(draft);
 s.pending=null;
 if(key===s.last){noteDraftStatus(s,'✓ 초안 저장됨 · 학생에게는 아직 안 보임');return true}
 try{
  const d=await sendNoteDraft(s,draft);
  s.published=false;s.version=d.version;s.last=key;noteDraftHistory(s,d.history);
  noteDraftStatus(s,s.pending?'저장 중…':'✓ 초안 저장됨 · 학생에게는 아직 안 보임');
  return true;
 }catch(e){
  if(!s.pending)s.pending=draft;
  pendingNoteDrafts.add(s);noteDraftStatus(s,s.conflict?e.message:'저장 실패 · '+e.message);throw e;
 }
}
async function flushNoteDraft(s){
 s.saves.cancel();
 if(!s.loaded)await s.ready;
 await s.saves.settle();
}
function detachNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;queueNoteDraft(s);stopDraftWatch(s);activeNoteDrafts.delete(f);if(s.pending||s.saves.flight)flushNoteDraft(s).catch(()=>{});}
function forgetNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;stopDraftWatch(s);s.pending=null;pendingNoteDrafts.delete(s);activeNoteDrafts.delete(f);s.panel.remove();}
async function pauseNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;queueNoteDraft(s);stopDraftWatch(s);try{await flushNoteDraft(s)}catch(e){if(s.conflict)s.panel.scrollIntoView({block:'center'});throw e}s.published=s.booking!=='new-date-note';}
function resumeNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s||!s.paused)return;watchNoteDraft(s);}
function beginNoteDraft(f,owner,booking){const active=activeNoteDrafts.get(f),prior=[...pendingNoteDrafts].find(s=>s.owner===owner&&s.booking===booking)||active;if(active)detachNoteDraft(f);f.querySelector('.note-draft-panel')?.remove();if(!admin||student||local||config.review||!owner||!booking)return;
 const panel=make('div','note-draft-panel'),status=make('span','tiny','초안 불러오는 중…'),history=make('details','note-draft-history'),summary=make('summary','tiny','수정 기록'),versions=make('select');versions.setAttribute('aria-label','저장된 초안 수정 기록');const restore=button('복원','secondary compact-action',async()=>{if(activeNoteDrafts.get(f)!==s||!versions.value)return;try{stopDraftWatch(s);await flushNoteDraft(s);const latest=await api('admin/lesson-note-draft',{action:'get',owner,booking});const d=await api('admin/lesson-note-draft',{action:'version',owner,booking,version:Number(versions.value)});if(activeNoteDrafts.get(f)!==s)return;s.version=latest.version;applyNoteDraft(s,d.draft);s.last='';watchNoteDraft(s);queueNoteDraft(s);history.open=false;}catch(e){noteDraftStatus(s,e.message);resumeNoteDraft(f);}});history.append(summary,versions,restore);status.hidden=history.hidden=true;const retry=button('다시 저장','secondary compact-action',()=>flushNoteDraft(s).catch(e=>noteDraftStatus(s,'저장 실패 · '+e.message))),copy=button('복구용 복사','secondary compact-action',async()=>{if(!admin||student||activeNoteDrafts.get(f)!==s)return;const draft=noteDraftSnapshot(f);try{await copyStudioText([draft.title,draft.teaching_materials,draft.hw_previous,draft.text,draft.hw_today].filter(Boolean).join('\n\n'));noteDraftStatus(s,'복사했습니다. 저장 실패 상태라면 편집창을 유지해 주세요.')}catch(e){noteDraftStatus(s,'저장 실패 · 복사할 수 없습니다. 편집창을 유지해 주세요.')}});const keep=button('이 창 내용 사용','secondary compact-action',()=>resolveNoteDraftConflict(s,false)),load=button('다른 창 내용 사용','secondary compact-action',()=>resolveNoteDraftConflict(s,true));retry.hidden=copy.hidden=keep.hidden=load.hidden=true;panel.append(status,keep,load,retry,copy,history);(f.id==='inlineNoteForm'?f.querySelector('.lesson-note-actions'):f).prepend(panel);
 const s={form:f,owner,booking,panel,status,history,versions,retry,copy,keep,load,conflict:null,published:false,editor:crypto.randomUUID(),saveNumber:0,version:0,last:noteDraftKey(noteDraftSnapshot(f)),pending:null,loaded:false,paused:false};
 s.saves=StudioAutosave.createQueue({
  delay:1800,drain:true,valid:()=>!!admin&&!student,pending:()=>!!s.pending,
  write:()=>writeNoteDraft(s),onIdle:()=>{if(!s.pending)pendingNoteDrafts.delete(s)}
 });
 s.onInput=()=>queueNoteDraft(s);activeNoteDrafts.set(f,s);watchNoteDraft(s);
 s.ready=(async()=>{try{if(prior&&(prior.saves.flight||prior.pending)){try{await flushNoteDraft(prior)}catch(e){if(prior.owner===owner&&prior.booking===booking&&!prior.conflict)throw e;}}const d=await api('admin/lesson-note-draft',{action:'get',owner,booking});s.version=d.version;s.loaded=true;if(activeNoteDrafts.get(f)!==s)return;const edited=noteDraftKey(noteDraftSnapshot(f))!==s.last;if(!edited&&prior?.conflict&&prior.pending&&prior.owner===owner&&prior.booking===booking){
  // Reopened with the choice still open: bring back the text this window had.
  applyNoteDraft(s,prior.pending);s.last='';s.pending=prior.pending;pendingNoteDrafts.delete(prior);pendingNoteDrafts.add(s);showNoteDraftConflict(s,d);return;
 }if(edited&&!s.pending)queueNoteDraft(s);if(d.draft&&!s.pending&&!edited){applyNoteDraft(s,draftWithHomework(s,d));noteDraftStatus(s,'✓ 저장된 초안 복원됨 · 학생에게는 아직 안 보임');}else noteDraftStatus(s,s.pending?'저장 중…':'자동저장 준비됨');noteDraftHistory(s,d.history);if(s.pending)queueNoteDraft(s);}catch(e){s.loaded=true;s.loadFailed=true;noteDraftStatus(s,'자동저장 사용 불가 · '+e.message);}})();
}
window.addEventListener('online',()=>{for(const s of pendingNoteDrafts)if(s.pending)flushNoteDraft(s).catch(()=>{});});
window.addEventListener('beforeunload',e=>{if([...pendingNoteDrafts].some(s=>s.pending||s.saves.flight)){e.preventDefault();e.returnValue='';}});

