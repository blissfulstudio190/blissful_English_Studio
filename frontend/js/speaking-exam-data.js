/* Original practice questions, not official or reproduced exam items. */
const StudioSpeakingExam = (() => {
 const topics = {
  home: ['Describe the place where you live. Which part do you like most?', 'What do you usually do at home after a busy day?', 'Tell me about a memorable change you made to your home.'],
  travel: ['Describe a place you enjoy visiting. What makes it special?', 'How do you usually prepare for a trip?', 'Tell me about a trip that did not go as planned.'],
  hobbies: ['Describe a hobby you enjoy. What do you need to do it?', 'When and where do you usually spend time on your hobby?', 'Tell me about a memorable experience related to your hobby.'],
  work: ['Describe your usual work environment.', 'Walk me through a typical work day.', 'Tell me about a challenge you faced at work.'],
  study: ['Describe the place where you usually study.', 'How do you organize a typical study session?', 'Tell me about a time you learned something difficult.'],
  movies: ['What types of movies or shows do you enjoy watching?', 'When and where do you usually watch movies?', 'Tell me about a movie that surprised you.'],
  music: ['What kind of music do you enjoy listening to?', 'When do you normally listen to music?', 'Tell me about a memorable experience involving music.'],
  parks: ['Describe a park or outdoor place that you enjoy.', 'What do you usually do when you spend time outdoors?', 'Tell me about an unexpected event that happened outdoors.'],
  shopping: ['Describe a shop or shopping area that you like.', 'How do you usually decide what to buy?', 'Tell me about a memorable shopping experience.'],
  meals: ['Describe a kind of food or restaurant you enjoy.', 'How do you usually choose what to eat?', 'Tell me about an especially memorable meal.'],
  exercise: ['Describe an exercise or sport that you enjoy.', 'How do you usually prepare for exercise?', 'Tell me about a time you tried a new exercise or activity.'],
  swimming: ['Describe the place where you swim or do water activities.', 'What is your usual routine when you go swimming?', 'Tell me about a memorable experience in or near the water.'],
  reading: ['Describe the kinds of books or articles you enjoy.', 'When and where do you usually read?', 'Tell me about a book or article that changed your perspective.'],
  friends: ['Describe a person you often spend time with.', 'What activities do you usually do with friends or family?', 'Tell me about a memorable gathering with people you know.'],
  staycation: ['Describe what a relaxing holiday at home looks like for you.', 'What do you usually do when you have a few days off?', 'Tell me about a holiday at home that was memorable.']
 };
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
 const assessment=[
  '익숙한 단어나 매우 짧은 표현으로 기본적인 의미를 전달할 수 있다.',
  '간단한 질문에 짧은 문장으로 답할 수 있지만 긴 설명은 어렵다.',
  '일상적인 상황에서 여러 문장을 사용해 경험이나 습관을 설명할 수 있다.',
  '익숙한 주제에 대해 구체적인 이유와 예시를 포함해 말할 수 있다.',
  '과거와 현재를 비교하고 예상치 못한 문제를 설명하거나 해결할 수 있다.',
  '다양한 주제에 대해 논리적인 의견을 제시하고 복잡한 상황을 자세히 논의할 수 있다.'
 ];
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
  [110,'IM1','기초 정보와 일상 대화'],[120,'IM2','기초 정보와 일상 대화'],[130,'IM3','기초 정보와 일상 대화'],
  [150,'IH','관련 의견과 이유 전달'],[170,'AL','업무 설명·의견을 연결해 전달'],
  [190,'AM','복잡한 요청과 의견을 효과적으로 설명'],[200,'AH','정확하고 명료한 업무 의사소통']
 ];
 const goals={opic:Object.keys(opicDescriptions),toss:Array.from({length:21},(_,i)=>String(i*10))};
 function goalOption(exam,value){
  if(exam==='opic')return value+' · '+opicDescriptions[value];
  const band=tossBands.find(([maximum])=>Number(value)<=maximum);
  return value+'점 '+band[1]+' · '+band[2];
 }
 function surveyTopics(answers,random=Math.random){
  const selected=new Set();
  survey.forEach((group,i)=>{for(const idx of answers[i]||[]){const topic=group.options[idx]?.topic;if(topic)selected.add(topic)}});
  const pool=[...selected];for(const fallback of ['home','friends','staycation'])if(pool.length<3&&!pool.includes(fallback))pool.push(fallback);
  for(let i=pool.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[pool[i],pool[j]]=[pool[j],pool[i]];}
  return pool.slice(0,3);
 }
 const information = [
  ['9:00 AM', 'Welcome and registration', 'Lobby'],
  ['9:30 AM', 'Customer Service Basics', 'Room A'],
  ['11:00 AM', 'Working with Teams', 'Room B'],
  ['12:00 PM', 'Lunch', 'Cafeteria'],
  ['1:30 PM', 'Effective Email Writing', 'Room A'],
  ['3:00 PM', 'Closing discussion', 'Room B']
 ];
 const q = (type,prompt,prep,answer,extra={})=>({type,prompt,prep,answer,...extra});
 function toss(){
  return [
   q('Read aloud','Good morning, everyone. The community library will reopen on Monday after a two-week renovation. Visitors can now use the new study rooms and enjoy a larger reading area. Please check our website for updated opening hours and information about upcoming events.',45,45,{listen:'Read the text aloud.',hint:'Pause at punctuation and keep a steady, clear pace.'}),
   q('Read aloud','Are you looking for a comfortable place to meet your colleagues? Our conference center offers spacious rooms, wireless internet, and a variety of refreshments. Contact our events team to discuss the best package for your next meeting or workshop.',45,45,{listen:'Read the text aloud.',hint:'Group related words and stress key information.'}),
   q('Describe a picture','Describe what you see in this picture.',45,30,{picture:'office',hint:'Start with the setting, then describe the people, their actions and nearby objects.'}),
   q('Describe a picture','Describe what you see in this picture.',45,30,{picture:'cafe',hint:'Use present continuous verbs and location expressions.'}),
   q('Respond to questions','How often do you visit a café, and when do you usually go?',3,15,{hint:'Answer both parts directly.'}),
   q('Respond to questions','What is the most important thing you look for when choosing a café?',3,15,{hint:'Give one clear preference and a reason.'}),
   q('Respond to questions','Would you prefer to meet a friend at a café or in a park? Explain your choice.',3,30,{hint:'State your choice, then give specific reasons or an example.'}),
   q('Use provided information','What time does registration begin, and where does it take place?',3,15,{information:true,reading:45,hint:'Registration starts at 9:00 AM in the lobby.'}),
   q('Use provided information','I heard the email writing session is in Room B. Is that correct?',3,15,{information:true,hint:'No. It takes place in Room A at 1:30 PM.'}),
   q('Use provided information','Could you tell me about all the sessions taking place in Room A?',3,30,{information:true,repeat:2,hint:'Mention Customer Service Basics at 9:30 AM and Effective Email Writing at 1:30 PM.'}),
   q('Express an opinion','Do you agree or disagree that employees should have the option to work from home at least one day a week? Support your opinion with reasons and examples.',45,60,{hint:'State your position, give two reasons with examples, and conclude.'})
  ];
 }
 const difficultyLevel=level=>Math.min(6,Math.max(1,Number(level)||3));
 const opicItem=(type,prompt,hint)=>q(type,prompt,0,0,{hint});
 const opicPlan=(answers=[],level=3,random=Math.random)=>({topics:surveyTopics(answers,random),level:difficultyLevel(level)});
 function topicCluster(topic,level){
  const extension=[' Give a short answer.',' Include one simple detail.','',' Explain why it was important to you.',' Explain how you dealt with any difficulty.',' Explain what you learned and how it changed your perspective.'][level-1];
  return [
   opicItem('Description',topics[topic][0],'Explain the setting and give specific details.'),
   opicItem('Routine',topics[topic][1],'Describe your usual sequence and frequency.'),
   opicItem('Past experience',topics[topic][2]+extension,level>=5?'Narrate the event in detail, explain the problem and what happened next.':'Explain when, what happened and how you felt.')
  ];
 }
 function opicFirst(plan){
  return [opicItem('Introduction','To begin, please introduce yourself.','Introduce yourself naturally; add a few details.'),
   ...plan.topics.slice(0,2).flatMap(topic=>topicCluster(topic,plan.level))];
 }
 function opicSecond(plan,adjustment=0){
  const level=difficultyLevel(plan.level+adjustment),advanced=level>=5,beginner=level<=2;
  // The real test personalizes question selection. This original mock uses two
  // survey-topic sets before re-assessment and a further set at higher levels.
  return [
   ...(beginner?[]:topicCluster(plan.topics[2],level)),
   opicItem('Role-play: ask questions','Imagine you are calling a language school to ask about a course. Ask three or four questions about the classes.','Ask about the schedule, level, location or fee.'),
   opicItem('Role-play: solve a problem',beginner?'You booked a class, but you cannot attend. Explain why and ask for a different time.':advanced?'You booked a class, but you have a conflicting appointment and the school has few openings. Explain the situation, offer alternatives and ask about another arrangement.':'You booked a class, but you cannot attend at the scheduled time. Explain the situation and offer two possible alternatives.','Explain the problem, apologize politely and suggest options.'),
   opicItem('Related experience','Tell me about a time you had to arrange a new time for an appointment.','Describe the problem, action and outcome.'),
   opicItem('Comparison',advanced?'Compare how people in your community spend their free time now with how they did several years ago. Why has this changed?':beginner?'What did you enjoy doing when you were younger, and what do you enjoy doing now?':'Compare how you spent your free time in the past with how you spend it now.','Compare two time periods with examples.'),
   opicItem('Opinion',advanced?'Many everyday services are becoming digital. Discuss the benefits and challenges this creates for different groups of people.':beginner?'What is one thing you like to do with your phone? Explain why.':'What is one everyday service that has become easier to use because of technology? Why?','Give a position supported by concrete examples.')
  ];
 }
 function build(exam,answers,level,random){if(exam==='toss')return toss();const plan=opicPlan(answers,level,random);return [...opicFirst(plan),...opicSecond(plan)];}
 // Keep each original photograph and its observed facts together. No extra
 // image-analysis request or assumptions about the people are needed.
 const pictures=Object.freeze({
  office:Object.freeze({
   src:'/static/toss-picture-03.webp',
   context:'An office meeting room with four adults. A man stands by a whiteboard, holding a marker and gesturing with one hand. Three colleagues sit around a wooden table: a woman on the left writes in a notebook, a man in the middle looks at an open laptop, and a woman on the right holds papers. A white mug, notebooks, a water bottle, a plant and stationery are on the table. A clock and window are in the background.',
   example:'This picture shows an office meeting. A man is standing next to a whiteboard and gesturing. Three people are sitting around a table. A woman is taking notes, a man is looking at a laptop, and another woman is holding papers. There are several office supplies on the table.'
  }),
  cafe:Object.freeze({
   src:'/static/toss-picture-04.webp',
   context:'A café with five adults. Behind the counter, a barista hands a cup and saucer to a standing customer with a backpack. In the foreground, a woman reads a book at the left table and a man uses a laptop at the right table. Near the window on the left, another man sits holding a cup. Cups, wooden tables, chairs, a pastry display and plants are visible.',
   example:'This picture was taken in a café. A barista is handing a cup to a customer at the counter. In the foreground, a woman is reading a book, and a man is using a laptop. Another customer is sitting by the window. There are pastries on display.'
  })
 });
 const pictureDetails=question=>pictures[question.picture]||null;
 function taskContext(question){
  if(pictureDetails(question))return pictureDetails(question).context;
  if(question.information)return information.map(row=>row.join(' | ')).join('\n');
  return '';
 }
 function clock(seconds){const s=Math.max(0,Math.ceil(seconds));return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');}
 const voiceProfiles=Object.freeze({opic:Object.freeze({voice:'jenny',tone:'opic-interview'}),toss:Object.freeze({voice:'male',tone:'toss-instructions'})});
 return Object.freeze({build,clock,information,survey,assessment,goals,goalOption,surveyTopics,opicPlan,opicFirst,opicSecond,pictureDetails,taskContext,voiceProfiles});
})();
