/* Original practice questions, not official or reproduced exam items. */
import {createQuestionBank} from './question-bank.mjs';

// Each instance owns its edits, blocked items and released questions.
export function createSpeakingExam(bank=createQuestionBank()){
 const {topicSets,unexpected,related,comparisonPool,opinionPool,scenarios,information,readPassages,responseClusters,infoSets,opinions,pictures}=bank;
 // A stable slot identifies the individual prompt within a linked exam group.
 let edits=new Map(),blocked=new Set(),difficulty=new Map(),aliases=new Map();
 const extraLists={'opic:related':related,'toss:read':readPassages,'toss:opinion':opinions};
 const intro='To begin, please introduce yourself.';
 const clusters={...topicSets,...unexpected};
 const groupKey=q=>q.bankKey||'opic:intro';
 function decorate(items){
  const slots=new Map();
  for(const q of items){
   const group=groupKey(q),offset=slots.get(group)||0;
   q.itemId=group+'#'+offset;slots.set(group,offset+1);
   const edit=edits.get(q.itemId);
   if(edit?.prompt&&group!=='opic:intro')q.prompt=edit.prompt;
   if(edit?.hint)q.hint=edit.hint;
   if(edit?.example&&q.picture)q.pictureExample=edit.example;
  }
  return items;
 }
 function catalog(level=3){
  const groups=new Map();
  function add(q){
   if(!q.prompt)return;
   const key=groupKey(q);
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(q);
  }
  const keys=Object.keys(pictures);
  const size=Math.max(keys.length,readPassages.length,responseClusters.length,infoSets.length,opinions.length);
  for(let i=0;i<size;i++){
   const all=toss([keys[i%keys.length],keys[(i+1)%keys.length]],Math.random,[],[i%readPassages.length,(i+1)%readPassages.length,i%responseClusters.length,i%infoSets.length,i%opinions.length]);
   for(const [offset,count] of [[0,readPassages.length],[2,keys.length],[4,responseClusters.length],[7,infoSets.length],[10,opinions.length]]){
    if(i>=count)continue;
    for(const q of all.slice(offset,offset+(offset===4||offset===7?3:1)))add(q);
   }
  }
  add(opicFirst({topics:[],level})[0]);
  for(const [topic,variants] of Object.entries(clusters)){
   variants.forEach((_,i)=>decorate(topicCluster(topic,level,i)).forEach(add));
  }
  scenarios.forEach((scenario,i)=>decorate(rolePlay(i,level,true)).forEach(add));
  // Retain independent prompts for targeted practice and archived retries.
  related.forEach((_,i)=>add(decorate([experience(i)])[0]));
  comparisonPool.forEach((_,i)=>decorate(discussion(i,i<9?[2,3,5][Math.floor(i/3)]:level)).forEach(add));
  return [...groups.values()].flat();
 }
 function signature(text){
  const synonym={journey:'trip',vacation:'holiday',film:'movie',films:'movie',cinema:'theater',workout:'exercise',exercising:'exercise',favourite:'favorite',residence:'home',house:'home',dwelling:'home',reside:'live',usually:'normally',often:'frequently',prepare:'plan',planning:'plan',purchase:'buy',purchasing:'buy',friends:'friend',commuting:'commute',books:'book',movies:'movie',trips:'trip',changed:'change',enjoy:'like',memorable:'unforgettable'};
  const stop=new Set('a an the or and of on to in is are it your you have had tell me how about what when which do did would could should can will explain give provide examples example please like describe share usually normally i my for with from that this was there some'.split(' '));
  return new Set((text.toLowerCase().match(/[a-z0-9]+/g)||[]).map(w=>synonym[w]||w).filter(w=>!stop.has(w)));
 }
 function similar(a,b){
  if(!a||!b)return false;
  if(a.trim().toLowerCase()===b.trim().toLowerCase())return true;
  const left=signature(a),right=signature(b);
  const common=[...left].filter(w=>right.has(w)).length;
  return common>=2&&common===Math.min(left.size,right.size)&&common/Math.max(left.size,right.size)>=0.86;
 }
 const baseLengths=new Map();
 function configure(settings={}){
  for(const [list,size] of baseLengths)list.length=size;
  baseLengths.clear();
  bank.releaseThrough(settings.edition);
  edits=new Map();blocked=new Set();difficulty=new Map();aliases=new Map();

  for(const entry of settings.changes||[]){
   const key=entry.id.split('#')[0],cut=key.lastIndexOf(':'),list=extraLists[key.slice(0,cut)],i=Number(key.slice(cut+1));
   if(key==='opic:intro'&&(entry.disabled||entry.equivalent))continue;
   if(list&&i>=500&&i<1000&&entry.prompt){
    if(!baseLengths.has(list))baseLengths.set(list,list.length);
    list[i]=entry.prompt;
   }
   edits.set(entry.id,entry);
   if(entry.disabled)blocked.add(key);
   if(entry.difficulty) difficulty.set(key,entry.difficulty);
   if(entry.equivalent)aliases.set(key,entry.equivalent.split('#')[0]);
  }
  for(const [id,value] of Object.entries(settings.levels||{})){
   const group=id.split('#')[0];if(!difficulty.has(group))difficulty.set(group,value);
  }
  const rows=catalog();
  const postings=new Map();
  for(const q of rows){
   if(q.picture||!q.prompt||blocked.has(groupKey(q)))continue;
   const words=signature(q.prompt),counts=new Map();
   for(const word of words){
    const key=q.type+'|'+word;
    if(!postings.has(key))postings.set(key,[]);
    for(const other of postings.get(key))counts.set(other,(counts.get(other)||0)+1);
   }
   const match=[...counts].find(([other,n])=>other.group!==groupKey(q)&&n>=2&&n===Math.min(words.size,other.size)&&n/Math.max(words.size,other.size)>=0.86);
   if(match){aliases.set(groupKey(q),match[0].group);continue;}
   const record={size:words.size,group:groupKey(q)};
   for(const word of words)postings.get(q.type+'|'+word).push(record);
  }
  for(const [key,other] of aliases)if(!blocked.has(other))blocked.add(key);
 }
 function available(key){return !blocked.has(key);}
 function recall(ids,level=3){
  const rows=catalog(level);
  const wanted=new Set(ids),chosen=new Set();
  for(const q of rows)if(wanted.has(q.itemId)&&available(groupKey(q)))chosen.add(groupKey(q));
  const result=[];
  for(const key of chosen){
   const group=rows.filter(q=>groupKey(q)===key);
   if(result.length+group.length>15)break;
   result.push(...group);
  }
  return result;
 }
 const option=(label,topic)=>({label,topic});
 const survey=[
  {title:'현재 어떤 일을 하고 있나요?',options:[option('회사 또는 사업체에서 근무','work'),option('재택 근무 또는 프리랜서','work'),option('교육 분야 근무','work'),option('현재 일을 하지 않음',null)]},
  {title:'현재 공부하는 과정이 있나요?',options:[option('학교나 대학에서 공부','study'),option('직업 교육 또는 자격증 공부','study'),option('개인적으로 공부','study'),option('현재 공부하지 않음',null)]},
  {title:'어떤 형태의 거주지에서 생활하나요?',options:[option('개인 주택 또는 아파트에서 혼자','home'),option('가족과 함께','home'),option('친구 또는 룸메이트와 함께','home'),option('기숙사 또는 공동 주거 공간','home')]},
  {title:'여가 시간에 주로 무엇을 하나요?',multiple:true,options:[option('영화나 드라마 보기','movies'),option('공원 산책','parks'),option('쇼핑하기','shopping'),option('카페나 식당 방문','meals'),option('친구나 가족 만나기','friends'),option('해당 없음',null)]},
  {title:'즐기는 취미가 있나요?',multiple:true,options:[option('음악 감상','music'),option('독서','reading'),option('요리하기','meals'),option('창작 활동이나 기타 취미','hobbies'),option('해당 없음',null)]},
  {title:'평소 어떤 운동을 하나요?',multiple:true,options:[option('걷기 또는 조깅','exercise'),option('헬스 또는 스포츠','exercise'),option('수영','swimming'),option('야외 활동','parks'),option('운동하지 않음',null)]},
  {title:'휴가나 쉬는 날에는 무엇을 하나요?',multiple:true,options:[option('국내 여행','travel'),option('해외 여행','travel'),option('친구나 가족 방문','friends'),option('집에서 휴식','staycation'),option('해당 없음',null)]}
 ];
 function validSurvey(answers){
  return Array.isArray(answers)&&answers.length===survey.length&&survey.every((group,i)=>{
   const row=answers[i];
   return Array.isArray(row)&&row.length>0&&row.length<=group.options.length&&
    new Set(row).size===row.length&&row.every(index=>Number.isInteger(index)&&group.options[index]&&
     (row.length===1||(group.multiple&&group.options[index].topic!==null)));
  });
 }
 const assessment=[
  '익숙한 단어나 매우 짧은 표현으로 기본적인 의미를 전달할 수 있다.',
  '간단한 질문에 짧은 문장으로 답할 수 있지만 긴 설명은 어렵다.',
  '일상적인 상황에서 여러 문장을 사용해 경험이나 습관을 설명할 수 있다.',
  '익숙한 주제에 대해 구체적인 이유와 예시를 포함해 말할 수 있다.',
  '과거와 현재를 비교하고 예상치 못한 문제를 설명하거나 해결할 수 있다.',
  '다양한 주제에 대해 논리적인 의견을 제시하고 복잡한 상황을 자세히 논의할 수 있다.'
 ];
 // One-line choices for the prep screen; the full description shows on the selected row.
 const levelLabels=['단어 위주로 말해요','짧은 문장으로 답해요','경험을 여러 문장으로 말해요','이유와 예시까지 말해요','비교하고 문제를 설명해요','의견을 논리적으로 말해요'];
 const surveyLabels=['일','공부','거주','여가','취미','운동','휴가'];
 // Common targets only. Archived sessions may still carry any ten-point score.
 const goalChoices={toss:['50','80','100','110','120','130','140','150','160','170','180','190','200']};
 const opicDescriptions={
  NL:'단어 위주로 의미 전달',NM:'암기한 표현 중심으로 답변',NH:'짧은 문장으로 기본 질문에 답변',IL:'익숙한 일상 질문에 문장으로 답변',
  IM1:'익숙한 주제에 여러 문장 (IM 하위)',IM2:'익숙한 주제에 여러 문장 (IM 중간)',IM3:'익숙한 주제에 여러 문장 (IM 상위)',
  IH:'예상 밖 상황 설명·대처',AL:'연결된 이야기와 복잡한 상황 해결'
 };
 // Korean TOEIC Speaking score mapping (YBM/ETS); 0–50 does not distinguish NL and NM.
 // IM sublevels are ordered scores, not independently published response rubrics.
 const tossBands=[
  [50,'NL/NM','암기한 표현·기초 의사소통'],
  [80,'NH','짧은 의견, 근거 설명은 제한적'],
  [100,'IL','간단한 문장, 복잡한 설명은 어려움'],
  [110,'IM1','기초 정보와 일상 대화 (IM 하위)'],[120,'IM2','기초 정보와 일상 대화 (IM 중간)'],[130,'IM3','기초 정보와 일상 대화 (IM 상위)'],
  [150,'IH','관련 의견과 이유 전달'],[170,'AL','업무 설명·의견을 연결해 전달'],
  [190,'AM','복잡한 요청과 의견을 효과적으로 설명'],[200,'AH','정확하고 명료한 업무 의사소통']
 ];
 const goals={opic:Object.keys(opicDescriptions),toss:Array.from({length:21},(_,i)=>String(i*10))};
 function goalOption(exam,value){
  if(exam==='opic')return value+' · '+opicDescriptions[value];
  const band=tossBands.find(([maximum])=>Number(value)<=maximum);
  return value+'점 '+band[1]+' · '+band[2];
 }
 goalChoices.opic=goals.opic;
 // Every level in one short row, shown under the goal buttons.
 function goalGuide(exam){
  if(exam==='opic')return goals.opic.map(value=>({name:value,range:'',text:opicDescriptions[value],values:[value]}));
  return tossBands.map(([maximum,name,text],i)=>{
   const minimum=i?tossBands[i-1][0]+10:0;
   return {name,range:(minimum===maximum?'':minimum+'–')+maximum+'점',text,values:goals.toss.filter(v=>Number(v)>=minimum&&Number(v)<=maximum)};
  });
 }
 const goalLabel=(exam,value)=>!value?'정하지 않음':exam==='opic'?value:tossBands.find(([maximum])=>Number(value)<=maximum)[1].split('/')[0]+' '+value;
 const topicKey=topic=>'opic:topic:'+topic+':';
 function surveyTopics(answers,random=Math.random,history=[]){
  const selected=new Set();
  survey.forEach((group,i)=>{
   for(const index of answers[i]||[]){
    const topic=group.options[index]?.topic;
    if(topic)selected.add(topic);
   }
  });
  // A targeted retry can bypass the survey. Never infer work, study or hobbies.
  if(!selected.size)selected.add('home');
  const seen=recentKeys(history);
  function ranked(topics){
   const choices=topics.map(topic=>{
    const prefix=topicKey(topic),keys=clusters[topic].map((_,i)=>prefix+i).filter(available);
    const ages=keys.map(k=>seen.lastIndexOf(k));
    return {topic,count:ages.filter(n=>n>=0).length,last:Math.max(...ages),tie:random()};
   }).filter(row=>row.last!==-Infinity);
   return choices.sort((a,b)=>a.count-b.count||a.last-b.last||a.tie-b.tie).map(row=>row.topic);
  }
  const chosen=ranked([...selected]).slice(0,2);
  const surprise=ranked(Object.keys(unexpected).filter(topic=>!selected.has(topic)));
  // A sparse survey can yield two unexpected sets. The last is always outside the survey.
  const topics=chosen.concat(surprise.slice(0,3-chosen.length));
  if(topics.length!==3)throw Error('사용 가능한 돌발 주제가 부족합니다.');
  return topics;
 }
 const q = (type,prompt,prep,answer,extra={})=>({type,prompt,prep,answer,...extra});
 const pick=(items,random)=>items[Math.max(0,Math.min(items.length-1,Math.floor(random()*items.length)))];
 function recentKeys(value){return Array.isArray(value)?value.filter(key=>typeof key==='string'&&key.length<=100).slice(-1024):[]}
 function freshIndex(items,prefix,history,random,exclude=[],desired=0){
  const seen=recentKeys(history),candidates=items.map((_,i)=>i).filter(i=>!exclude.includes(i)&&available(prefix+i));
  if(!candidates.length)throw Error('문제은행에서 사용 가능한 문항이 부족합니다.');
  const ages=candidates.map(i=>seen.lastIndexOf(prefix+i)),least=Math.min(...ages);
  const fresh=candidates.filter((_,i)=>ages[i]===least);
  const matched=desired?fresh.filter(i=>difficulty.get(prefix+i)===desired):[];
  if(matched.length&&random()<0.7)return pick(matched,random);
  return pick(fresh,random);
 }
 function toss(pictureKeys,random,history=[],fixed=null,desired=0){
  const draw=(items,kind,exclude=[])=>freshIndex(items,'toss:'+kind+':',history,random,exclude,desired);
  const first=fixed?fixed[0]:draw(readPassages,'read');
  const [second,cluster,infoIndex,opinion]=fixed?fixed.slice(1):[
   draw(readPassages,'read',[first]),draw(responseClusters,'response'),draw(infoSets,'info'),draw(opinions,'opinion')
  ];
  const conversation=responseClusters[cluster],info=infoSets[infoIndex];
  return decorate([
   ...[first,second].map(i=>q('Read aloud',readPassages[i],45,45,{bankKey:'toss:read:'+i,listen:'Read the text aloud.',hint:'Group related words and stress key information.'})),
   ...pictureKeys.map(picture=>q('Describe a picture','Describe what you see in this picture.',45,30,{picture,bankKey:'toss:picture:'+picture,hint:'Describe the setting, people, actions and nearby objects.'})),
   ...conversation.map((prompt,i)=>q('Respond to questions',prompt,3,i===2?30:15,{bankKey:'toss:response:'+cluster,hint:i===2?'State your choice and give specific reasons.':'Answer directly and give a relevant detail.'})),
   ...info.prompts.map((prompt,i)=>q('Use provided information',prompt,3,i===2?30:15,{bankKey:'toss:info:'+infoIndex,information:true,informationSet:info,...(i===0?{reading:45}:i===2?{repeat:2}:{}),hint:info.hints[i]})),
   q('Express an opinion',opinions[opinion],45,60,{bankKey:'toss:opinion:'+opinion,hint:'State your position, give reasons with examples, and conclude.'})
  ]);
 }
 const difficultyLevel=level=>Math.min(6,Math.max(1,Number.isFinite(Number(level))?Number(level):3));
 const opicItem=(type,prompt,hint,bankKey)=>q(type,prompt,0,0,{hint,...(bankKey?{bankKey}:{})});
 // Keep the established identifiers for the three level bands and the common pool.
 const discussionKey=(kind,i)=>'opic:'+kind+':'+(i<9?Math.floor(i/3)+':'+i%3:'shared:'+i);
 function discussionIndex(band,history,random){
  const choices=[];
  comparisonPool.forEach((_,i)=>{
   if(i<9&&Math.floor(i/3)!==band)return;
   const keys=['comparison','opinion'].map(kind=>discussionKey(kind,i));
   if(keys.every(available))choices.push({i,age:Math.max(...keys.map(k=>history.lastIndexOf(k)))});
  });
  if(!choices.length)throw Error('사용 가능한 비교 또는 의견 문항이 없습니다.');
  const oldest=Math.min(...choices.map(c=>c.age));
  return pick(choices.filter(c=>c.age===oldest),random).i;
 }
 function opicPlan(answers=[],level=3,random=Math.random,history=[]){
  level=difficultyLevel(level);
  const topics=surveyTopics(answers,random,history);
  const variant=(prefix,items)=>freshIndex(items,prefix,history,random,[],Math.ceil(level/2));
  return {topics,level,variants:topics.map(topic=>variant(topicKey(topic),clusters[topic])),
   scenarioIndex:variant('opic:role:',scenarios),
   discussions:[0,1,2].map(band=>discussionIndex(band,history,random))};
 }
 function topicCluster(topic,level,variant=0){
  const prompts=clusters[topic][variant],bankKey=topicKey(topic)+variant;
  const extension=[' Give a short answer.',' Include one simple detail.','',' Explain why it was important to you.',' Explain how you dealt with any difficulty.',' Explain what you learned and how it changed your perspective.'][level-1];
  return [
   opicItem('Description',prompts[0],'Explain the setting and give specific details.',bankKey),
   opicItem('Routine',prompts[1],'Describe your usual sequence and frequency.',bankKey),
   opicItem('Past experience',prompts[2]+extension,level>=5?'Narrate the event in detail, explain the problem and what happened next.':'Explain when, what happened and how you felt.',bankKey)
  ];
 }
 function opicFirst(plan){
  return decorate([opicItem('Introduction',intro,'Introduce yourself naturally; add a few details.'),
   ...plan.topics.slice(0,2).flatMap((topic,i)=>topicCluster(topic,plan.level,plan.variants?.[i]))]);
 }
 function rolePlay(i,level,withExperience){
  const [place,service,reservation,,details,problem]=scenarios[i],key='opic:role:'+i;
  const instruction=level<=2?'Explain the problem and ask for another option.':level>=5?
   'Explain the situation, suggest two alternatives and work out a solution that suits both sides.':
   'Explain the situation and offer two possible solutions.';
  const items=[
   opicItem('Role-play: ask questions','Imagine you are calling '+place+' to ask about '+service+'. Ask three or four questions.','Ask about '+details+'.',key),
   opicItem('Role-play: solve a problem','You booked '+reservation+'. '+problem+' Call back. '+instruction,'Explain the problem and suggest alternatives.',key)
  ];
  if(withExperience)items.push(opicItem('Related experience','Now think about a time you or someone you know had a problem with '+service+'. What happened, and how was it resolved?','Describe the situation, your response and the result.',key));
  return items;
 }
 function experience(i){
  return opicItem('Related experience',related[i],'Describe the problem, action and outcome.','opic:related:'+i);
 }
 function discussion(i,level){
  const challenge=level>=5?' Consider a different viewpoint and support your answer with evidence.':level<=2?' Give one simple example.':'';
  return [
   opicItem('Comparison',comparisonPool[i]+challenge,'Compare two time periods with examples.',discussionKey('comparison',i)),
   opicItem('Opinion',opinionPool[i]+challenge,'Give a position supported by concrete examples.',discussionKey('opinion',i))
  ];
 }
 function opicSecond(plan,adjustment=0){
  const level=difficultyLevel(plan.level+adjustment),full=level>2;
  return decorate([
   ...topicCluster(plan.topics[2],level,plan.variants[2]),
   ...rolePlay(plan.scenarioIndex,level,full),
   ...(full?discussion(plan.discussions[level>=5?2:1],level):[])
  ]);
 }
 // Short mocks end at Q12. All task types remain reachable from focused practice.
 function practicePool(plan,items,history,random=Math.random){
  const result=[...items];
  if(plan.level<=2)result.push(...decorate(discussion(plan.discussions[0],plan.level)));
  if(related.some((_,i)=>available('opic:related:'+i))){
   const i=freshIndex(related,'opic:related:',history,random);
   result.push(...decorate([experience(i)]));
  }
  return result;
 }
 function build(exam,answers,level,random){if(exam==='toss')return buildToss([],random).questions;const plan=opicPlan(answers,level,random);return [...opicFirst(plan),...opicSecond(plan)];}
 // Keep each original photograph and its observed facts together. No extra
 // image-analysis request or assumptions about the people are needed.
 // Pure rotation: sample without replacement and avoid the preceding pair when a cycle resets.
 function buildToss(history=[],random=Math.random,questionHistory=[],desired=0){
  const keys=Object.keys(pictures).filter(k=>available('toss:picture:'+k));
  if(keys.length<2)throw Error('사용 가능한 사진이 부족합니다.');
  let seen=Array.isArray(history)?[...new Set(history.filter(key=>keys.includes(key)))]:[];
  const selected=[];
  for(let n=0;n<2;n++){
   const unused=keys.filter(key=>!seen.includes(key)&&!selected.includes(key));
   const key=unused.length?pick(unused,random):seen.find(key=>!selected.includes(key));
   selected.push(key);
   seen=seen.filter(value=>value!==key).concat(key);
  }
  return {questions:toss(selected,random,questionHistory,null,desired),history:seen};
 }
 function validateMock(exam,items,level=3){
  if(!Array.isArray(items)||items.some(q=>!q.prompt||!q.hint))return false;
  if(exam==='toss'){
   const types=['Read aloud','Read aloud','Describe a picture','Describe a picture','Respond to questions','Respond to questions','Respond to questions','Use provided information','Use provided information','Use provided information','Express an opinion'];
   const times=[[45,45],[45,45],[45,30],[45,30],[3,15],[3,15],[3,30],[3,15],[3,15],[3,30],[45,60]];
   return items.length===11&&items.every((q,i)=>q.type===types[i]&&q.prep===times[i][0]&&q.answer===times[i][1])&&Object.hasOwn(pictures,items[2].picture)&&Object.hasOwn(pictures,items[3].picture)&&items[2].picture!==items[3].picture&&items[7].reading===45&&items[9].repeat===2&&items.slice(7,10).every(q=>q.informationSet===items[7].informationSet);
  }
  const length=difficultyLevel(level)<=2?12:15;
  if(items.length!==length||items[0].type!=='Introduction'||items[0].prompt!==intro||
     !items.every(q=>q.prep===0&&q.answer===0))return false;
  const topics=new Set();
  for(const start of [1,4,7]){
   const key=items[start].bankKey,topic=key?.split(':')[2];
   if(!key?.startsWith('opic:topic:')||!Object.hasOwn(clusters,topic)||topics.has(topic)||
      (start===7&&!Object.hasOwn(unexpected,topic)))return false;
   topics.add(topic);
   if(!['Description','Routine','Past experience'].every((type,i)=>
    items[start+i].type===type&&items[start+i].bankKey===key))return false;
  }
  const role=items[10].bankKey;
  if(!role?.startsWith('opic:role:')||items[11].bankKey!==role||
     items[10].type!=='Role-play: ask questions'||items[11].type!=='Role-play: solve a problem')return false;
  return length===12||(items[12].type==='Related experience'&&items[12].bankKey===role&&
   items[13].type==='Comparison'&&items[14].type==='Opinion'&&
   items[13].bankKey?.replace(':comparison:',':opinion:')===items[14].bankKey);
 }
 function weakTaskTrends(sessions){
  const totals=new Map();
  for(const session of Array.isArray(sessions)?sessions.slice(-10):[]){
   const seen=new Set();
   for(const entry of Array.isArray(session?.items)?session.items:[]){
    if(typeof entry.type!=='string'||entry.type.length>60||!Array.isArray(entry.categories))continue;
    const row=totals.get(entry.type)||{type:entry.type,assessed:0,issues:0,sessions:0};
    row.assessed++;if(entry.categories.some(key=>Object.hasOwn(categoryLabels,key))){row.issues++;if(!seen.has(entry.type)){row.sessions++;seen.add(entry.type)}}
    totals.set(entry.type,row);
   }
  }
  return [...totals.values()].filter(row=>row.sessions>=2&&row.issues>=2).sort((a,b)=>b.issues/b.assessed-a.issues/a.assessed||b.issues-a.issues).slice(0,3);
 }
 function pictureDetails(question){
  const picture=Object.hasOwn(pictures,question.picture)?pictures[question.picture]:null;
  return picture&&question.pictureExample?{...picture,example:question.pictureExample}:picture;
 }
 const readAloud=question=>question.type==='Read aloud';
 function pronunciationRequest(question,audio){
  return {mode:readAloud(question)?'speaking-read-aloud':'speaking',audio,consent:true,...(readAloud(question)?{reference:question.prompt}:{})};
 }
 const categoryLabels=Object.freeze({task:'문제 요구사항',grammar:'문법',vocabulary:'어휘·표현',organization:'답변 구성',detail:'구체적인 근거',transcript_match:'지문 일치'});
 function summarizeFeedback(groups){
  const counts=new Map();
  for(const points of groups){
   const seen=new Set();
   for(const point of points){
    if(!Object.hasOwn(categoryLabels,point.category)||seen.has(point.category))continue;
    seen.add(point.category);
    const entry=counts.get(point.category)||{category:point.category,count:0,note:point.note};
    entry.count++;counts.set(point.category,entry);
   }
  }
  return [...counts.values()].sort((a,b)=>b.count-a.count||Object.keys(categoryLabels).indexOf(a.category)-Object.keys(categoryLabels).indexOf(b.category)).slice(0,3);
 }
 function taskContext(question){
  if(pictureDetails(question))return pictureDetails(question).context;
  if(question.information)return (question.informationSet?.rows||information).map(row=>row.join(' | ')).join('\n');
  return '';
 }
 function clock(seconds){const s=Math.max(0,Math.ceil(seconds));return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');}
 const voiceProfiles=Object.freeze({opic:Object.freeze({voice:'jenny',tone:'opic-interview'}),toss:Object.freeze({voice:'male',tone:'toss-instructions'})});
 // The timed exam explains each part once, on screen and aloud, before its first question.
 // Written for the studio. The text never changes, so each account's speech cache can reuse it.
 const tossDirections=Object.freeze({
  0:['Questions 1–2','Questions 1 and 2. Read a text aloud. You will read the text on your screen aloud. You have 45 seconds to get ready and 45 seconds to read each text.'],
  2:['Questions 3–4','Questions 3 and 4. Describe a picture. You will describe the picture on your screen in as much detail as you can. You have 45 seconds to get ready and 30 seconds to speak about each picture.'],
  4:['Questions 5–7','Questions 5 to 7. Respond to questions. Imagine that you are taking part in a telephone interview. You have 3 seconds to get ready after each question. Speak for 15 seconds on questions 5 and 6, and for 30 seconds on question 7.'],
  7:['Questions 8–10','Questions 8 to 10. Respond to questions using the information provided. First, you have 45 seconds to read the information. Then listen to three questions. You have 3 seconds to get ready after each question. Speak for 15 seconds on questions 8 and 9, and for 30 seconds on question 10. You will hear question 10 twice.'],
  10:['Question 11','Question 11. Express an opinion. You will give your opinion about a topic and explain your reasons. You have 45 seconds to get ready and 60 seconds to speak.']
 });
 // Budget by complete linked tasks. Practice feedback and re-recording are untimed.
 function quickPractice(items,minutes,weak=[]){
  const groups=new Map();
  for(const q of items){
   if(!q.bankKey)continue;
   if(!groups.has(q.bankKey))groups.set(q.bankKey,[]);
   groups.get(q.bankKey).push(q);
  }
  const weighted=Array.from(groups.values()).sort((a,b)=>Number(b.some(q=>weak.includes(q.type)))-Number(a.some(q=>weak.includes(q.type))));
  let remaining=minutes*60;
  const chosen=[];
  for(const group of weighted){
   const duration=group.reduce((sum,q)=>sum+(q.answer?q.prep+q.answer+(q.reading||0)+12:90),0);
   if(duration<=remaining){chosen.push(...group);remaining-=duration;}
  }
  return chosen.length?chosen:weighted[0];
 }
 return Object.freeze({configure,catalog,recall,similar,available,quickPractice,practicePool,build,buildToss,validateMock,weakTaskTrends,recentKeys,readAloud,pronunciationRequest,categoryLabels,summarizeFeedback,clock,information,survey,validSurvey,assessment,levelLabels,surveyLabels,goals,goalChoices,goalLabel,goalOption,goalGuide,surveyTopics,opicPlan,opicFirst,opicSecond,pictureDetails,taskContext,voiceProfiles,tossDirections});
}
