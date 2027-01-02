
(()=>{const panel=document.getElementById('systemStatusPanel'),summary=document.getElementById('systemStatusSummary'),list=document.getElementById('systemIncidents');let generation=0;async function refresh(){if(!admin||student||local)return;const g=++generation;summary.textContent='Checking…';list.replaceChildren();try{const d=await api('admin/system-status');if(g!==generation||!admin||student)return;if(Array.isArray(d.checks)){const group=make('div','studio-health-checks');const checked=make('p','tiny','Checked '+seoulTimestamp(d.checked_at)+' · Local evidence only; provider availability and actual billing are not verified.');group.append(checked);const labels={critical:'Critical',warning:'Review',ok:'No flags',configured:'Configured',not_configured:'Not configured',unknown:'Unknown'};const rank={critical:0,warning:1,unknown:2,ok:3,configured:4,not_configured:5};for(const check of [...d.checks].sort((a,b)=>(rank[a.state]??6)-(rank[b.state]??6))){const row=make('div','studio-health-row');const copy=make('div','studio-health-copy');copy.append(make('span','studio-health-label',check.label),make('span','tiny',check.detail));const status=make('span','studio-health-state',labels[check.state]||'Unknown');status.dataset.healthState=labels[check.state]?check.state:'unknown';row.append(copy,status);group.append(row)}list.append(group)}summary.textContent='Backup: '+(d.backup_stale||d.checks?.some(x=>x.key==='backup'&&x.state==='critical')?'Check needed':'Recent')+' · 최근 로컬 백업: '+(d.latest_backup?seoulTimestamp(d.latest_backup):'기록 없음')+' · Unresolved payments: '+d.unresolved_payments+' · Notification failures (24h): '+(d.failed_notifications??'Unavailable')+' · Server errors (7 days): '+(d.incident_count??d.incidents.reduce((n,x)=>n+x.count,0));if(d.integrity){const checks=d.integrity;for(const [key,label,urgent] of [['overlapping_reservations','Conflicting reservations',true],['orphan_payments','Payment records without orders',true],['pending_cash_receipts','Pending cash receipts',false],['uncertain_cash_receipts','Cash receipts requiring review',true]]){const line=make('p','tiny',label+' · '+checks[key]+(urgent&&checks[key]?' · 확인 필요':''));if(urgent&&checks[key])line.style.color='#9b394d';list.append(line)}}const bank=d.bankapi_sync;if(bank){const mins=Math.max(0,Math.floor((Date.now()/1000-bank.checked)/60));const msg=make('p','tiny','BankAPI · '+(bank.mode==='automatic'?'자동 승인':'조회 검증')+' · 마지막 확인 '+seoulTimestamp(bank.checked)+' · 조회 '+bank.received+'건 · 일치 '+bank.candidates+'건 · 지급 '+bank.issued+'건'+(mins>15?' · 확인 지연':''));if(mins>15)msg.style.color='#9b394d';list.append(msg)}else list.append(make('p','tiny','BankAPI · 자동 조회 기록 없음'));for(const x of d.incidents){const p=document.createElement('p');p.className='tiny';p.textContent=seoulTimestamp(x.last_seen)+' · HTTP '+x.status+' · '+x.endpoint+' · '+x.count;list.append(p)}}catch(e){if(g===generation&&admin&&!student)summary.textContent=e.message}}panel.addEventListener('toggle',()=>{if(panel.open)refresh()});document.getElementById('systemStatusRefresh').onclick=refresh;document.getElementById('teacherLogout').addEventListener('click',()=>{generation++;summary.textContent='';list.replaceChildren();panel.open=false});const f=document.getElementById('databaseBackupForm'),button=document.getElementById('restoreCheckButton'),status=document.getElementById('databaseBackupStatus');button.onclick=async()=>{if(!admin||student||local)return;if(!f.elements.name.value){status.textContent='Select a saved backup first.';return}if(!f.elements.password.value){status.textContent='Enter admin password.';return}button.disabled=true;const password=f.elements.password.value;f.elements.password.value='';status.textContent='Testing isolated restore…';try{const d=await api('admin/database/restore-check',{password,name:f.elements.name.value});if(admin&&!student)status.textContent='Restore verified · '+d.name+' · '+Object.entries(d.counts).map(([k,v])=>k+': '+v).join(' · ')}catch(e){if(admin&&!student)status.textContent=e.message}finally{button.disabled=false}}})();

// Lists only designated accounts; other members appear while searching by name or email.
(()=>{
 const panel=$('#bankTestMemberPanel'),list=$('#bankTestMembers'),search=$('#bankTestMemberSearch'),status=$('#bankTestMemberStatus');
 let epoch=0,members=[];
 function render(){
  const query=search.value.normalize('NFC').trim().toLowerCase();
  const shown=members.filter(m=>m.enabled||(query&&(m.name+' '+m.email).normalize('NFC').toLowerCase().includes(query)));
  list.replaceChildren(...shown.map(m=>{
   const row=make('div','admin-row'),btn=button(m.enabled?'테스트 권한 해제':'테스트 계정 지정','secondary',async()=>{
    btn.disabled=true;
    try{await api('admin/bank-test-members',{owner:m.id,enabled:!m.enabled});search.value='';await load();}
    catch(e){status.textContent=e.message;btn.disabled=false;}
   });
   row.append(make('span','',m.name+' · '+m.email),btn);
   return row;
  }));
  status.textContent=query&&!shown.some(m=>!m.enabled)?'추가할 회원이 없습니다.':shown.length?'':'지정된 계정이 없습니다.';
 }
 function reset(){epoch++;members=[];search.value='';list.replaceChildren();status.textContent='';}
 async function load(){
  if(!admin||student||local)return;
  const g=++epoch;status.textContent='';
  try{const r=await api('admin/bank-test-members');if(g!==epoch||!admin||student)return;members=r.members;render();}
  catch(e){if(g===epoch)status.textContent=e.message;}
 }
 search.addEventListener('input',render);
 panel.addEventListener('toggle',()=>{if(panel.open)load();else reset();});
 $('#teacherLogout').addEventListener('click',()=>{panel.open=false;reset();});
})();

// Every paid service in one place: this month's estimate and an editable monthly limit.
const loadPaidServices=(()=>{
 const host=$('#paidServices'),status=$('#paidServicesStatus'),rows=new Map();
 let version=0;
 const allowed=()=>admin&&!student&&!local&&!config.review&&!window.studioStudentPreview;
 const unit={USD:100,KRW:1};
 const money=(row,n)=>row.currency==='USD'?'$'+(n/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}):Math.round(n).toLocaleString('ko-KR')+'원';
 const tell=(text,state='success')=>{status.dataset.noticeState=state;status.textContent=text;};
 // A blank field means no limit.
 const draft=item=>item.field.value.trim()===''?null:Math.round(Number(item.field.value)*unit[item.row.currency]);
 function paint(item){
  const value=draft(item);
  item.save.disabled=value===item.row.limit||!item.field.validity.valid;
  item.save.textContent=value===null&&item.row.limit!==null?'한도 없이 저장':'저장';
 }
 function create(row){
  const box=make('form','paid-service'),head=make('div','paid-service-head'),amount=make('span','paid-service-used'),bar=make('progress'),detail=make('p','tiny');
  const label=make('label','',row.currency==='USD'?'월 한도 ($)':'월 한도 (원)'),field=make('input'),save=button('저장','secondary'),edit=make('div','paid-service-edit');
  head.append(make('h3','',row.label),amount);bar.max=100;bar.setAttribute('aria-label',row.label+' 이번 달 한도 사용률');
  field.type='number';field.inputMode=row.currency==='USD'?'decimal':'numeric';field.min='0';field.max=String(row.maximum/unit[row.currency]);
  field.step=row.currency==='USD'?'0.01':'1';field.placeholder='한도 없음';field.setAttribute('aria-label',row.label+' '+label.textContent);
  save.type='submit';save.setAttribute('aria-describedby','paidServicesStatus');label.append(field);edit.append(label,save);box.append(head,bar,detail,edit);
  const item={row,box,amount,bar,detail,field,save};
  field.oninput=()=>{status.textContent='';paint(item);};
  box.onsubmit=async event=>{
   event.preventDefault();if(!allowed()||save.disabled)return;
   const v=++version,limit=draft(item);save.disabled=field.disabled=true;status.textContent='';
   try{const d=await api('admin/paid-services',{service:item.row.id,limit});if(v===version&&allowed()){item.row={...item.row,limit};show(d);tell(row.label+' 한도를 저장했습니다.');}}
   catch(e){if(v===version)tell(e.message,'error');}
   finally{field.disabled=false;paint(item);}
  };
  return item;
 }
 function show(d){
  const next=Number(d.month.split('-')[1])%12+1;
  $('#paidServicesMonth').textContent=d.month.replace('-','.')+' · '+next+'월 1일 초기화 · 자체 집계 예상 금액';
  for(const row of d.services){
   let item=rows.get(row.id);const isNew=!item;
   if(isNew){item=create(row);rows.set(row.id,item);host.append(item.box);}
   const dirty=!isNew&&draft(item)!==item.row.limit;
   item.row=row;
   const none=row.limit===null,percent=none?0:row.limit?row.used/row.limit*100:100,reached=!none&&percent>=100;
   item.amount.textContent=money(row,row.used)+(none?'':' / '+money(row,row.limit));
   item.bar.hidden=none;item.bar.value=Math.min(100,percent);item.bar.dataset.level=reached?'full':percent>=80?'high':'ok';
   item.detail.textContent=(none?'한도 없음':reached?'한도 도달 · 사용 중지됨':money(row,row.limit-row.used)+' 남음 · '+Math.floor(percent)+'% 사용')+' · 지난달 '+money(row,row.previous);
   if(!dirty)item.field.value=none?'':String(row.limit/unit[row.currency]);
   paint(item);
  }
  host.querySelector('.paid-service-counts')?.remove();
  if(d.counts.length)host.append(make('p','paid-service-counts','이번 달 '+d.counts.map(r=>r.label+' '+r.count.toLocaleString()+'건').join(' · ')));
 }
 async function load(){
  if(!allowed())return;
  const v=++version;
  try{const d=await api('admin/paid-services');if(v===version&&allowed())show(d);}
  catch(e){if(v===version)tell(e.message,'error');}
 }
 $('#teacherLogout').addEventListener('click',()=>{version++;rows.clear();host.replaceChildren();status.textContent='';$('#paidServicesMonth').textContent='';});
 return load;
})();
// Server space sits beside the paid services because the disk is billed by size.
const loadStorageUsage=(()=>{
 const host=$('#storageUsage');
 let version=0;
 const allowed=()=>admin&&!student&&!local&&!config.review&&!window.studioStudentPreview;
 const size=bytes=>bytes>=1000*1048576?(bytes/1073741824).toFixed(1).replace('.0','')+'GB':Math.max(0,Math.round(bytes/1048576))+'MB';
 async function load(){
  if(!allowed())return;
  const v=++version,head=make('div','paid-service-head');
  head.append(make('h3','','저장 공간'));
  try{
   const data=await api('admin/storage');
   if(v!==version||!allowed())return;
   // Reserved blocks are not usable, so count everything that is not free as used.
   const used=data.total_bytes-data.free_bytes,percent=data.total_bytes?100*used/data.total_bytes:0,bar=make('progress');
   const advice={watch:' · 여유가 줄고 있어요',high:' · 80% 경고: 저장 공간 점검',critical:' · 90% 긴급: 즉시 저장 공간 점검',unknown:' · 사용량 확인 불가'}[data.warning]||'';
   head.append(make('span','paid-service-used',size(used)+' / '+size(data.total_bytes)));
   bar.max=100;bar.value=percent;bar.dataset.level={normal:'ok',watch:'high'}[data.warning]||'full';bar.setAttribute('aria-label','저장 공간 사용률');
   host.replaceChildren(head,bar,
    make('p','tiny',size(data.free_bytes)+' 남음 · '+Math.floor(percent)+'% 사용'+advice),
    make('p','tiny','글·사진·문서 '+size(data.database_bytes)+' · 백업 '+size(data.backup_bytes)));
   if(data.manage_url)host.append(newTabLink(data.manage_url,'Render에서 늘리기'));
  }catch(e){if(v!==version||!allowed())return;host.replaceChildren(head,make('p','tiny',e.message));}
  host.hidden=false;
 }
 $('#teacherLogout').addEventListener('click',()=>{version++;host.hidden=true;host.replaceChildren();});
 return load;
})();
// Keep the same mounted forms while switching categories so unsaved edits survive.
(()=>{
 const tabs=document.getElementById('teacherSettingsTabs');
 if(!tabs)return;
 const choices=[...tabs.querySelectorAll('[role=tab]')];
 const panels=choices.map(tab=>document.getElementById(tab.getAttribute('aria-controls')));
 const enabled=()=>admin&&!student&&!config.review&&!window.studioStudentPreview&&currentStudioView==='teacherProfile';
 let request=0;
 // Checkout hides bank transfer when deposit checks stop, even though it is still switched on.
 async function bankOffState(){
  if(local)return '사용 안 함';
  try{
   const state=await api('admin/system-status'),sync=state.bankapi_sync;
   if(state.bankapi_auto_enabled===false)return '사용 안 함';
   if(state.bankapi_auto_enabled!==true)return '확인 불가';
   return sync?.mode==='automatic'?'입금 확인 끊김 · 마지막 '+seoulTimestamp(sync.checked):'입금 확인 기록 없음';
  }catch{return '확인 불가';}
 }
 async function showPaymentModes(){
  const version=++request;
  const status=$('#teacherBankCheck');
  const fields=[$('#teacherInvoiceMode'),$('#teacherBankMode'),$('#teacherReceiptMode')];
  fields.forEach(field=>field.textContent='—');
  status.textContent='연동 설정 확인 중…';
  const active=()=>version===request&&enabled()&&tabs.dataset.selected==='integrations';
  try{
   // Reuse checkout's current availability flags. Never call an invoice or payment endpoint.
   const modes=local?config:await api('config');
   if(!active())return;
   const toggle=(on,label)=>on===true?label:on===false?'사용 안 함':'확인 불가';
   fields[0].textContent=toggle(modes.cardRequestEnabled,
    modes.cardInvoiceAuto===true?'자동 발송':modes.cardInvoiceAuto===false?'자동 발송 꺼짐':'자동 발송 확인 불가');
   fields[1].textContent=modes.bankTransferEnabled===false?await bankOffState():toggle(modes.bankTransferEnabled,modes.bankAutoEnabled?'자동 입금 확인':'사용 중');
   if(!active())return;
   fields[2].textContent=toggle(modes.cashReceiptEnabled,'발급 사용 중');
   status.textContent='';
  }catch{
   if(active())status.textContent='결제 서비스 설정을 불러올 수 없어요.';
  }
 }
 function select(key){
  if(!enabled())return false;
  const target=choices.find(tab=>tab.dataset.teacherSettingsTab===key)||choices[0];
  key=target.dataset.teacherSettingsTab;
  const from=tabs.dataset.selected;
  if(from==='learning'&&key!==from)stopTeacherProfileVoice();
  if(key!=='system'){
   $('#databaseBackupPanel').open=false;
   $('#databaseBackupForm').elements.password.value='';
   $('#systemStatusPanel').open=false;
  }
  if(key!=='integrations'){
   request++;
   $('#teacherCalendarSyncCard').open=false;
   $('#bankTestMemberPanel').open=false;
  }
  choices.forEach((tab,index)=>{
   const selected=tab===target;
   tab.tabIndex=selected?0:-1;
   tab.setAttribute('aria-selected',String(selected));
   panels[index].hidden=!selected;
  });
  tabs.hidden=false;
  tabs.dataset.selected=key;
  if(key==='profile')$('#teacherIdentityCard').open=true;
  if(key==='system'){$('#paidServicesCard').open=true;void loadPaidServices();void loadStorageUsage();}
  if(key==='notifications')$('#teacherQaPrefs').open=true;
  if(key==='integrations'){
   const calendar=$('#teacherCalendarSyncCard');
   // Re-entering a still-open integration card does not emit a toggle event.
   if(calendar.open)$('#teacherCalendarCheck').click();
   else calendar.open=true;
   $('#teacherPaymentServices').open=true;
   void showPaymentModes();
   void window.StudioPayssamConnect?.refresh();
  }
  if(!local){
   const url=new URL(location.href);
   if(url.searchParams.get('page')==='teacher-profile'){
    if(key==='profile')url.searchParams.delete('tab');
    else url.searchParams.set('tab',key);
    if(url.href!==location.href)history.replaceState(history.state,'',url);
   }
  }
  return true;
 }
 choices.forEach((tab,index)=>{
  tab.addEventListener('click',()=>{if(tab.dataset.teacherSettingsTab!==tabs.dataset.selected)select(tab.dataset.teacherSettingsTab)});
  tab.addEventListener('keydown',event=>{
   const count=choices.length;
   const next={ArrowLeft:(index+count-1)%count,ArrowRight:(index+1)%count,Home:0,End:count-1}[event.key];
   if(!Number.isInteger(next)||event.altKey||event.ctrlKey||event.metaKey)return;
   event.preventDefault();
   choices[next].focus();
   select(choices[next].dataset.teacherSettingsTab);
  });
 });
 window.selectTeacherSettingsTab=select;
})();
