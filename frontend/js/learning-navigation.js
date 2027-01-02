let vocabPage=1,vocabOwner=null,vocabItems=[];
function canViewMyNotes(){return !!student?.id&&!admin&&!student?.guest_trial}
function canUseVocabulary(){return canViewMyNotes()&&!config.review&&!window.studioMockExam}
const myLessonTabsConfig=[['journey','journeyTab','journeyPanel'],['vocab','vocabTab','notesPanel'],['speaking','speakingSimulationTab','speakingSimulationPanel']];
const lessonWorkspaceTabsConfig=[['lessons','lessonNotesSubTab','lessonNotesTabPanel'],['materials','learningInboxOpen','studentMaterialsPage']];
// Lesson notes and materials are part of My Notebook, beside notes, words, scraps and mistakes.
const inNotebook=tab=>['vocab','lessons','materials'].includes(tab);
let activeLearningTab='journey';
function paintNotebookNavigation(active){
 const lessons=active!=='vocab';
 $('#notebookNavigation').classList.toggle('hidden',!canViewMyNotes()||!inNotebook(active));
 $('#lessonNotesOpen').setAttribute('aria-pressed',String(lessons));
 for(const pane of document.querySelectorAll('#notebookNavigation [data-notebook-pane]'))
  pane.setAttribute('aria-pressed',String(!lessons&&!$('#'+pane.getAttribute('aria-controls')).hidden));
 $('#vocabTab').setAttribute('aria-controls',lessons?'lessonWorkspace':'notesPanel');
}
function paintLearningTabs(tabs,active,focus=false){
 for(const [key,tabId,panelId] of tabs){
  const selected=active===key,tab=$('#'+tabId);
  setStudioPanelVisible($('#'+panelId),selected);
  if(selected&&focus&&tabs===myLessonTabsConfig){
   const panel=$('#'+panelId);panel.tabIndex=-1;panel.focus();
  }
  if(tabId==='vocabTab')continue;
  tab.setAttribute('aria-selected',String(selected));
  tab.tabIndex=selected?0:-1;
  if(selected&&focus&&tabs!==myLessonTabsConfig)tab.focus();
 }
}
function selectMyLessonTab(tab,focus=false){if(tab!=='vocab')suspendInlineStudy();
 if(tab==='speaking'&&window.studioSelectedStudentPreview)tab='journey';
 const allowed=canViewMyNotes(),materialsAllowed=allowed&&!config.review&&!publicPage,active=allowed&&(inNotebook(tab)||myLessonTabsConfig.some(([key])=>key===tab))&&(!['materials','speaking'].includes(tab)||materialsAllowed)?tab:'journey';
 if(allowed&&active!=='materials'&&!window.studioMockExam)rememberNavigationChoice('learning',active);
 window.blissfulAnalytics?.learningTab(active);
 $('#myLessonTabs').classList.toggle('hidden',!allowed);
 $('#learningInboxOpen').classList.toggle('hidden',!materialsAllowed);
 $('#lessonWorkspaceTabs').classList.toggle('hidden',!materialsAllowed);
 $('#speakingSimulationTab').classList.toggle('hidden',!materialsAllowed||!!window.studioSelectedStudentPreview);
 $('#vocabForm').querySelectorAll('input,textarea,button').forEach(el=>el.disabled=!!config.review);
 $('#notesReviewHint').classList.toggle('hidden',!config.review);
 const panel=$('#lessonNotesPanel'),journey=$('#journeyPanel'),target=student?.guest_trial?journey:$('#lessonNotesTabPanel');if(panel.parentElement!==target)target.append(panel);
 panel.classList.remove('hidden');
 activeLearningTab=active;
 paintLearningTabs(myLessonTabsConfig,inNotebook(active)?'vocab':active,focus);
 setStudioPanelVisible($('#notesPanel'),active==='vocab');
 setStudioPanelVisible($('#lessonWorkspace'),inNotebook(active)&&active!=='vocab');
 paintNotebookNavigation(active);
 paintLearningTabs(lessonWorkspaceTabsConfig,active);
 window.studioSpeakingSimulation?.sync();
 if(active==='vocab')window.studioNotes?.enter();else window.studioNotes?.leave();
 if(active==='speaking')ensureSpeakingScripts();
 syncMobileNav();
}
function activateMyLessonTab(tab,focus=false){if(!canViewMyNotes()||(tab==='speaking'&&(config.review||publicPage)))return;if(tab!=='speaking'&&currentStudioView==='myLessons'&&window.studioSpeakingSimulation?.canLeave()===false)return;if(tab==='materials'){if(config.review||publicPage)return;openMaterials().catch(e=>$('#studentMaterialsList').textContent=e.message);if(focus)$('#learningInboxOpen').focus();return;}
 if(currentStudioView!=='myLessons'){view('myLessons',false,{learningTab:tab,focusTab:focus});return;}
 if(activeLearningTab===tab){if(focus)selectMyLessonTab(tab,true);return;}
 selectMyLessonTab(tab,focus);
 if(!local&&!publicPage&&currentStudioView==='myLessons'){const u=new URL(location.href);u.searchParams.set('tab',tab);if(u.href!==location.href)history.pushState({},'',u.href)}
 if(tab==='journey')void refreshLearningProgress();
 if(tab==='vocab')loadVocabulary().catch(e=>setStudioNotice($('#vocabStatus'),e.message,'error'));
 if(tab==='lessons')loadHistory().catch(e=>$('#studentRecords').textContent=e.message);
}
$('#journeyTab').onclick=()=>activateMyLessonTab('journey');
// The tab keeps the notebook that is already open.
$('#vocabTab').onclick=()=>{if(!inNotebook(activeLearningTab))activateMyLessonTab('vocab')};
$('#speakingSimulationTab').onclick=()=>activateMyLessonTab('speaking');
function bindLearningTabKeys(root,config,activate){
 root.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key)||!canViewMyNotes())return;
  const tabs=config.filter(([,id])=>$('#'+id).getClientRects().length);const current=tabs.findIndex(([,id])=>id===e.target.id);if(current<0)return;e.preventDefault();
  const next=e.key==='Home'?0:e.key==='End'?tabs.length-1:(current+(['ArrowLeft','ArrowUp'].includes(e.key)?-1:1)+tabs.length)%tabs.length;activate(tabs[next]);});
}

bindLearningTabKeys($('#lessonWorkspaceTabs'),lessonWorkspaceTabsConfig,([tab,id])=>{activateMyLessonTab(tab);$('#'+id).focus();});
$('#lessonNotesSubTab').onclick=()=>activateMyLessonTab('lessons');

$('#reviewPerksOpen').onclick=()=>{const dialog=$('#reviewPerksDialog');resetStudioFeatureDescriptions(dialog);dialog.showModal();};
$('#reviewPerksClose').onclick=()=>$('#reviewPerksDialog').close();

