/* Revocable, account-scoped consent for distinct learning transfers. */
const StudioStudyNotices=(()=>{
 const policies=Object.freeze({
  listening:{label:'듣기',title:'Azure Speech · 음성 생성',key:'blissful-azure-reading-consent-v3:',value:'yes',action:'동의하고 듣기',message:region=>'선택한 학습 문장을 Microsoft Azure Speech에 HTTPS로 전송해 음성을 생성합니다. 처리 장소: '+region+'. 실시간 합성 입력·출력은 Microsoft에 별도로 보관되지 않으며, 스튜디오는 생성 음성과 단어 위치를 최대 30일간 비공개 보관합니다. 개인정보가 담긴 글은 전송하지 마세요. 취소해도 다른 수업 기능을 이용할 수 있습니다.'},
  shadowing:{label:'Shadowing · 발음 피드백',title:'Azure Speech · 발음 평가',key:'blissful-pronunciation-consent-v1:',value:'yes',action:'동의하고 평가하기',message:region=>'발음 평가를 위해 최대 30초 녹음과 연습 문장을 Microsoft Azure Speech에 HTTPS로 전송합니다. 처리 장소: '+region+'. 실시간 평가 데이터는 Microsoft에 별도로 보관되지 않으며, 스튜디오는 평가용 녹음을 별도 저장하지 않습니다. 취소해도 녹음과 다시 듣기는 가능합니다.'},
  speakingPronunciation:{label:'Speaking · 발음 피드백',title:'Azure Speech · 말하기 발음 평가',key:'blissful-speaking-pronunciation-consent-v1:',value:'yes',action:'동의하고 평가하기',message:region=>'발음 피드백을 요청할 때만 답변 녹음 앞부분 최대 30초를 Microsoft Azure Speech에 전송하여 인식된 구간의 발음과 유창성을 평가합니다. 처리 장소: '+region+'. 질문, 목표 등급, 변환문은 전송하지 않습니다. 평가용 녹음과 결과는 스튜디오 서버에 별도 저장하지 않습니다. 개인정보가 담긴 답변은 전송하지 마세요. 취소해도 녹음과 다시 듣기는 가능합니다.'},
  speaking:{label:'OPIc / TOSS · AI 답변 피드백',title:'OpenAI · Speaking AI 분석',key:'blissful-speaking-ai-consent-v3:',value:'yes',action:'동의하고 분석하기',message:()=> '자동 텍스트 변환을 선택하고 시험 시작 전에 동의하면 실전 모의고사는 시험 종료 후, 연습 모의고사는 답변 종료 후 답변 녹음을 최대 120초씩 나누어 OpenAI에 HTTPS로 전송합니다. 자동 변환을 끄면 직접 요청할 때만 전송합니다. 긴 답변은 여러 번의 변환 요청으로 처리되며 일일 사용 한도가 적용됩니다. AI 다듬기와 추천 답변을 요청하면 답변 텍스트, 연습 문제 및 목표 등급을 전송합니다. 전체 AI 피드백 요청 시 녹음된 문항의 변환문을 순서대로 분석합니다. 계정 정보, 설문 응답 전체는 보내지 않습니다. 미국 및 공개된 재수탁업체의 처리 국가에서 처리되며, API 데이터는 기본적으로 모델 학습에 사용되지 않고 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다. 개인정보를 말하거나 입력하지 마세요. 동의하지 않아도 녹음과 다시 듣기는 가능합니다.'},
  speakingExam:{label:'OPIc / TOSS · 모의고사 리포트',title:'OpenAI · Azure Speech · 모의고사 리포트',key:'blissful-speaking-exam-consent-v2:',value:'yes',action:'동의하고 시작하기',message:region=>'시험이 끝나면 아래 세 가지를 자동으로 진행합니다. ① 답변 녹음을 최대 120초씩 나누어 OpenAI에 전송해 텍스트로 변환하고, 전체 질문과 변환한 답변으로 비공식 예상 범위와 연습할 점을 분석합니다. ② 녹음한 모든 답변을 처음부터 끝까지 최대 30초씩 나누어 Microsoft Azure Speech에 전송해 발음과 유창성을 확인합니다. 지문 낭독은 지문도 함께 전송합니다. 처리 장소: '+region+'. ③ '+(typeof window!=='undefined'&&window.studioMockExam?'녹음, 답변, 리포트를 스튜디오에 전달하며 관리자가 확인할 수 있습니다. 회원가입하면 내 계정으로 옮겨 다시 볼 수 있습니다.':'녹음, 답변, 리포트를 My Progress에 저장합니다. 본인과 원본 열람 권한이 있는 수업 담당자만 볼 수 있고, 최근 60개를 보관하며 언제든 삭제할 수 있습니다.')+' 계정 정보와 설문 응답은 보내지 않습니다. OpenAI는 미국 및 공개된 재수탁업체의 처리 국가에서 처리하며, API 데이터는 기본적으로 모델 학습에 사용되지 않고 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다. 일일 사용 한도가 적용됩니다. 개인정보를 말하지 마세요. 동의하지 않아도 시험을 보고 녹음을 다시 들을 수 있으며, 이때는 자동으로 전송하거나 저장하지 않습니다.'},
  vocabCorrection:{label:'영작 · AI 다듬기',title:'OpenAI · 영작 다듬기',key:'blissful-vocab-correction-consent-v1:',value:'true',encode:true,action:'동의하고 다듬기',message:()=> '직접 다듬기를 요청한 영어 문장과 연습할 영어 표현만 OpenAI(미국 및 재수탁업체의 처리 국가)에 HTTPS로 전송합니다. 계정 정보와 녹음은 보내지 않습니다. API 데이터는 기본적으로 모델 학습에 사용되지 않으며 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다(법적·안전상 예외). 개인정보가 포함된 문장은 전송하지 마세요. 동의하지 않아도 문장을 작성하고 저장할 수 있습니다.'},
  contentCorrection:{label:'콘텐츠 · AI 답변 교정',title:'OpenAI · 콘텐츠 답변 교정',key:'blissful-content-correction-consent-v1:',value:'yes',action:'동의하고 교정하기',message:()=> '직접 교정을 요청한 영어 답변, 질문 및 관련 원문 일부(최대 3,000자)를 OpenAI(미국 및 재수탁업체의 처리 국가)에 HTTPS로 전송합니다. 계정 정보와 녹음은 보내지 않습니다. API 데이터는 기본적으로 모델 학습에 사용되지 않으며 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다(법적·안전상 예외). 개인정보가 포함된 답변이나 원문은 전송하지 마세요. 취소해도 학습을 계속할 수 있습니다.'},
  dictionary:{label:'AI 사전',title:'OpenAI · AI 사전',key:'blissful-dictionary-consent-v1:',value:'true',encode:true,action:'동의하고 찾기',message:()=> '직접 찾은 단어나 문장과 그 앞뒤 본문(최대 약 1,500자)을 OpenAI(미국 및 재수탁업체의 처리 국가)에 HTTPS로 전송해 문맥에 맞는 뜻을 찾습니다. 계정 정보, 문서 제목, 녹음은 보내지 않습니다. API 데이터는 기본적으로 모델 학습에 사용되지 않으며 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다(법적·안전상 예외). 개인정보가 담긴 글은 찾지 마세요. 동의하지 않아도 외부 사전과 단어장을 이용할 수 있습니다.'},
  noteAI:{label:'내 노트 · AI 다듬기',title:'OpenAI · 노트 AI 다듬기',key:'blissful-note-ai-consent-v1:',value:'yes',action:'동의하고 사용하기',message:()=> '선택한 글(선택하지 않으면 노트 본문)만 OpenAI(미국 및 재수탁업체의 처리 국가)에 HTTPS로 전송합니다. 제목, 사진, 첨부 문서, 계정 정보는 보내지 않습니다. API 데이터는 기본적으로 학습에 사용되지 않으며 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다(법적·안전상 예외). 개인정보가 담긴 글은 선택하지 마세요. 취소해도 노트와 사전 링크를 이용할 수 있습니다.'},
  correction:{label:'AI 다듬기',title:'OpenAI · AI 다듬기',key:'ai_journal_openai_consent_v1:',value:'true',encode:true,action:'동의하기',message:()=> '영어 일기 본문만 OpenAI(미국 및 재수탁업체의 처리 국가)에 HTTPS로 전송해 다듬은 글과 학습 설명을 생성합니다. 제목, 사진, 녹음, 계정 정보는 별도로 보내지 않습니다. API 데이터는 기본적으로 학습에 사용되지 않으며 오남용 감시 기록은 기본 최대 30일 보관될 수 있습니다(법적·안전상 예외). 개인정보가 담긴 글은 전송하지 마세요. 취소해도 일기를 작성하고 저장할 수 있습니다.'}
 });
 const pending=new Map();
 const storage=()=>typeof window!=='undefined'&&window.studioSampleSession?previewStore:localStorage;
 function key(kind,owner){const p=policies[kind];return p.key+(p.encode?encodeURIComponent(owner):owner)}
 function remembered(kind,owner){if(!owner)return false;try{return storage().getItem(key(kind,owner))===policies[kind].value}catch{return false}}
 function clear(kind,owner){if(!owner)return false;try{storage().removeItem(key(kind,owner));return true}catch{return false}}
 function remember(kind,owner){if(!owner)return;try{storage().setItem(key(kind,owner),policies[kind].value)}catch{}}
 function request(kind,{owner='',current=()=>true,region='개인정보처리방침의 리전',preferRemember=false,settings=false}={}){
  if(!current())return Promise.resolve(false);
  if(remembered(kind,owner))return Promise.resolve(true);
  const p=policies[kind],id=kind+':'+owner;
  if(pending.has(id))return pending.get(id);
  let dialog;
  const promise=new Promise(resolve=>{
   dialog=make('dialog','azure-reading-consent studio-compact-dialog');dialog.setAttribute('aria-label',p.title);const title=make('h3','',p.title),msg=make('p','',p.message(region)+' 자세한 내용은 개인정보처리방침을 확인해 주세요.');
   const label=make('label','azure-consent-check'),check=make('input');check.type='checkbox';check.checked=!!owner&&preferRemember;label.hidden=!owner;label.append(check,make('span','','앞으로 표시하지 않기 (이 브라우저)'));
   let agreed=false;
   const actions=make('div','board-actions');
   actions.append(button('취소','secondary',()=>dialog.close()),button(settings?'동의하기':p.action,'primary',()=>{
    if(current()){agreed=true;if(check.checked&&owner)remember(kind,owner)}
    dialog.close();
   }));
   dialog.append(title,msg,label,actions);
   dialog.addEventListener('close',()=>resolve(agreed&&current()),{once:true});
   try{showTemporaryDialog(dialog)}catch{resolve(false)}
  });
  pending.set(id,promise);
  promise.then(()=>pending.delete(id),()=>{pending.delete(id);dialog?.remove()});
  return promise;
 }
 return Object.freeze({policies,remembered,clear,remember,request});
})();
