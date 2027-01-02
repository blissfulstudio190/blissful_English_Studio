// Local preview only: browser data is not a secure account database.
const teacherDigest='9e641b7866f3ad94a3f8738261fa94f7af6deb0f506aa9353750c6ace7c3f685';
async function digest(value){if(!globalThis.crypto?.subtle)throw Error('Open this preview in a modern browser, or run the shared server.');return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(x=>x.toString(16).padStart(2,'0')).join('')}
function localStudents(){try{return JSON.parse(previewStore.getItem('blissful-students-preview-v1')||'[]')}catch{return []}}
function setLocalStudents(rows){previewStore.setItem('blissful-students-preview-v1',JSON.stringify(rows))}
function safeStudent(r){return {id:r.id,name:r.name,email:r.email,phone:r.phone,phone_verified:r.phone_verified||0,username:r.username||null,nickname:r.nickname||null,english_first_name:r.english_first_name||'',english_last_name:r.english_last_name||'',english_middle_initial:r.english_middle_initial||'',public_id:englishDisplayName(r.english_first_name,r.english_last_name,r.english_middle_initial)||r.public_id||r.username||null,avatar:r.avatar||null,booking_reminder:!!r.booking_reminder,renewal_reminder:!!r.renewal_reminder,email_notifications:r.email_notifications!==false&&r.email_notifications!==0,push_notifications:!!r.push_notifications,admin_change_reminder:!!r.admin_change_reminder,booking_reminder_email:notificationValue(r,'booking_reminder_email'),booking_reminder_push:notificationValue(r,'booking_reminder_push'),renewal_reminder_email:notificationValue(r,'renewal_reminder_email'),renewal_reminder_push:notificationValue(r,'renewal_reminder_push'),admin_change_reminder_email:notificationValue(r,'admin_change_reminder_email'),admin_change_reminder_push:notificationValue(r,'admin_change_reminder_push'),...Object.fromEntries(notificationKeys.map(k=>[k,notificationValue(r,k)])),watch_date:r.watch_date||'',watch_start:r.watch_start||'',watch_duration:r.watch_duration||'50'}}
function syncCustomFocus(){const custom=$('#lessonFocus').value==='기타 (직접입력)';$('#customFocusLabel').classList.toggle('hidden',!custom);$('#customFocus').disabled=!custom;$('#customFocus').required=custom;}$('#lessonFocus').onchange=syncCustomFocus;syncCustomFocus();

let certificateGeneration=0,certificateData=null,certificateOwner=null,certificateEligible=false;
function clearCertificatePreview(){
 certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();
 if($('#certificateDialog').open)$('#certificateDialog').close();
}
function syncCertificateKind(){
 const custom=$('#certificateSubject').value==='other';
 for(const id of ['certificateStart','certificateEnd','certificateSubject','certificateAttendance'])$('#'+id).disabled=!certificateEligible;
 $('#certificateSubjectDetailLabel').classList.toggle('hidden',!custom);
 $('#certificateSubjectDetail').disabled=!custom||!certificateEligible;
 $('#certificatePreview').disabled=!certificateEligible||local||!!config.review||!student||admin||!$('#certificateStart').value||!$('#certificateEnd').value||$('#certificateStart').value>$('#certificateEnd').value||(custom&&!$('#certificateSubjectDetail').value.trim());
}
async function loadCertificates(){
 const generation=++certificateGeneration,owner=student?.id;certificateEligible=false;
 clearCertificatePreview();$('#certificateStart').value='';$('#certificateEnd').value='';$('#certificateAttendance').checked=false;$('#certificateSubject').value='english';$('#certificateSubjectDetail').value='';
 $('#certificateStatus').textContent='';syncCertificateKind();
 if(!owner||admin||student.guest_trial||local||config.review){$('#certificateStatus').textContent='정식 회원 계정에서 발급할 수 있습니다.';return;}
 try{
  const d=await api('student/certificates');
  if(generation!==certificateGeneration||student?.id!==owner||admin)return;
  const orders=d.orders||[];certificateEligible=orders.length>0;if(orders.length){const min=orders.map(r=>r.start).sort()[0],max=orders.map(r=>r.end).sort().at(-1);for(const id of ['certificateStart','certificateEnd']){const input=$('#'+id);input.min=min;input.max=max;}$('#certificateStart').value=min;$('#certificateEnd').value=d.today<max?d.today:max;}else $('#certificateStatus').textContent='발급 가능한 수강권이 없습니다.';
  syncCertificateKind();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
}
function renderCertificate(d,el){
 el.replaceChildren();el.classList.add('study-certificate');
 const include=d.include_attendance===true;
 const brand=make('div','certificate-brand');
 const logo=make('img','certificate-brand-logo');
 logo.alt='';logo.src='/blissful-footer-wordmark.png';logo.decoding='async';
 logo.addEventListener('error',()=>{logo.hidden=true;},{once:true});
 brand.append(logo,make('div','certificate-brand-name','Blissful English Studio'));
 el.append(brand,make('h1','',include?'수강 및 출석확인증':'수강확인증'),make('p','certificate-english',include?'Certificate of Enrollment and Attendance':'Certificate of Enrollment'));
 if(window.studioSampleSession)el.append(make('strong','receipt-notice','샘플 · 증빙 사용 불가'));
 const rows=[['성명',d.name],['수강과목',d.course]];
 if(d.subject_detail)rows.push(['세부 과목 (본인 지정)',d.subject_detail]);
 rows.push(['수강기간',d.start+' ~ '+d.end]);if(!d.period)rows.push(['등록 수강 횟수',d.duration+'분 × '+d.quantity+'회']);
 const enrollment=make('section','certificate-enrollment');
 enrollment.append(make('h2','certificate-section-title','수강 정보'));
 for(const [label,value] of rows){const row=make('div','receipt-line');row.append(make('span','',label),make('b','',String(value)));enrollment.append(row);}
 el.append(enrollment);
 if(include){
  const attendance=make('section','certificate-attendance');
  attendance.append(make('h2','certificate-section-title','출석 정보'));
  const stats=make('div','certificate-stats');
  for(const [label,value] of [['출석 횟수',d.attended+'회'],['결석 횟수',d.absent+'회'],['출석률',d.rate==null?'산정 전':d.rate+'%']]){
   const stat=make('div','certificate-stat');stat.append(make('span','',label),make('b','',value));stats.append(stat);
  }
  const total=make('div','certificate-total');
  total.append(make('span','','총 수강시간'),make('b','',d.minutes+'분'+(d.minutes>=60?' ('+Math.floor(d.minutes/60)+'시간'+(d.minutes%60?' '+d.minutes%60+'분':'')+')':'')));
  attendance.append(stats,total);el.append(attendance);
 }
 if(include&&d.scheduled>0){
  el.append(make('p','certificate-statement','위 사람의 수강 등록 및 출석 기록을 확인합니다.'));
  el.append(make('p','receipt-notice','출석률 = 출석 횟수 ÷ (출석 횟수 + 결석 횟수) × 100. 종료된 예약 기준이며 취소·예정 수업은 제외됩니다.'));
  if(d.split)el.append(make('p','receipt-notice','여러 수강권을 나누어 사용한 수업은 각 해당 확인증에 집계될 수 있습니다. 확인증 간 횟수·시간을 합산할 때 중복에 유의해 주세요.'));
 }else if(include) el.append(make('p','certificate-statement','위 사람이 상기 강좌에 등록하였음을 확인합니다. 발급일 현재 해당 수강권으로 종료된 수업 기록이 없어 출석률은 산정하지 않습니다.'));
 else el.append(make('p','certificate-statement','위 사람이 상기 강좌에 등록하였음을 확인합니다. 본 서류는 출석 여부를 증명하지 않습니다.'));
 el.append(make('p','certificate-issued','발급일: '+d.issued));
 const issuer=(d.issuer||[]).filter(item=>['상호명','사업자등록번호','사업장 주소'].includes(item.label));
 const studio=issuer.find(item=>item.label==='상호명')?.value||'Blissful English Studio';
 const signature=make('div','certificate-signature');
 signature.append(make('span','certificate-signature-label','발급 기관 · Issuer'),make('b','certificate-instructor',studio));
 el.append(signature);
 const footer=issuer.map(item=>item.label==='상호명'?item.value:item.label+' '+item.value);
 footer.push('Blissful English Studio 시스템에서 발급한 서류입니다.');
 el.append(make('p','certificate-footer-line',footer.join(' · ')));
}
$('#certificateStart').onchange=$('#certificateEnd').onchange=$('#certificateAttendance').onchange=$('#certificateSubject').onchange=$('#certificateSubjectDetail').oninput=()=>{certificateGeneration++;clearCertificatePreview();syncCertificateKind();};
$('#certificatePreview').onclick=async()=>{
 if(!student||admin||local||config.review)return;
 const owner=student.id,generation=++certificateGeneration,btn=$('#certificatePreview');
 const subject=$('#certificateSubject').value;
 const params=new URLSearchParams({start:$('#certificateStart').value,end:$('#certificateEnd').value,attendance:$('#certificateAttendance').checked?'1':'0',subject});
 if(subject==='other')params.set('subject_detail',$('#certificateSubjectDetail').value.trim());
 clearCertificatePreview();btn.disabled=true;$('#certificateStatus').textContent='';
 try{
  const d=await api('student/certificates?'+params.toString());
  if(generation!==certificateGeneration||student?.id!==owner||admin||$('#profile').dataset.activePane!=='certificates'||currentStudioView!=='profile')return;
  certificateData=d;certificateOwner=owner;$('#certificateDialogTitle').textContent=d.include_attendance?'수강 및 출석확인증':'수강확인증';renderCertificate(d,$('#certificatePreviewBody'));$('#certificateDialog').showModal();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
 finally{if(generation===certificateGeneration)syncCertificateKind();}
};
$('#certificateClose').onclick=clearCertificatePreview;
$('#certificateDialog').addEventListener('close',()=>{certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();});
$('#certificatePrint').onclick=async()=>{
 if(window.studioSampleSession)return studioToast('샘플 확인증은 인쇄하거나 제출할 수 없어요.');
 if(!certificateData||!student||student.id!==certificateOwner||admin)return;
 const data=certificateData,owner=certificateOwner,btn=$('#certificatePrint'),el=$('#printReceipt');
 if(btn.disabled)return;
 btn.disabled=true;
 try{
  renderCertificate(data,el);
  const logo=el.querySelector('.certificate-brand-logo');
  if(logo){try{await logo.decode();}catch(e){logo.hidden=true;}}
  if(certificateData!==data||!student||student.id!==owner||admin||!$('#certificateDialog').open)return;
  $('#certificateDialog').close();
  document.body.classList.add('printing-receipt');
  window.print();
 }finally{btn.disabled=false;document.body.classList.remove('printing-receipt');el.replaceChildren();el.classList.remove('study-certificate');}
};

