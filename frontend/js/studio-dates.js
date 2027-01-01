// Calendar days are Seoul wall dates. API activity times use Unix seconds.
// Older Studio records can also hold millisecond timestamps.
const seoulDayFormatter=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'});
function seoulDayKey(instant=new Date()){
 const {year,month,day}=Object.fromEntries(seoulDayFormatter.formatToParts(instant).map(({type,value})=>[type,value]));
 return `${year}-${month}-${day}`;
}

// Month filters already hold YYYY-MM calendar keys. Never parse them as local dates.
const studioMonthFormatters=new Map();
function studioMonthLabel(month,locale='ko-KR'){
 if(!studioMonthFormatters.has(locale)){
  studioMonthFormatters.set(locale,new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',timeZone:'UTC'}));
 }
 const date=new Date(month+'-01T00:00:00Z');
 return Number.isFinite(date.getTime())?studioMonthFormatters.get(locale).format(date):'Invalid Date';
}

let studentDayFormatter;
function studentDateLabel(day){
 studentDayFormatter??=new Intl.DateTimeFormat('ko-KR',{month:'long',day:'numeric',weekday:'short',timeZone:'Asia/Seoul'});
 return studentDayFormatter.format(new Date(day+'T12:00:00+09:00'));
}

function seoulTimestamp(seconds){
 return new Date(seconds*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});
}

function studioTimestampMillis(value){
 const t=Number(value);
 return t<1e12?t*1000:t;
}

let seoulMinuteFormatter;
function seoulMinuteParts(date){
 seoulMinuteFormatter??=new Intl.DateTimeFormat('ko-KR',{
  timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',hourCycle:'h23'
 });
 return Object.fromEntries(seoulMinuteFormatter.formatToParts(date).map(({type,value})=>[type,value]));
}

// Receipts use a two-digit month and day. Pass cards keep compact dates.
function seoulDateTimeLabel(millis,{padded=false}={}){
 const date=new Date(millis);
 if(!Number.isFinite(date.getTime()))return '';
 const {year,month,day,hour,minute}=seoulMinuteParts(date);
 return `${year}년 ${padded?month:Number(month)}월 ${padded?day:Number(day)}일 ${hour}:${minute}`;
}

// Conversations retain their own display conventions (grouped date/time in
// lesson messages; compact date and time for friend chat). Both use Seoul time.
let conversationDayFormatter, conversationTimeFormatter, conversationShortFormatter;
function lessonReferenceText({date,start,end,moved_from:from,cancelled,requested}){
 if(from)return weekLabel(from.date)+' '+from.start+' → '+(from.date===date?'':weekLabel(date)+' ')+start+' 변경';
 return weekLabel(date)+' '+start+(cancelled?' 수업 취소':requested?' 수업 변경 요청':'–'+end+' 수업');
}
// What a teacher's message is about: a lesson, or a change to the student's passes.
function messageReferenceText({lesson,passes}){
 return lesson?lessonReferenceText(lesson):passes?passes.duration+'분권 '+Math.abs(passes.delta)+'회 '+(passes.delta>0?'추가':'차감')+' · '+passes.before+'회 → '+passes.after+'회':'';
}
function seoulConversationDay(created){
 const millis=studioTimestampMillis(created);
 if(!Number.isFinite(millis)||millis<=0)return '';
 conversationDayFormatter??=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric'});
 return conversationDayFormatter.format(millis);
}
function seoulConversationTime(created,shortDate=false){
 const millis=studioTimestampMillis(created);
 if(!Number.isFinite(millis)||millis<=0)return '';
 conversationTimeFormatter??=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hour:'numeric',minute:'2-digit'});
 conversationShortFormatter??=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
 return (shortDate?conversationShortFormatter:conversationTimeFormatter).format(millis);
}

// Classify scheduled lessons in Seoul time. Each view decides how to display
// cancellations, no-shows, blocked time and independent historical notes.
function seoulLessonMillis(day,time){
 return new Date(day+'T'+time+':00+09:00').getTime();
}
function lessonHasEnded(row, now=Date.now()){
 return seoulLessonMillis(row.date,row.end)<=now;
}
function isConfirmedLesson(row){
 return row.status==='paid'||row.status==='demo';
}
function isCompletedLesson(row){
 return isConfirmedLesson(row)&&lessonHasEnded(row);
}
function isScheduledLesson(row){
 return isConfirmedLesson(row)||['pending','processing','review'].includes(row.status);
}
function occupiesCalendarSlot(row){
 return row.status==='blocked'||isScheduledLesson(row);
}
// An absence keeps its place on the teacher calendar but never blocks a time.
function showsOnTeacherCalendar(row){
 return occupiesCalendarSlot(row)||row.status==='no_show';
}
function isUpcomingLesson(row){
 return isScheduledLesson(row)&&!lessonHasEnded(row);
}
function compareLessonStart(a,b){
 return (a.date+a.start).localeCompare(b.date+b.start);
}
function latestLessonFirst(a,b){
 return compareLessonStart(b,a);
}

// Preserve the studio date and time as the booking key. Format both endpoints
// independently so a local midnight or a daylight-saving change is visible.
const localLessonFormats=new Map();
function lessonZoneHint(day,start,end,zone=Intl.DateTimeFormat().resolvedOptions().timeZone){
 if(!zone||zone==='Asia/Seoul'||!day||!start||!end)return '';
 const from=seoulLessonMillis(day,start),to=seoulLessonMillis(day,end);
 if(!Number.isFinite(from)||!Number.isFinite(to)||to<=from)return '';
 try{
  if(!localLessonFormats.has(zone))localLessonFormats.set(zone,new Intl.DateTimeFormat('ko-KR',{
   timeZone:zone,month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZoneName:'shortOffset'
  }));
  const fmt=localLessonFormats.get(zone);
  return ' (한국) · 현지 '+(fmt.formatRange?fmt.formatRange(from,to):fmt.format(from)+' – '+fmt.format(to));
 }catch{return ''}
}
