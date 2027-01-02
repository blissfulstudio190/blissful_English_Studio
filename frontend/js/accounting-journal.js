// Journal and strict monthly closing; server is the authoritative ledger.
let glReport=null,glSequence=0,glRequestKey='',glBusy=false;
function mountJournalPanel(){
 const before=document.querySelector('[data-acct-tab="reports"]');
 before.insertAdjacentHTML('afterend','<button type="button" data-acct-tab="journal">Journal &amp; closing</button>');
 const tab=before.nextElementSibling;tab.setAttribute('aria-selected','false');tab.onclick=()=>acctSwitch('journal');
 document.querySelector('[data-acct-panel="reports"]').insertAdjacentHTML('afterend', `<div class="card acct-panel hidden" data-acct-panel="journal">
<div class="acct-inline"><div><h3>General ledger · 복식부기</h3><p class="tiny">Monthly accrual records in KRW. Payments are deferred tuition until earned. Estimated fees and unverified VAT are not posted as facts.</p></div><div class="studio-action-group"><button type="button" class="primary" id="glSync">Sync journal</button><button type="button" class="secondary" id="glExport">CSV</button></div></div>
<p id="glStatus" class="tiny" role="status"></p><p id="glPeriodStatus" class="tiny"></p>
<div id="glTotals" class="acct-kpis"></div>
<section><h3>Trial balance · 합계잔액시산표</h3><p class="tiny">Positive balances are debit; negative balances are credit. Opening + debits − credits = closing.</p><div id="glAccounts" class="acct-list"></div></section>
<details class="acct-note"><summary>Journal entries · 분개장</summary><div id="glEntries" class="acct-list"></div></details>
<details class="acct-note" id="glManual"><summary>New manual journal · 수동 분개</summary>
<p class="tiny">For opening balances, accruals, capital, and corrections not already recorded in payments or expenses. Does not issue passes or move funds.</p>
<form id="glManualForm"><div class="acct-form-grid"><label>Posting day<input name="day" type="date" required></label><label>Memo / evidence reference<input name="memo" maxlength="500" required></label></div><div id="glManualLines"></div><button type="button" class="secondary" id="glAddLine">Add line</button>
<p id="glManualTotal" class="tiny" role="status"></p><label class="check"><input name="confirmed" type="checkbox" required> Not a duplicate of an existing payment, refund or expense</label><button type="submit" class="primary">Post journal</button></form></details>
<section><h3>Monthly closing · 월 마감</h3><div id="glWarnings" class="acct-list"></div><p class="tiny" id="glCloseNote"></p><form id="glCloseForm"><div id="glCloseChecks"></div><label>Review notes (required for warnings)<textarea name="reason" maxlength="1000" rows="3"></textarea></label><label class="check"><input name="confirmed" type="checkbox" required> I confirm that this completed month cannot be reopened or edited.</label><button type="submit" class="primary" id="glClose">Lock month</button></form><div id="glClosedSummary"></div></section>
</div>
`);
 $('#acctClosingHint').textContent='Earlier snapshots are read-only. Use Journal & closing to lock a reviewed month.';
 $('#acctCloseMonth').textContent='Open Journal & closing';
}
mountJournalPanel();
function glContext(){return admin&&!student&&!local&&qaIdentity()==='teacher'&&currentStudioView==='accountingPage'&&acctTab==='journal'}
function glNotice(message,error=false){setStudioNotice($('#glStatus'),message,error?'error':undefined)}
function glClear(){
 glSequence++;glReport=null;glBusy=false;glRequestKey='';
 for(const id of ['glStatus','glPeriodStatus','glTotals','glAccounts','glEntries','glWarnings','glCloseChecks','glCloseNote','glClosedSummary','glManualLines','glManualTotal'])$('#'+id).replaceChildren();
 $('#glManualForm').reset();$('#glCloseForm').reset();$('#glManual').open=false;
 $('#glExport').disabled=true;$('#glClose').disabled=true;
}
async function glLoad(refresh=true){
 if(!glContext())return;
 const seq=++glSequence;glReport=null;$('#glExport').disabled=true;$('#glClose').disabled=true;
 glNotice('Loading general ledger…');
 try{
  const report=await api('admin/accounting/journal?month='+encodeURIComponent($('#accountingMonth').value));
  if(seq!==glSequence||!glContext())return;
  glReport=report;glPaint(report);glNotice('');
  if(refresh&&report.status==='open'&&report.last_sync&&Date.now()/1000-report.last_sync>=300&&!glBusy)await glWrite('auto-sync',{});
 }catch(e){if(seq===glSequence&&glContext())glNotice(e.message,true)}
}
function glPaint(report){
 const t=report.totals;
 $('#glPeriodStatus').textContent=report.month+' · '+(report.status==='open'?'Open':report.status==='closed'?'Closed / locked':'Locked')+' · '+(report.last_sync?'Last sync '+seoulTimestamp(report.last_sync):'Not synchronized')+(report.closed_through?' · Closed through '+report.closed_through:'');
 acctKPIs('glTotals',[['Debits',fmt(t.period_debit)],['Credits',fmt(t.period_credit)],['Trial difference',fmt(t.trial_difference)],['Accrual profit',fmt(t.profit)],['Assets',fmt(t.assets)],['Liabilities',fmt(t.liabilities)],['Equity incl. profit',fmt(t.equity)],['Tuition & other income',fmt(t.revenue)],['Expenses',fmt(t.expenses)]]);
 acctRows('glAccounts',report.accounts.filter(a=>a.opening||a.debit||a.credit),a=>acctRow(a.account+' · '+a.name,'Opening '+fmt(a.opening)+' · Dr '+fmt(a.debit)+' · Cr '+fmt(a.credit),fmt(a.closing)));
 acctRows('glEntries',report.entries,glEntryRow);
 acctRows('glWarnings',Object.entries(report.warnings||{}),([name,value])=>acctRow(name.replaceAll('_',' '),'Review before closing',String(value)));
 glPaintClosing(report);
 $('#glExport').disabled=false;
 if(!$('#glManualLines').children.length){$('#glManualForm').elements.day.value=today();glAddLine();glAddLine()}
}
function glEntryRow(entry){
 const row=make('article','recon-record');
 const head=make('div','recon-meta');head.append(make('h4','','#'+entry.id+' · '+entry.memo),make('span','tiny',entry.day));
 row.append(head,make('p','tiny',entry.source+(entry.origin_day!==entry.day?' · Original '+entry.origin_day:'')+(entry.reverse_of?' · Reverses #'+entry.reverse_of:'')+(entry.reversed?' · Reversed':'')));
 for(const item of entry.lines){const a=glReport.accounts.find(a=>a.account===item.account);row.append(acctRow(item.account+' · '+(a?.name||''),item.debit?'Debit':'Credit',fmt(item.debit||item.credit)))}
 if(entry.source.startsWith('manual:')&&!entry.reversed)row.append(button('Reverse','secondary',()=>glReverse(entry)));
 return row;
}
function glPaintClosing(report){
 const form=$('#glCloseForm'),host=$('#glCloseChecks'),saved=$('#glClosedSummary');
 form.reset();host.replaceChildren();saved.replaceChildren();
 form.hidden=!report.can_close;
 $('#glCloseNote').textContent=report.can_close?'Review all controls. The month is locked permanently after closing.':report.status==='open'?(report.next_close?'Next month eligible: '+report.next_close:'Only completed months can close.'):'This period is locked. Corrections go to an open period.';
 if(report.status==='closed'){saved.append(make('p','tiny','Closed '+seoulTimestamp(report.closed_at)),make('p','tiny',report.review_note||'No review notes.'),make('p','tiny','All closing controls confirmed.'))}
 if(!report.can_close)return;
 for(const [name,label] of Object.entries(acctClosingItems)){const check=make('label','check'),input=document.createElement('input');input.type='checkbox';input.required=true;input.name=name;check.append(input,make('span','',label));host.append(check)}
 form.elements.reason.required=Object.keys(report.warnings||{}).length>0;
 if(report.blockers?.length)$('#glCloseNote').textContent=report.blockers.join(' · ');
 $('#glClose').disabled=!report.last_sync||!!report.totals.trial_difference||!!report.blockers?.length;
}
async function glWrite(action,data){
 if(!glContext()||glBusy)return false;
 glBusy=true;const identity=qaIdentity();let completed=false;
 try{
  await api('admin/accounting/journal/'+action,data);completed=true;
  if(identity===qaIdentity()&&glContext()){await glLoad(false);glNotice(action==='close'?'Month locked.':action==='auto-sync'?'Journal up to date.':'Journal saved.')}
 }catch(e){if(identity===qaIdentity()&&glContext())glNotice(e.message,true)}
 finally{glBusy=false}
 return completed;
}
function glAddLine(){
 if(!glReport||$('#glManualLines').children.length>=100)return;
 const row=make('div','acct-form-grid');row.dataset.glLine='';
 const account=make('select','');account.setAttribute('aria-label','Account');
 for(const a of glReport.accounts){const option=make('option','',a.account+' · '+a.name);option.value=a.account;account.append(option)}
 const control=(label)=>{const input=make('input','');input.type='number';input.min=0;input.max=1000000000;input.step=1;input.value='0';input.setAttribute('aria-label',label);input.oninput=glManualTotals;const wrap=make('label','',label);wrap.append(input);return wrap};
 const label=make('label','','Account');label.append(account);
 row.append(label,control('Debit'),control('Credit'),button('Remove','secondary',()=>{if($('#glManualLines').children.length>2){row.remove();glManualTotals()}}));$('#glManualLines').append(row);
 glManualTotals();
}
function glLines(){return [...$('#glManualLines').children].map(row=>{const inputs=row.querySelectorAll('input');return {account:row.querySelector('select').value,debit:Number(inputs[0].value),credit:Number(inputs[1].value)}})}
function glManualTotals(){
 const lines=glLines(),d=lines.reduce((s,r)=>s+r.debit,0),c=lines.reduce((s,r)=>s+r.credit,0);
 $('#glManualTotal').textContent='Debit '+fmt(d)+' · Credit '+fmt(c)+(d===c&&d>0?' · Balanced':' · Not balanced');
}
$('#glAddLine').onclick=glAddLine;
$('#glSync').onclick=()=>glWrite('sync',{});
$('#glManualForm').onsubmit=async e=>{
 e.preventDefault();if(!glContext()||!glReport)return;
 const f=e.currentTarget.elements;glRequestKey||=crypto.randomUUID();
 if(await glWrite('manual',{key:glRequestKey,day:f.day.value,memo:f.memo.value,confirmed:f.confirmed.checked,lines:glLines()})){
  if(!glContext())return;glRequestKey='';e.target.reset();f.day.value=today();$('#glManualLines').replaceChildren();glAddLine();glAddLine();
 }
};
async function glReverse(entry){
 if(!glContext())return;
 const day=prompt('Posting day in an open period (YYYY-MM-DD)',today());if(!day)return;
 const reason=prompt('Reason for reversal');if(!reason?.trim())return;
 await glWrite('reverse',{id:entry.id,day,reason});
}
$('#glCloseForm').onsubmit=async e=>{
 e.preventDefault();if(!glContext()||!glReport?.can_close)return;
 const f=e.currentTarget.elements,r=glReport;
 if(!confirm('Permanently lock '+r.month+'? Corrections must be posted in an open month.'))return;
 await glWrite('close',{month:r.month,revision:r.revision,review_token:r.review_token,checks:Object.fromEntries(Object.keys(acctClosingItems).map(k=>[k,f[k].checked])),reason:f.reason.value,confirmed:f.confirmed.checked});
};
$('#glExport').onclick=()=>{
 if(!glContext()||!glReport)return;
 const r=glReport,rows=[['Month',r.month,'Status',r.status],['Account','Name','Type','Opening debit less credit','Period debit','Period credit','Closing debit less credit'],...r.accounts.map(a=>[a.account,a.name,a.type,a.opening,a.debit,a.credit,a.closing]),[],['Financial statements'],...Object.entries(r.totals),[],['Journal ID','Posting date','Original date','Source','Memo','Account','Debit','Credit','Reversal of'],...r.entries.flatMap(j=>j.lines.map(l=>[j.id,j.day,j.origin_day,j.source,j.memo,l.account,l.debit,l.credit,j.reverse_of])),[],['Closing review'],...Object.entries(r.checks||{}),['Review note',r.review_note||''],['Warnings'],...Object.entries(r.warnings||{})];
 acctCSV('studio-journal-'+r.month,rows);
};
