// Canonical browser voice selection for practice and mock-exam listening.
function configureStudyUtterance(u,voice,speed,volume){
 u.lang='en-US';u.rate=Number(speed.value);u.volume=Number(volume.value)/100;
 const vs=speechSynthesis.getVoices().filter(v=>/^en[-_]/i.test(v.lang));
 u.voice=vs.find(v=>v.voiceURI===voice.value)||vs.find(v=>v.lang==='en-US')||vs[0]||null;
 if(u.voice)u.lang=u.voice.lang;
}
function inlineAssessment(){const owner=qaIdentity();if(inlineAssessmentOwner!==owner||!inlineAssessmentPromise){inlineAssessmentOwner=owner;inlineAssessmentPromise=learningApi('pronunciation').catch(e=>{if(inlineAssessmentOwner===owner)inlineAssessmentPromise=null;throw e})}return inlineAssessmentPromise}
function activateInlineStudy(panel){if(!panel.isConnected||(!canUseVocabulary()&&qaIdentity()!=='teacher'))return false;document.dispatchEvent(new Event('studio:study-playback'));if(activePractice){activePractice.dispose();activePractice=null}if(activeInlineStudy!==panel){inlineStudyPanels.get(activeInlineStudy)?.suspend();activeInlineStudy=panel;}if(floatingReader&&!panel.contains(floatingReader))undockReader();return true}
document.addEventListener('studio:journal-playback',()=>{if(activeInlineStudy)suspendInlineStudy()});
function suspendInlineStudy(){inlineStudyPanels?.get(activeInlineStudy)?.suspend();activeInlineStudy=null;undockReader()}
function disposeInlineStudy(root){for(const [panel,control] of inlineStudyPanels){if(!panel.isConnected||(root&&root.contains(panel))){control.dispose();inlineStudyPanels.delete(panel);if(activeInlineStudy===panel)activeInlineStudy=null}}}
function registerInlineStudy(panel,control){const previous=inlineStudyPanels.get(panel);if(previous&&previous!==control){previous.dispose();if(activeInlineStudy===panel)activeInlineStudy=null}inlineStudyPanels.set(panel,control)}
