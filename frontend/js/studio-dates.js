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
