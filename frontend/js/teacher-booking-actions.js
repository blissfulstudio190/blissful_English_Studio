let adminMonthDate=new Date(today()+'T12:00:00'),adminCalendarRows=[];
function canMarkStudentNoShow(r){return !!(admin&&r&&r.student_id&&!r.historical&&isCompletedLesson(r))}
const ATTENDANCE={present:'Present',absent:'Absent',no_show:'No show'};
function canMarkAttendance(r){return !!(admin&&r&&r.student_id&&!r.historical&&lessonHasEnded(r)&&(isConfirmedLesson(r)||r.status==='no_show'))}
// Lessons marked before Absent existed are all No show.
function lessonAttendance(r){return r.status==='no_show'?(r.attendance==='absent'?'absent':'no_show'):r.attendance==='present'?'present':''}
async function markStudentAttendance(r,mark){
 if(!local)return api('admin/no-show',{id:r.id,mark});
 const rows=load(),x=rows.find(x=>x.id===r.id&&x.student_id===r.student_id);
 if(!canMarkAttendance(x))throw Error('종료된 확정 수업만 표시할 수 있습니다.');
 if(mark!=='present')x.status='no_show';
 else if(x.status==='no_show')x.status=allOrders().find(o=>o.id===x.pass_order)?.status==='paid'?'paid':'demo';
 x.attendance=mark;save(rows);
}
function studentNoShowButton(r){
 const b=button('Mark No show','danger',async()=>{
  if(b.disabled||!canMarkStudentNoShow(r)||!confirm(r.date+' '+r.start+'–'+r.end+' 수업을 No show로 기록할까요? 수강권은 반환되지 않으며 완료 수업시간에 포함되지 않습니다.'))return;
  b.disabled=true;
  try{
   await markStudentAttendance(r,'no_show');
  }catch(e){studioProblem(e.message);b.disabled=false;return}
  r.status='no_show';r.attendance='no_show';b.textContent='노쇼';
  notifyTeacherAttentionChanged();
  try{if($('#lessonOverviewDialog').open&&overviewOwner===r.student_id)await refreshLessonOverview();await refreshAdminChange()}catch(e){studioProblem('결석 처리는 저장되었습니다. 화면을 새로고침해 주세요. '+e.message)}
 });return b
}
function studentNoShowLabel(r){return make('span','student-no-show-label',lessonAttendance(r)==='absent'?'결석':'노쇼')}

function restrictedLocation(d){return studioSchedule.days[d]?.location||null}
// A paused place takes no new lessons. A lesson already booked there may stay.
function placePaused(place,kept=''){return place!==kept&&(studioSchedule.pausedLocations||[]).includes(place)}
function locationForDate(d,requested){return restrictedLocation(d)||(requested==='bangbae'?'bangbae':'yeongdeungpo')}
function locationSelection(value){return {lesson_mode:value==='online'?'online':'in_person',lesson_location:value==='online'?'online':value==='bangbae'?'bangbae':'yeongdeungpo'}}
function holidayName(d){return studioSchedule.holidays[d]||''}
function markHoliday(el,d){const name=holidayName(d);if(name){el.classList.add('studio-public-holiday');el.title=(el.title?el.title+' · ':'')+name;const label=el.getAttribute('aria-label');if(label)el.setAttribute('aria-label',label+' · '+name)}}
function areaName(d,requested){return locationForDate(d,requested)==='bangbae'?'방배동':'영등포'}
function dateAvailability(d){const times=openRanges(d).map(r=>r.map(hm).join('–')).join(', ');const places=[['yeongdeungpo','영등포'],['bangbae','방배동']].filter(([place])=>(!restrictedLocation(d)||restrictedLocation(d)===place)&&!placePaused(place)).map(([,name])=>name).join('·');return times?(places?places+' 대면 · ':'')+'온라인 가능 · '+times:'휴무'}
function lessonModeLabel(r){return r.lesson_mode==='online'?'온라인 · Google Meet':(r.lesson_location==='bangbae'?'서초':'영등포')+' 대면 수업'}
function showModeLocation(form,d,kept=''){const sel=form?.elements.lesson_mode;if(!sel)return;const only=restrictedLocation(d);for(const [value,place] of [['in_person','yeongdeungpo'],['bangbae','bangbae']]){const option=sel.querySelector(`option[value="${value}"]`);option.disabled=option.hidden=(!!only&&only!==place)||placePaused(place,kept)}if(sel.selectedOptions[0]?.disabled)sel.value=[...sel.options].find(option=>!option.disabled).value}
function validMeetUrl(url){return /^https:\/\/meet\.google\.com\/[a-z]{3}-[a-z]{4}-[a-z]{3}$/.test(url||'')}
function onlineMeetingStudent(r){const el=make('div','online-meeting');if(validMeetUrl(r.meeting_url)){const a=newTabLink(r.meeting_url,'Google Meet 수업 입장');el.append(a)}else el.append(make('span','tiny','수업 링크 준비 중'));return el}
function onlineMeetingAdmin(r){const el=make('div','online-meeting');const link=newTabLink('https://meet.google.com/','Google Meet에서 회의 만들기');el.append(link);if(validMeetUrl(r.meeting_url)){const a=newTabLink(r.meeting_url,'수업 입장');el.append(a)}const change=button(r.meeting_url?'회의 링크 변경':'회의 링크 등록','secondary',()=>openInlineFields(change,[{name:'url',label:'Google Meet 링크 (비우면 제거)',type:'text',inputMode:'url',value:r.meeting_url||''}],'저장',async({url})=>{try{if(url&&!validMeetUrl(url))throw Error('올바른 Google Meet 링크를 입력해 주세요.');if(local){const rows=load(),found=rows.find(x=>x.id===r.id);if(!found)throw Error('예약을 찾을 수 없습니다.');found.meeting_url=url;save(rows)}else await api('admin/meeting-link',{id:r.id,url});r.meeting_url=url;el.replaceWith(onlineMeetingAdmin(r))}catch(e){studioProblem(e.message)}}));el.append(change);return el}
function adminBookingLine(r){return pretty(r.date)+' · '+labelTime(r.start)+' – '+labelTime(r.end)+' · '+r.duration+' min · '+(r.focus||'English lesson')+' · '+lessonModeLabel(r)}
