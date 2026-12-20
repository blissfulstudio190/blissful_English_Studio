// Calendar days are Seoul wall dates. API activity times use Unix seconds.
// Older Studio records can also hold millisecond timestamps.
const seoulDayFormatter=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'});
function seoulDayKey(instant=new Date()){
 const {year,month,day}=Object.fromEntries(seoulDayFormatter.formatToParts(instant).map(({type,value})=>[type,value]));
 return `${year}-${month}-${day}`;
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

// Receipts use a two-digit month and day. Pass cards keep compact dates.
let seoulMinuteFormatter;
function seoulDateTimeLabel(millis,{padded=false}={}){
 const date=new Date(millis);
 if(!Number.isFinite(date.getTime()))return '';
 seoulMinuteFormatter??=new Intl.DateTimeFormat('ko-KR',{
  timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',hourCycle:'h23'
 });
 const {year,month,day,hour,minute}=Object.fromEntries(seoulMinuteFormatter.formatToParts(date).map(({type,value})=>[type,value]));
 return `${year}년 ${padded?month:Number(month)}월 ${padded?day:Number(day)}일 ${hour}:${minute}`;
}

// Conversations retain their own display conventions (grouped date/time in
// lesson messages; compact date and time for friend chat). Both use Seoul time.
let conversationDayFormatter, conversationTimeFormatter, conversationShortFormatter;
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
function isUpcomingLesson(row){
 return isScheduledLesson(row)&&!lessonHasEnded(row);
}
function compareLessonStart(a,b){
 return (a.date+a.start).localeCompare(b.date+b.start);
}
function latestLessonFirst(a,b){
 return compareLessonStart(b,a);
}
