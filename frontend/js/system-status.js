
(()=>{const panel=document.getElementById('systemStatusPanel'),summary=document.getElementById('systemStatusSummary'),list=document.getElementById('systemIncidents');let generation=0;async function refresh(){if(!admin||student||local)return;const g=++generation;summary.textContent='Checking…';list.replaceChildren();try{const d=await api('admin/system-status');if(g!==generation||!admin||student)return;if(Array.isArray(d.checks)){const group=make('div','studio-health-checks');const checked=make('p','tiny','Checked '+seoulTimestamp(d.checked_at)+' · Local evidence only; provider availability and actual billing are not verified.');group.append(checked);const labels={critical:'Critical',warning:'Review',ok:'No flags',configured:'Configured',not_configured:'Not configured',unknown:'Unknown'};const rank={critical:0,warning:1,unknown:2,ok:3,configured:4,not_configured:5};for(const check of [...d.checks].sort((a,b)=>(rank[a.state]??6)-(rank[b.state]??6))){const row=make('div','studio-health-row');const copy=make('div','studio-health-copy');copy.append(make('span','studio-health-label',check.label),make('span','tiny',check.detail));const status=make('span','studio-health-state',labels[check.state]||'Unknown');status.dataset.healthState=labels[check.state]?check.state:'unknown';row.append(copy,status);group.append(row)}list.append(group)}summary.textContent='Backup: '+(d.backup_stale?'Check needed':'Recent')+' · Unresolved payments: '+d.unresolved_payments+' · Notification failures (24h): '+(d.failed_notifications??'Unavailable')+' · Server errors (7 days): '+(d.incident_count??d.incidents.reduce((n,x)=>n+x.count,0));if(d.integrity){const checks=d.integrity;for(const [key,label,urgent] of [['overlapping_reservations','Conflicting reservations',true],['orphan_payments','Payment records without orders',true],['pending_cash_receipts','Pending cash receipts',false],['uncertain_cash_receipts','Cash receipts requiring review',true]]){const line=make('p','tiny',label+' · '+checks[key]+(urgent&&checks[key]?' · 확인 필요':''));if(urgent&&checks[key])line.style.color='#9b394d';list.append(line)}}const bank=d.bankapi_sync;if(bank){const mins=Math.max(0,Math.floor((Date.now()/1000-bank.checked)/60));const msg=make('p','tiny','BankAPI · '+(bank.mode==='automatic'?'자동 승인':'조회 검증')+' · 마지막 확인 '+seoulTimestamp(bank.checked)+' · 조회 '+bank.received+'건 · 일치 '+bank.candidates+'건 · 지급 '+bank.issued+'건'+(mins>15?' · 확인 지연':''));if(mins>15)msg.style.color='#9b394d';list.append(msg)}else list.append(make('p','tiny','BankAPI · 자동 조회 기록 없음'));for(const x of d.incidents){const p=document.createElement('p');p.className='tiny';p.textContent=seoulTimestamp(x.last_seen)+' · HTTP '+x.status+' · '+x.endpoint+' · '+x.count;list.append(p)}}catch(e){if(g===generation&&admin&&!student)summary.textContent=e.message}}panel.addEventListener('toggle',()=>{if(panel.open)refresh()});document.getElementById('systemStatusRefresh').onclick=refresh;document.getElementById('teacherLogout').addEventListener('click',()=>{generation++;summary.textContent='';list.replaceChildren();panel.open=false});const f=document.getElementById('databaseBackupForm'),button=document.getElementById('restoreCheckButton'),status=document.getElementById('databaseBackupStatus');button.onclick=async()=>{if(!admin||student||local)return;if(!f.elements.name.value){status.textContent='Select a saved backup first.';return}if(!f.elements.password.value){status.textContent='Enter admin password.';return}button.disabled=true;const password=f.elements.password.value;f.elements.password.value='';status.textContent='Testing isolated restore…';try{const d=await api('admin/database/restore-check',{password,name:f.elements.name.value});if(admin&&!student)status.textContent='Restore verified · '+d.name+' · '+Object.entries(d.counts).map(([k,v])=>k+': '+v).join(' · ')}catch(e){if(admin&&!student)status.textContent=e.message}finally{button.disabled=false}}})();

(()=>{const panel=$('#bankTestMemberPanel'),list=$('#bankTestMembers'),status=$('#bankTestMemberStatus');let epoch=0;async function load(){if(!admin||student||local)return;const g=++epoch;list.replaceChildren();status.textContent='';try{const r=await api('admin/bank-test-members');if(g!==epoch||!admin||student)return;if(!r.members.length){list.append(make('p','tiny','먼저 본인 이메일로 회원가입을 해 주세요.'));return;}for(const m of r.members){const row=make('div','admin-row');row.append(make('span','',m.name+' · '+m.email));const btn=button(m.enabled?'테스트 권한 해제':'테스트 계정 지정','secondary',async()=>{btn.disabled=true;try{await api('admin/bank-test-members',{owner:m.id,enabled:!m.enabled});await load()}catch(e){status.textContent=e.message;btn.disabled=false}});row.append(btn);list.append(row)}}catch(e){if(g===epoch)status.textContent=e.message}}panel.addEventListener('toggle',()=>{if(panel.open)load()});$('#teacherLogout').addEventListener('click',()=>{epoch++;panel.open=false;list.replaceChildren();status.textContent=''})})();

// Keep the same mounted forms while switching categories so unsaved edits survive.
(()=>{
 const tabs=document.getElementById('teacherSettingsTabs');
 if(!tabs)return;
 const choices=[...tabs.querySelectorAll('[role=tab]')];
 const panels=choices.map(tab=>document.getElementById(tab.getAttribute('aria-controls')));
 const enabled=()=>admin&&!student&&!config.review&&!window.studioStudentPreview&&currentStudioView==='teacherProfile';
 let request=0;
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
   fields[1].textContent=toggle(modes.bankTransferEnabled,modes.bankAutoEnabled?'자동 입금 확인':'사용 중');
   fields[2].textContent=toggle(modes.cashReceiptEnabled,'발급 사용 중');
   status.textContent='';
  }catch{
   if(active())status.textContent='결제 서비스 설정을 불러올 수 없어요.';
  }
 }
 let storageRequest=0;
 async function showStorage(){
  const version=++storageRequest,free=$('#teacherStorageFree'),detail=$('#teacherStorageDetail'),card=$('#teacherStorage');
  const active=()=>version===storageRequest&&enabled()&&tabs.dataset.selected==='system';
  const size=bytes=>bytes>=1000*1048576?(bytes/1073741824).toFixed(1).replace('.0','')+'GB':Math.max(0,Math.round(bytes/1048576))+'MB';
  if(local)return;
  if(detail.hidden)free.textContent='확인 중…';
  try{
   const data=await api('admin/storage');
   if(!active())return;
   // Reserved blocks are neither used nor free, so the amounts come from the free space.
   const used=data.total_bytes-data.free_bytes,other=Math.max(0,used-data.database_bytes-data.backup_bytes);
   card.dataset.level=data.warning;
   free.textContent=size(data.free_bytes)+' 남음'+({watch:' · 여유가 줄고 있어요',high:' · 곧 늘려야 해요',critical:' · 지금 늘려야 해요'}[data.warning]||'');
   $('#teacherStorageBar').value=100*used/data.total_bytes;
   $('#teacherStorageTotal').textContent='전체 '+size(data.total_bytes)+' 중 '+size(used)+' 사용';
   const parts=$('#teacherStorageParts');parts.replaceChildren();
   for(const [label,bytes] of [['글·사진·문서',data.database_bytes],['백업',data.backup_bytes],['기타',other]]){
    const row=make('div');row.append(make('dt','',label),make('dd','',size(bytes)));parts.append(row);
   }
   card.querySelector('a')?.remove();
   if(data.manage_url)card.append(newTabLink(data.manage_url,'Render에서 늘리기'));
   detail.hidden=false;
  }catch(error){if(active()){detail.hidden=true;free.textContent=error.message}}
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
  if(key==='notifications')$('#teacherQaPrefs').open=true;
  if(key==='integrations'){
   const calendar=$('#teacherCalendarSyncCard');
   // Re-entering a still-open integration card does not emit a toggle event.
   if(calendar.open)$('#teacherCalendarCheck').click();
   else calendar.open=true;
   $('#teacherPaymentServices').open=true;
   void showPaymentModes();
  }
  if(key==='system')void showStorage();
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
