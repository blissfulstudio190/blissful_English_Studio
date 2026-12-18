/* Original practice questions, not official or reproduced exam items. */
const StudioSpeakingExam = (() => {
 const topicQuestions = {
  home: ['Describe the place where you live. Which part do you like most?', 'What do you usually do at home after a busy day?', 'Tell me about a memorable change you made to your home.'],
  travel: ['Describe a place you enjoy visiting. What makes it special?', 'How do you usually prepare for a trip?', 'Tell me about a trip that did not go as planned.'],
  hobbies: ['Describe a hobby you enjoy. What do you need to do it?', 'When and where do you usually spend time on your hobby?', 'Tell me about a memorable experience related to your hobby.'],
  work: ['Describe your usual work or study environment.', 'Walk me through a typical work or study day.', 'Tell me about a challenge you faced while working or studying.']
 };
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
 function opic(topic='home',level='basic'){
  const advanced=level==='advanced', questions=topicQuestions[topic]||topicQuestions.home;
  const answer=advanced?90:60, prep=10;
  const item=(type,prompt,hint)=>q(type,prompt,prep,answer,{hint});
  return [
   item('Introduction','Tell me a little about yourself and what your days are like.','Introduce yourself naturally; add a few details.'),
   item('Description',questions[0],'Explain the setting and give specific details.'),
   item('Routine',questions[1],'Describe your usual sequence and frequency.'),
   item('Past experience',questions[2],'Explain when, what happened and how you felt.'),
   item('Description','Describe a neighborhood or public place you frequently visit.','Use specific details that help the listener picture the place.'),
   item('Routine','What do you normally do when you have an unexpected afternoon free?','Give a simple sequence with reasons.'),
   item('Past experience','Tell me about a time when a plan with a friend had to change.','Use past tense and describe how you handled it.'),
   item('Description','Tell me about the kind of food you enjoy and where you like to eat it.','Give a preference, a description and a reason.'),
   item('Routine','How do you decide what to eat when you are very busy?','Explain your usual decision-making process.'),
   item('Past experience','Describe an especially memorable meal you have had.','Set the scene, narrate the event and explain why it mattered.'),
   item('Role-play: ask questions','Imagine you are calling a language school to ask about a course. Ask three or four questions about the classes.','Ask about the schedule, level, location or fee.'),
   item('Role-play: solve a problem','You booked a class, but you cannot attend at the scheduled time. Explain the situation and offer two possible alternatives.','Explain the problem, apologize politely and suggest options.'),
   item('Related experience','Tell me about a time you had to arrange a new time for an appointment.','Describe the problem, action and outcome.'),
   item('Comparison',advanced?'Compare how people in your community spend their free time now with how they did several years ago. Why has this changed?':'Compare how you spent your free time in the past with how you spend it now.','Compare two time periods with examples.'),
   item('Opinion',advanced?'Many everyday services are becoming digital. Discuss the benefits and challenges this creates for different groups of people.':'What is one everyday service that has become easier to use because of technology? Why?','Give a position supported by concrete examples.')
  ];
 }
 function build(exam,topic,level){return exam==='toss'?toss():opic(topic,level);}
 function clock(seconds){const s=Math.max(0,Math.ceil(seconds));return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');}
 return Object.freeze({build,clock,information});
})();
