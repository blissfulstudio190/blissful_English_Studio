/* A short brief under each of today's lessons. Read only, loaded when the teacher opens it. */
(()=>{
 const homeworkState={completed:'Finished',in_progress:'Started',not_started:'Not started'};
 function part(title,...content){const box=make('section','lesson-prep-part');box.append(make('h3','',title),...content);return box}
 function paint(body,d,openLesson){
  const start=make('p','lesson-prep-start',d.start),parts=make('div','lesson-prep-parts');
  const words=make('ul','lesson-prep-words');
  for(const row of d.expressions){
   const item=make('li'),text=make('span','',row.expression);text.lang='en';
   item.append(text,make('span','tiny',row.missed?'Missed at the last review':'Not reviewed yet'));words.append(item);
  }
  if(d.expressions.length)parts.append(part('Expressions to revisit',words));
  if(d.homework){
   const h=d.homework,box=part('Homework · '+(homeworkState[h.status]||homeworkState.not_started),make('p','',h.text));
   if(h.answer)box.append(make('p','lesson-prep-answer','“'+h.answer+'”'));
   const open=openLesson(h.booking);
   if(open)box.append(button('View homework','secondary',open));
   parts.append(box);
  }
  const facts=[d.practice_days?'Practiced on '+d.practice_days+' of the last 7 days':'No practice in the last 7 days'];
  if(d.last_note)facts.push('Last lesson '+[d.last_note.date,d.last_note.title].filter(Boolean).join(' · '));
  body.replaceChildren(start);if(parts.childElementCount)body.append(parts);
  body.append(make('p','tiny',facts.join(' · ')));
 }
 function panel(lesson,openLesson){
  const box=make('details','lesson-prep'),body=make('div','lesson-prep-body');box.lang='en';
  const label=make('summary','','Lesson prep');label.setAttribute('aria-label','Lesson prep, '+teacherBookingName(lesson)+' '+lesson.start);
  body.setAttribute('role','status');box.append(label,body);
  let loading=false;
  box.addEventListener('toggle',async()=>{
   // Reopening asks again, so homework finished a moment ago is shown.
   if(!box.open||loading)return;
   loading=true;if(!body.childElementCount)body.textContent='Loading…';
   const current=()=>qaIdentity()==='teacher'&&box.isConnected;
   try{const d=await api('admin/lesson-prep?booking='+encodeURIComponent(lesson.id));if(current())paint(body,d,openLesson)}
   catch(err){if(current())body.textContent=err.message}
   finally{loading=false}
  });
  return box;
 }
 window.StudioLessonPrep=Object.freeze({panel});
})();
