let accountingOrders=[],acctReport=null,acctRequest=0,acctTab='overview';
$('#accountingMonth').value=today().slice(0,7);
function clearAccounting(){
 acctRequest++;acctOpenSequence++;memberLedgerRequest++;
 acctReport=null;accountingOrders=[];
 clearTimeout(acctReceiptSearchTimer);
 acctReceiptSearchEpoch++;
 $('#bankPendingPanel').classList.add('hidden');
 closeAcctImport();
 for(const form of [acctForm,$('#acctCorrectionForm')]){
  const dialog=form.closest('dialog');
  if(dialog.open)dialog.close();
  form.reset();
  form.onsubmit=null;
  setStudioNotice(form.querySelector('[role=status]:not(.attachment-status)'));
 }
 acctForm.elements.student_id.replaceChildren();
 for(const el of $('#accountingPage').querySelectorAll('.acct-kpis,.acct-list'))el.replaceChildren();
 for(const id of ['bankPendingCount','acctReserveAmount','acctComparison','acctExpenseEvidence','acctClosingChecks','acctClosingStatus']){
  $('#'+id).replaceChildren();
 }
 $('#acctReceiptSearchResults').hidden=true;
 setStudioNotice($('#accountingStatus'));
 $('#acctCloseMonth').disabled=true;
 for(const id of ['acctOrderSearch','acctLedgerSearch','acctMethodFilter','acctSourceFilter'])$('#'+id).value='';
 acctSwitch('overview');
}
function acctSwitch(tab){acctTab=tab;for(const b of document.querySelectorAll('[data-acct-tab]'))b.setAttribute('aria-selected',String(b.dataset.acctTab===tab));for(const p of document.querySelectorAll('[data-acct-panel]'))setStudioPanelVisible(p,p.dataset.acctPanel===tab);if(tab==='reconcile')reconLoad()}
for(const b of document.querySelectorAll('[data-acct-tab]'))b.onclick=()=>acctSwitch(b.dataset.acctTab);acctSwitch('overview');
function accountingMonthMatch(t){if(!t)return false;const instant=new Date(studioTimestampMillis(t));if(!Number.isFinite(instant.getTime()))return false;const day=seoulDayKey(instant);return acctReport?day>=acctReport.start&&day<=acctReport.end:day.startsWith($('#accountingMonth').value)}
function acctSource(r){if(r.payment_live===0||r.status==='demo'||r.refund_origin==='demo'||r.amount===1)return 'test';if(r.payment_live===1)return 'live';return r.amount>0&&['paid','refund_pending','refunded'].includes(r.status)?'legacy':'other'}
function acctMethod(r){if(r.payment_method==='bank'||r.payment_detail==='Bank transfer')return 'bank';if(r.payment_detail==='Card'||r.payment_method==='card'||r.payment_method==='toss')return 'card';return 'other'}
function accountingFiltered(){const activity=$('#accountingBasis').value==='activity',status=$('#accountingFilter').value,search=$('#acctOrderSearch').value.trim().toLowerCase(),method=$('#acctMethodFilter').value,source=$('#acctSourceFilter').value;return accountingOrders.filter(r=>(r.status==='bank_pending'||accountingMonthMatch(activity?(r.paid_at||r.created):r.created)||(activity&&accountingMonthMatch(r.refunded_at)))&&(!status||r.status===status)&&(!method||acctMethod(r)===method)&&(!source||acctSource(r)===source)&&(!search||[r.student_display_name,r.name,r.username,r.id,r.display_number,r.amount,fmt(r.amount)].some(v=>String(v??'').toLowerCase().includes(search))))}
function paintBankPending(){const rows=accountingOrders.filter(r=>r.status==='bank_pending').sort((a,b)=>b.created-a.created);$('#bankPendingPanel').classList.toggle('hidden',!rows.length);$('#bankPendingCount').textContent='('+rows.length+'건)';acctRows('bankPendingOrders',rows,r=>{const row=make('div','acct-row'),left=make('div'),actions=make('div','history-actions');left.append(make('b','',fmt(r.amount)+' · '+(r.student_display_name||r.name||'Member')+(r.username?' · '+r.username:'')),make('p','tiny',orderPasses(r)+' · '+orderDate(r)),make('p','tiny','입금자명: '+(r.bank_depositor||'—')));actions.append(button('입금 상태 보기','secondary',()=>openBankIssueOrder(r.id).catch(e=>$('#accountingStatus').textContent=e.message)),button('취소','secondary',()=>handleBankTransfer(r,'reject')));row.append(left,actions);return row});}
let acctReceiptSearchEpoch=0,acctReceiptSearchTimer;
async function searchArchivedReceipts(){const epoch=++acctReceiptSearchEpoch,host=$('#acctReceiptSearchResults'),query=$('#acctOrderSearch').value.trim(),identity=qaIdentity();host.replaceChildren();host.hidden=true;if(!query||!admin||student||local||config.review||currentStudioView!=='accountingPage')return;try{const r=await api('admin/manual-receipts?search='+encodeURIComponent(query));if(epoch!==acctReceiptSearchEpoch||identity!==qaIdentity()||currentStudioView!=='accountingPage'||query!==$('#acctOrderSearch').value.trim())return;if(!r.receipts.length)return;host.hidden=false;host.append(make('h3','','보관된 영수증 검색 결과'));for(const receipt of r.receipts){const row=acctRow(receipt.buyer+' · '+receipt.paid_on,(receipt.kind==='refund'?'환불 영수증 · ':'')+receipt.item+(receipt.voided_at?' · 취소됨':''),fmt(receipt.kind==='refund'?-receipt.amount:receipt.amount));row.append(button('보관 내역','secondary',()=>openManualReceiptManager({id:receipt.student_id,name:receipt.student_name})));host.append(row)}}catch(e){if(epoch===acctReceiptSearchEpoch&&identity===qaIdentity())$('#accountingStatus').textContent=e.message}}
function paintAccounting(){if(!admin||student)return;clearTimeout(acctReceiptSearchTimer);acctReceiptSearchEpoch++;$('#acctReceiptSearchResults').hidden=true;$('#acctReceiptSearchResults').replaceChildren();if($('#acctOrderSearch').value.trim())acctReceiptSearchTimer=setTimeout(searchArchivedReceipts,300);paintBankPending();const el=$('#adminPassOrders');el.replaceChildren();const archived=new Set(acctReport?.excluded_order_ids||[]);const rows=accountingFiltered().filter(r=>!archived.has(r.id));acctRows('acctArchivedOrders',accountingOrders.filter(r=>archived.has(r.id)),r=>acctRow((r.student_display_name||r.name||'Member')+' · '+orderDate(r),'Archived · original order retained',fmt(r.amount)));if(!rows.length){el.textContent='No matching orders.';return}for(const r of rows.slice().sort((a,b)=>b.created-a.created)){const row=make('div','acct-row acct-order-record'),left=make('div','acct-order-left'),top=make('div','acct-order-top'),meta=make('div','acct-order-meta');top.append(make('span','history-date',orderDate(r)),make('span','acct-order-amount',fmt(r.amount)));meta.append(make('span','',(r.student_display_name||r.name||'Member')+(r.username?' · '+r.username:'')),make('span','',r.duration+' min × '+r.quantity),make('span','acct-order-remaining',r.remaining+' / '+r.quantity+' left'));left.append(top,meta);left.append(make('p','tiny',({live:'Recorded live',test:'Test / demo · excluded from totals',legacy:'Legacy · verify payment',other:'Payment not recorded'})[acctSource(r)]));if(r.cash_receipt)left.append(make('p','tiny','Cash receipt: '+r.cash_receipt.status+(r.cash_receipt.cancel_status?' · Cancellation: '+r.cash_receipt.cancel_status:'')));const actions=make('div','acct-entry-actions'),pill=make('span','pill',r.status==='paid'?(r.amount===0?'Manually issued':'Paid'):({'bank_pending':'Bank pending','bank_rejected':'Bank rejected','card_cancelled':'Card cancelled','refund_pending':'Refund pending','refunded':'Refunded','review':'Needs review','demo':'Test order','cancelled':'Cancelled','canceled':'Cancelled'})[r.status]||r.status.replaceAll('_',' '));actions.append(pill);const payment=acctReport?.payments.find(p=>p.id==='purchase:'+r.id);if(payment)actions.append(...acctPaymentActions(payment));if(['bank_rejected','card_cancelled','cancelled','canceled'].includes(r.status)&&!r.paid_at&&acctSource(r)==='other')actions.append(acctRemovalButton(r.id,'exclude_order','Archive this unpaid order from Accounting? Original order history will be retained.','Order'));if(r.payment_method==='bank'){left.append(make('div','tiny','Bank transfer · '+(r.bank_depositor||'')));if(r.status==='bank_pending')actions.append(button('입금 상태 보기','secondary',()=>openBankIssueOrder(r.id).catch(e=>$('#accountingStatus').textContent=e.message)),button('Reject','secondary',()=>handleBankTransfer(r,'reject')));}const more=make('details','acct-note');more.append(make('summary','','Details'),make('p','tiny','Order ID: '+r.id));if(r.expires_at)more.append(make('p','tiny','Expiry: '+expiryLabel(r)));if(r.status==='refunded')more.append(make('p','tiny','Refund: '+fmt(r.refunded_amount||0)));if(['paid','demo'].includes(r.status)&&r.amount>0)more.append(button('Start refund','secondary',()=>openPassRefund(r,'hold')));if(['paid','demo'].includes(r.status)&&r.amount===0&&r.remaining>0)more.append(button('Revoke unused','secondary',()=>openPassRefund(r,'revoke')));if(r.status==='refund_pending')more.append(button('Record refund','secondary',()=>openPassRefund(r,'complete')),button('Release hold','secondary',()=>openPassRefund(r,'release')));left.append(more);row.append(left,actions);el.append(row)}}
function acctKPIs(id,items){$('#'+id).replaceChildren(...items.map(([label,value])=>{const box=make('div','acct-kpi');box.append(make('span','',label),make('output','',value));return box}))}
function acctRows(id,rows,render){const el=$('#'+id);el.replaceChildren();if(!rows.length){el.append(make('p','tiny','No records.'));return}for(const r of rows)el.append(render(r))}
function acctBars(id,data,money=true){const rows=Object.entries(data||{}).sort(([a],[b])=>id==='acctChart'||id==='acctMonthly'?b.localeCompare(a):0),max=Math.max(1,...rows.map(([,v])=>Math.abs(v)));acctRows(id,rows,([k,v])=>{const row=acctRow(k,'',money?fmt(v):String(v));const bar=make('div','acct-bar'+(v<0?' negative':''));bar.style.width=(Math.abs(v)/max*100)+'%';row.firstElementChild.append(bar);return row})}
function acctRemovalButton(id,action,confirmation,noun,description=null,owner=''){
 const b=button('Delete entry','secondary acct-delete-entry',async()=>{
  if(b.disabled)return;
  const context=accountingContext(owner);
  if(!context||!confirm(confirmation)||!context.active())return;
  b.disabled=true;
  try{await api('admin/accounting/entry',{action,id})}
  catch(e){
   if(context.active(false))setStudioNotice(context.status,e.message||'Could not delete '+noun.toLowerCase()+'.','error');
   b.disabled=false;
   return;
  }
  await refreshAccountingContext(context,noun+' deleted.');
 });
 if(description!==null)b.setAttribute('aria-label','Delete entry: '+description);return b;
}
function acctDeleteButton(r,recurring=false){
 return acctRemovalButton(r.id,'void',recurring?'Delete this recurring expense entry? Future repeats will be disabled; previously repeated expenses remain. The original record is retained for audit.':'Delete this entry? It will be removed from active accounting totals. The original record is retained for audit. Member payments and lesson passes are not changed.','Entry',r.description,r.student_id);
}
function acctReceipts(entry){
 return entry?.receipt_name?[{name:entry.receipt_name},...JSON.parse(entry.receipt_more||'[]')]:[];
}
function acctEntryRow(r){
 const row=acctRow(r.day+' · '+r.description,(r.student_name?r.student_name+' · ':'')+r.category+' · '+acctMethodName(r.method)+(r.vat===null?' · VAT not entered':' · VAT '+fmt(r.vat))+(r.kind==='settlement'?' · Fee '+fmt(r.fees):r.fee_estimate?' · Card fee '+fmt(r.fee_estimate):''),fmt(manualEntryAmount(r)));
 if(r.voided!=null){row.firstElementChild.append(make('p','tiny',r.void_reason==='superseded'?'Replaced · audit record':'Deleted · audit record'));return row}
 if(r.reference||r.receipt_name){const details=make('details','acct-note');details.append(make('summary','','Details'));if(r.reference)details.append(make('p','tiny',r.reference));for(const [index,file] of acctReceipts(r).entries()){const link=make('a','secondary',index?'Receipt '+(index+1):'Receipt');link.title=file.name;link.href='/api/admin/accounting/receipt/'+encodeURIComponent(r.id)+(file.id?'?file='+file.id:'');link.setAttribute('download','');details.append(link)}row.firstElementChild.append(details)}
 row.classList.add('acct-editable-row');const actions=make('div','acct-entry-actions');actions.append(button('Edit','secondary',()=>acctOpen(r.kind,r,r.student_id)),acctDeleteButton(r,!!r.recurring));row.append(actions);return row;
}
// Both editors are shared by the student detail screen and the general ledger.
let acctOpenSequence=0;
function accountingContext(owner){
 if(local||qaIdentity()!=='teacher')return null;
 if(currentStudioView==='accountingPage'){
  return {owner:'',status:$('#accountingStatus'),active:()=>qaIdentity()==='teacher'&&currentStudioView==='accountingPage'};
 }
 if(currentStudioView!=='extras')return null;
 if(!isManagedStudent(owner)){
  setStudioNotice($('#extraStatus'),reselectStudentMessage,'error');
  return null;
 }
 const epoch=studentDirectoryEpoch;
 return {owner,status:$('#extraStatus'),active:(strict=true)=>isManagedStudent(owner,strict?epoch:undefined)};
}

function showAccountingEditor(form,context,readEntry){
 const dialog=form.closest('dialog'),save=form.querySelector('[type=submit]'),status=form.querySelector('[role=status]:not(.attachment-status)');
 setStudioNotice(status);
 form.onsubmit=async event=>{
  event.preventDefault();
  if(!dialog.open||save.disabled||!admin||student)return;
  save.disabled=true;
  try{
   if(!context.active())throw Error(reselectStudentMessage);
   const data=await readEntry();
   // A receipt upload can outlive the dialog or its selected student.
   if(!dialog.open)return;
   const picker=form.elements.student_id;
   const selectionChanged=picker&&['sale','refund'].includes(data.kind)&&picker.value!==data.student_id;
   const wrongOwner=picker&&context.owner&&context.owner!==data.student_id;
   if(!context.active()||selectionChanged||wrongOwner)throw Error(reselectStudentMessage);
   setStudioNotice(status,'저장 중…');
   await api('admin/accounting/entry',data);
  }catch(err){
   if(dialog.open)setStudioNotice(status,err.message,'error');
   else if(context.active(false))setStudioNotice(context.status,err.message,'error');
   return;
  }finally{save.disabled=false}
  dialog.close();
  await refreshAccountingContext(context,context.owner?'거래 내역을 저장했습니다.':'');
 };
 showStudioViewDialog(dialog);
}
function acctPaymentActions(p){return [button('Edit','secondary',()=>openAcctCorrection(p)),acctDeletePaymentButton(p)]}
function acctPaymentRow(p,excluded=false){
 const row=acctRow(p.name||'Member',p.day+' · '+(p.kind==='refund'?'Refund':'Pass payment')+' · '+p.method+(p.adjusted?' · Adjusted':'')+(p.paid_out?' · Paid out':p.fee_estimate>0?' · Fee est. '+fmt(p.fee_estimate):'')+(excluded?' · Deleted':''),fmt(p.amount));row.classList.add('acct-editable-row','acct-transaction-record');
 if(p.adjusted){row.firstElementChild.append(make('p','tiny','Original: '+p.original_day+' · '+fmt(p.original_amount)));if(p.reason)row.firstElementChild.append(make('p','tiny',p.reason))}
 const actions=make('div','acct-entry-actions');
 if(!excluded)actions.append(...acctPaymentActions(p));

 row.append(actions);return row;
}
function acctDeletePaymentButton(p){
 return acctRemovalButton(p.id,'exclude_payment','Delete this transaction from Accounting? This is not a refund. Member payments, passes and original records will not change.','Transaction',null,p.student_id);
}
function openAcctCorrection(p){
 const f=$('#acctCorrectionForm'),context=accountingContext(p.student_id);
 if(!context||f.closest('dialog').open||f.querySelector('[type=submit]').disabled)return;
 acctOpenSequence++;
 f.reset();
 f.elements.day.value=p.day;
 f.elements.day.max=today();
 f.elements.amount.value=Math.abs(p.amount);
 const method=f.elements.method;
 method.value=[...method.options].some(option=>option.value===p.method)?p.method:'Other';
 showAccountingEditor(f,context,()=>({
  action:'adjust_payment',id:p.id,reason:f.elements.reason.value,day:f.elements.day.value,
  amount:Number(f.elements.amount.value),method:method.value
 }));
}
$('#acctCorrectionClose').onclick=()=>$('#acctCorrectionDialog').close();
function activeManualTransaction(entry){
 return entry.voided==null&&['sale','refund'].includes(entry.kind);
}
function ledgerTransactions(report){
 return [...report.payments,...report.entries.filter(activeManualTransaction)]
  .sort((a,b)=>b.day.localeCompare(a.day));
}
function ledgerRow(row,excluded=false){
 return row.order?acctPaymentRow(row,excluded):acctEntryRow(row);
}
function paintAcctLedger(){
 if(!admin||student||!acctReport)return;
 const q=$('#acctLedgerSearch').value.trim().toLowerCase();
 const rows=ledgerTransactions(acctReport).filter(p=>!q||
  [p.day,p.name,p.student_name,p.kind,p.description,p.method,p.amount,fmt(p.amount),p.id]
   .some(value=>String(value??'').toLowerCase().includes(q)));
 acctRows('acctPayments',rows,ledgerRow);
}
function paintAcctReport(){if(!admin||student||!acctReport)return;const r=acctReport,t=r.totals,m=fmt;$('#acctFeeNote').textContent=t.estimated_fees?'Includes '+m(t.estimated_fees)+' of estimated card fees.':'';paintAcctCardRates(r.card_rates||[]);acctKPIs('acctOverview',[['Gross receipts',m(t.gross+t.manual_sales)],['Net receipts',m(t.net_receipts)],['Cash surplus',m(t.cash_surplus)],['Refunds',m(t.refund)],['Expenses + fees',m(t.expenses+t.fees)],['Pending refunds',String(t.pending_refunds)]]);acctKPIs('acctOverviewSecondary',[['Unused + reserved passes',m(t.unused+t.reserved)],['Ended lesson value',m(t.ended)]]);acctKPIs('acctTransactionTotals',[['Pass payments',m(t.gross)],['Manual sales',m(t.manual_sales)],['Refunds',m(t.refund)],['Bank settlements',m(t.settlements)]]);acctKPIs('acctExpenseTotals',[['Expenses',m(t.expenses)],['Card fees (actual)',m(t.fees-(t.estimated_fees||0))],['Card fees (estimated)',m(t.estimated_fees||0)],['Total outgoings',m(t.expenses+t.fees)]]);acctKPIs('acctPassTotals',[['Unbooked valid',m(t.unused)],['Reserved future',m(t.reserved)],['Expired unused',m(t.expired)],['Ended lesson value (period)',m(t.ended)]]);acctKPIs('acctTaxTotals',[['Recorded output VAT',m(t.output_vat_recorded)],['Recorded input VAT',m(t.input_vat_recorded)],['Recorded difference only',m(t.output_vat_recorded-t.input_vat_recorded)],['Entries without VAT',String(t.unknown_vat)]]);acctKPIs('acctReportTotals',[['Net receipts',m(t.net_receipts)],['Expenses & fees',m(t.expenses+t.fees)],['Cash surplus',m(t.cash_surplus)],['Teaching hours',String(Math.round(t.teaching_minutes/60*100)/100)],['Lesson value / teaching hour',t.teaching_minutes?m(Math.round((t.ended-t.noshow)*60/t.teaching_minutes)):'—'],['Paying learners taught',String(t.students)],['No-show value',m(t.noshow)],['Legacy receipts to verify',m(t.legacy_gross)],['Cost-adjusted delivered value / hour',r.performance?.delivered_less_recorded_cost_per_hour==null?'—':m(r.performance.delivered_less_recorded_cost_per_hour)],['Avg. pass receipts / buyer',r.performance?.average_pass_receipts_per_buyer==null?'—':m(r.performance.average_pass_receipts_per_buyer)],['Cash surplus / net receipts',r.performance?.cash_surplus_ratio==null?'—':r.performance.cash_surplus_ratio+'%']]);paintAcctControl(r);acctBars('acctMonthly',r.monthly);acctBars('acctCategories',r.expense_categories);acctBars('acctBundles',r.bundles,false);const entries=r.entries.filter(e=>e.voided==null);paintAcctLedger();acctRows('acctExcludedPayments',r.excluded_payments||[],p=>acctPaymentRow(p,true));acctRows('acctEntryHistory',r.entries.filter(e=>e.voided!=null),acctEntryRow);acctRows('acctSettlements',entries.filter(e=>e.kind==='settlement'),acctEntryRow);acctRows('acctExpenses',entries.filter(e=>e.kind==='expense'),acctEntryRow);acctRows('acctPasses',r.passes,p=>{const row=acctRow(p.name+' · '+p.duration+' min × '+p.quantity,p.remaining+' / '+p.quantity+' left · Future '+m(p.reserved)+' · Ended '+m(p.ended)+(p.expired?' · Expired':'')+(p.source==='legacy'?' · Verify legacy':''),m(p.unbooked));if(p.gap)row.firstElementChild.append(make('p','tiny','Unallocated / adjustment: '+m(p.gap)));return row});acctRows('acctRecurring',r.templates,p=>{const row=acctRow(p.description,p.category,m(p.amount));const b=button('Repeat this month','secondary',async()=>{if(!confirm('Confirm this expense was paid this month?'))return;b.disabled=true;try{await api('admin/accounting/entry',{action:'repeat',id:p.id,day:today()});await loadAccounting()}catch(e){$('#accountingStatus').textContent=e.message;b.disabled=false}});row.classList.add('acct-editable-row');const actions=make('div','acct-entry-actions');actions.append(b,acctDeleteButton(p,true));row.append(actions);return row});acctReserve();paintAccounting()}
const acctClosingItems={payments:'Payments reviewed against bank / provider records',passes:'Lesson pass balances reviewed',refunds:'Refunds reconciled',receipts:'Cash receipts and cancellations reviewed',expenses:'Recurring and other expenses recorded',evidence:'Expense evidence reviewed',report_reviewed:'Monthly report reviewed'};
function paintAcctClosing(r){
 const valid=$('#acctPeriod').value==='month'&&r.start.slice(0,7)<today().slice(0,7);
 const host=$('#acctClosingChecks');host.replaceChildren();$('#acctClosingStatus').textContent=valid?'':'Select a completed calendar month.';
 for(const [key,label] of Object.entries(acctClosingItems)){const line=make('label','check'),input=document.createElement('input');input.type='checkbox';input.dataset.closeCheck=key;input.disabled=!valid;line.append(input,make('span','',label));host.append(line);}
 const save=$('#acctCloseMonth');save.disabled=true;host.onchange=()=>{save.disabled=!valid||[...host.querySelectorAll('input')].some(input=>!input.checked)};
 acctRows('acctClosingHistory',r.monthly_closes||[],v=>{const row=acctRow('Version '+v.version+' · '+v.month,'Saved '+seoulTimestamp(v.created),fmt(v.snapshot.totals.cash_surplus));row.append(button('Export snapshot','secondary',()=>{if(admin&&!student)acctCSV('studio-close-'+v.month+'-v'+v.version,[['Version',v.version],['Saved as of',v.snapshot.as_of],['Period',v.snapshot.start,v.snapshot.end],...Object.entries(v.snapshot.totals),...Object.entries(v.snapshot.performance),...Object.entries(v.snapshot.checks)])}));return row});
}
$('#acctCloseMonth').onclick=async()=>{if(!admin||student||!acctReport||$('#acctPeriod').value!=='month')return;const month=acctReport.start.slice(0,7);if(month!==$('#accountingMonth').value)return;const checks=Object.fromEntries([...$('#acctClosingChecks').querySelectorAll('input')].map(i=>[i.dataset.closeCheck,i.checked]));if(!confirm('Save a new reviewed snapshot for '+month+'? Existing versions will be preserved.'))return;const save=$('#acctCloseMonth');save.disabled=true;try{const d=await api('admin/accounting/close-month',{month,checks});if(!admin||student)return;await loadAccounting();$('#acctClosingStatus').textContent='Saved version '+d.version+'.'}catch(e){if(admin&&!student){$('#acctClosingStatus').textContent=e.message;save.disabled=false}}};
function paintAcctControl(r){
 paintAcctClosing(r);
 const t=r.totals,p=r.performance||{},x=r.exceptions||{},a=r.attention||{},m=fmt;
 const cmp=r.comparison,comparison=$('#acctComparison');comparison.textContent='';
 if(cmp){const delta=t.net_receipts-cmp.totals.net_receipts,base=cmp.totals.net_receipts;comparison.textContent='Net receipts vs '+cmp.start+' – '+cmp.end+': '+(delta>0?'+':'')+m(delta)+(base>0?' ('+(delta>0?'+':'')+(delta/base*100).toFixed(1)+'%)':'')+(cmp.partial?' · same elapsed days':'');}
 acctKPIs('acctCommitments',[['Outstanding paid value',m(t.unused+t.reserved)],['Outstanding paid hours',p.outstanding_minutes==null?'—':(p.outstanding_minutes/60).toFixed(1)],['Unbooked value expiring within 7 days',p.expiring_value==null?'—':m(p.expiring_value)],['Expired unused value',m(t.expired)]]);
 const items=[['Bank deposits awaiting confirmation',x.pending_bank,'transactions','bank_pending'],['Payments requiring review',x.payment_review,'transactions','review'],['Refunds awaiting completion',a.pending_refunds,'transactions','refund_pending'],['Payment ledger missing',x.missing_payment_ledger,'transactions',''],['Payment ledger without order',x.orphan_payments,'transactions',''],['Invalid pass balances',x.invalid_pass_balances,'passes'],['Unallocated pass values',a.pass_adjustments,'passes'],['Cash receipts pending',x.pending_receipts,'tax'],['Failed or uncertain receipts',x.failed_receipts,'tax'],['Missing expense attachments (period)',a.missing_expense_evidence,'expenses'],['Legacy payment activity (period)',a.legacy_payments,'transactions','']];
 const open=items.filter(v=>v[1]>0);const list=$('#acctAttention');list.replaceChildren();if(!open.length)list.append(make('p','tiny',Object.keys(x).length?'No flagged local exceptions. External statements still require reconciliation.':'Exception checks unavailable.'));for(const [label,count,tab,status] of open){const row=acctRow(label,'',String(count));row.classList.add('acct-attention-row');row.append(button('Review','secondary',()=>{acctSwitch(tab);if(tab==='transactions'){$('#accountingFilter').value=status||'';$('#acctOrderSearch').value='';$('#acctSourceFilter').value=label.startsWith('Legacy')?'legacy':'';$('#acctMethodFilter').value='';paintAccounting()}}));list.append(row)}
 $('#acctExpenseEvidence').textContent=(a.missing_expense_evidence??'—')+' active expenses without an attached receipt (selected period). Other evidence may exist.';
 const flow=Object.entries(r.flow||{}).sort(([a],[b])=>b.localeCompare(a));const max=Math.max(1,...flow.flatMap(([,v])=>[v.receipts,v.refunds+v.expenses+v.fees]));acctRows('acctChart',flow,([month,v])=>{const row=make('div','acct-flow-row');row.append(make('span','',month));for(const [label,value,kind] of [['Receipts',v.receipts,'in'],['Outflows',v.refunds+v.expenses+v.fees,'out']]){const line=make('div','acct-flow-line');line.append(make('span','tiny',label),make('span','',m(value)));const track=make('div','acct-flow-track'),bar=make('div','acct-flow-fill '+kind);bar.style.width=value/max*100+'%';track.append(bar);line.append(track);row.append(line)}return row});
 const receipts=accountingOrders.filter(o=>o.cash_receipt&&(accountingMonthMatch(o.paid_at||o.created)||accountingMonthMatch(o.refunded_at)||['queued','submitting','PENDING','FAILED','uncertain'].includes(o.cash_receipt.status)||['queued','submitting','PENDING','FAILED','uncertain'].includes(o.cash_receipt.cancel_status)));
 acctRows('acctReceiptActivity',receipts,o=>acctRow((o.student_display_name||o.name||'Member')+' · '+(o.display_number||o.id.slice(-8)),o.cash_receipt.status+(o.cash_receipt.cancel_status?' · Cancellation: '+o.cash_receipt.cancel_status:''),m(o.amount)));
}
function acctReserve(){const rate=Number($('#acctReserveRate').value||0);$('#acctReserveAmount').textContent=acctReport&&rate>=0&&rate<=100?'Suggested reserve: '+fmt(Math.round(Math.max(0,acctReport.totals.cash_surplus)*rate/100)):'—'}$('#acctReserveRate').oninput=acctReserve;
function acctCSV(name,rows){const q=v=>{let t=String(v??'');if(typeof v!=='number'&&/^[=+@\-\t\r]/.test(t))t="'"+t;return '"'+t.replaceAll('"','""')+'"'};downloadStudioBlob(new Blob(['\uFEFF'+rows.map(row=>row.map(q).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),name+'.csv',3000)}
$('#accountingCSV').onclick=()=>{if(!admin||student)return;acctCSV('studio-orders',[['Order ID','Member','Created (KST)','Minutes','Quantity','Remaining','Amount','Refund','Status','Source','Payment method','Cash receipt','Receipt cancellation'],...accountingFiltered().map(r=>[r.id,r.student_display_name||r.name,orderDate(r),r.duration,r.quantity,r.remaining,r.amount,r.refunded_amount||0,r.status,acctSource(r),r.payment_detail||r.payment_method||'',r.cash_receipt?.status||'',r.cash_receipt?.cancel_status||''])])};
function acctExport(tax=false){if(!admin||student||!acctReport)return;const r=acctReport,rows=[['Period',r.start,r.end],['Management records only; verify legacy payments and tax treatment'],['Metric','KRW / count'],...Object.entries(r.totals).filter(([key])=>!key.startsWith('real_test_')),[],['Management metrics'],...Object.entries(r.performance||{}),[],['Outstanding local exceptions'],...Object.entries(r.exceptions||{}),[],['Date','Kind','Category / Order','Description','Gross KRW','VAT entered','Fee','Reference','Status'],...r.entries.map(e=>[e.day,e.kind,e.category,e.description,manualEntryAmount(e),e.vat??'',e.fees,e.reference,e.voided===null?'active':'voided']),...r.payments.map(p=>[p.day,p.kind,p.order,p.method,p.amount,'','','',p.adjusted?'adjusted':p.source]),...(r.excluded_payments||[]).map(p=>[p.day,p.kind,p.order,p.method,p.amount,'','','','excluded'])];if(!tax)rows.push([],['Pass order','Member','Minutes','Quantity','Remaining','Unbooked','Reserved','Ended','Unallocated'],...r.passes.map(p=>[p.id,p.name,p.duration,p.quantity,p.remaining,p.unbooked,p.reserved,p.ended,p.gap]));acctCSV('studio-'+(tax?'tax-records':'management-report')+'-'+$('#accountingMonth').value,rows)}
$('#acctReportCSV').onclick=()=>acctExport();
$('#acctStudentCSV').onclick=async()=>{if(!admin||student||local)return;const identity=qaIdentity(),month=$('#accountingMonth').value;try{const r=await api('admin/accounting?month='+encodeURIComponent(month)+'&basis=month');if(identity!==qaIdentity())return;const grouped=new Map();const add=(id,name,amount)=>{const k=id||'unlinked',v=grouped.get(k)||{name:name||'Unlinked',sale:0,refund:0};v[amount>=0?'sale':'refund']+=Math.abs(amount);grouped.set(k,v)};for(const p of r.payments)add(p.student_id,p.name,p.amount);for(const e of r.entries)if(activeManualTransaction(e))add(e.student_id,e.student_name,manualEntryAmount(e));acctCSV('student-payments-'+month,[['Month','Member ID','Member','Receipts','Refunds','Net'],...Array.from(grouped,([id,v])=>[month,id==='unlinked'?'':id,v.name,v.sale,v.refund,v.sale-v.refund])])}catch(e){if(identity===qaIdentity())$('#accountingStatus').textContent=e.message}};
function acctMethodName(method){return method==='Card'?'Credit card':method}
function paintAcctCardRates(rates){
 $('#acctCardRateStart').value||=today();
 acctRows('acctCardRates',rates,r=>{
  const row=make('div','acct-card-rate'),remove=button('Delete','secondary',()=>saveAcctCardRate({start:r.start,remove:true},remove));
  remove.setAttribute('aria-label','Delete the rate from '+r.start);
  row.append(make('b','','Credit '+(r.rate/100).toFixed(2)+'%'),make('b','','Debit '+((r.debit??r.rate)/100).toFixed(2)+'%'),make('span','','from '+r.start),remove);return row;
 });
}
async function saveAcctCardRate(data,control){
 if(!admin||student||control.disabled)return;
 const status=$('#acctCardRateStatus');control.disabled=true;
 try{
  await api('admin/accounting/card-rate',data);
  if(!admin||student)return;
  if(!data.remove)for(const id of ['acctCardRate','acctDebitRate'])$('#'+id).value='';
  setStudioNotice(status);await loadAccounting();
 }catch(e){setStudioNotice(status,e.message,'error')}finally{control.disabled=false}
}
$('#acctCardRateForm').onsubmit=e=>{
 e.preventDefault();
 const hundredths=id=>$('#'+id).value===''?null:Math.round(Number($('#'+id).value)*100);
 void saveAcctCardRate({start:$('#acctCardRateStart').value,rate:hundredths('acctCardRate'),debit:hundredths('acctDebitRate')},e.submitter||$('#acctCardRateForm button'));
};
$('#acctTaxCSV').onclick=()=>acctExport(true);$('#acctPrint').onclick=()=>window.print();
const acctForm=$('#acctForm'),acctDialog=$('#acctDialog');function acctFormType(){const k=acctForm.elements.kind.value;$('#acctStudentLabel').hidden=!['sale','refund'].includes(k);$('#acctCategoryLabel').hidden=k!=='expense';$('#acctRecurringLabel').hidden=k!=='expense';$('#acctVatLabel').hidden=k==='settlement';$('#acctFeesLabel').hidden=k!=='settlement';acctForm.elements.amount.min=k==='settlement'?'0':'1';acctForm.elements.reference.required=k==='settlement'}
async function acctOpen(k='expense',entry=null,owner=''){
 const context=accountingContext(owner),fields=acctForm.elements;
 if(!context||acctDialog.open||acctForm.querySelector('[type=submit]').disabled)return;
 const request=++acctOpenSequence;
 let roster;
 try{roster=context.owner?extraData:await workspace('ledger')}catch(err){
  if(request===acctOpenSequence&&context.active())setStudioNotice(context.status,err.message,'error');
  return;
 }
 if(request!==acctOpenSequence||!context.active())return;
 const selected=context.owner?currentManagedStudent():rosterStudent(roster,entry?.student_id);
 if((context.owner||entry?.student_id)&&!selected){
  setStudioNotice(context.status,reselectStudentMessage,'error');
  return;
 }
 acctForm.reset();
 $('#acctFormTitle').textContent=entry?'Edit entry':'Add entry';
 fields.kind.disabled=!!entry||!!context.owner;
 fields.category.replaceChildren(...(acctReport?.categories||['Rent','Utilities','Software','Marketing','Supplies','Other']).concat([...new Set([entry,...acctReport?.entries||[]].filter(e=>e?.kind==='expense'&&!acctReport?.categories.includes(e.category)).map(e=>e.category))]).map(c=>new Option(c,c)));
 fields.kind.value=k;
 // Only the general ledger allows unlinked entries or moving an entry between members.
 const students=roster.students||[];
 const option=s=>new Option(teacherStudentName(s,students),s.id);
 if(context.owner)fields.student_id.replaceChildren(option(selected));
 else fields.student_id.replaceChildren(new Option('Unlinked / general',''),...studentRoster(students,undefined,selected?.id).map(option));
 fields.student_id.value=selected?.id||'';
 fields.student_id.disabled=!!context.owner;
 $('#acctStudentLabel').firstChild.textContent=context.owner?'Member':'Member (optional)';
 fields.day.value=fields.day.max=today();
 if(entry){
  for(const key of ['day','description','amount','vat','method','reference','category','fees'])fields[key].value=entry[key]??'';
  fields.recurring.checked=!!entry.recurring;
 }
 const receipts=acctReceipts(entry);
 attachmentField(fields.receipt,/\.(pdf|png|jpe?g)$/i).set(receipts[0]&&{name:receipts[0].name,more:receipts.slice(1)});
 acctFormType();
 showAccountingEditor(acctForm,context,()=>readAccountingEntry(fields,entry));
}
acctForm.elements.kind.onchange=acctFormType;$('#acctClose').onclick=()=>acctDialog.close();$('#acctAdd').onclick=()=>acctOpen();$('#acctExpense').onclick=()=>acctOpen('expense');$('#acctSale').onclick=()=>acctOpen('sale');$('#acctRefund').onclick=()=>acctOpen('refund');$('#acctSettlement').onclick=()=>acctOpen('settlement');$('#acctLedgerSearch').oninput=paintAcctLedger;
async function readAccountingEntry(f,entry){
 const k=f.kind.value;
 const data={
  ...(entry?{action:'edit_entry',id:entry.id}:{}),
  kind:k,student_id:['sale','refund'].includes(k)?f.student_id.value:'',
  day:f.day.value,description:f.description.value,category:k==='expense'?f.category.value:'',
  amount:Number(f.amount.value),vat:k==='settlement'||f.vat.value===''?null:Number(f.vat.value),
  method:f.method.value,reference:f.reference.value,fees:k==='settlement'?Number(f.fees.value||0):0,
  recurring:k==='expense'&&f.recurring.checked
 };
 const {attachment_files}=await attachmentField(f.receipt,/\.(pdf|png|jpe?g)$/i).collect();
 if(attachment_files)data.attachment_files=attachment_files;
 return data;
}
for(const id of ['accountingBasis','accountingFilter','acctMethodFilter','acctSourceFilter'])$('#'+id).onchange=paintAccounting;$('#acctOrderSearch').oninput=paintAccounting;for(const id of ['accountingMonth','acctPeriod'])$('#'+id).onchange=()=>loadAccounting().catch(e=>$('#accountingStatus').textContent=e.message);
async function refreshAccountingContext(context,notice){
 if(!context.active(false))return;
 try{
  // A ledger write cannot change bookings or passes. Preserve the rest of the
  // selected member's workspace, including any pending form selections.
  if(context.owner){
   const list=$('#memberLedgerRows');
   if(!list||list.dataset.owner!==context.owner)return;
   if(!await loadMemberLedger(list,context.owner,studentDirectoryEpoch,{afterWrite:true}))return;
  }else await loadAccounting();
  if(notice&&context.active(false))setStudioNotice(context.status,notice,'success');
 }catch{
  if(context.active(false))setStudioNotice(context.status,'변경은 완료됐지만 거래 내역을 불러오지 못했습니다. 새로고침해 주세요.','error');
 }
}

let memberLedgerRequest=0;
async function loadMemberLedger(list,owner,epoch,{afterWrite=false}={}){
 const request=++memberLedgerRequest;
 const active=()=>request===memberLedgerRequest&&list.isConnected&&isManagedStudent(owner,epoch);
 try{
  const report=await api('admin/accounting/student?owner='+encodeURIComponent(owner));
  if(!active())return false;
  // Validate the entire response before showing either the current or archived rows.
  const scoped=row=>{
   if(row.student_id&&row.student_id!==owner)throw Error(reselectStudentMessage);
   return {...row,student_id:owner};
  };
  const rows=ledgerTransactions(report).map(scoped);
  const deleted=[...report.excluded_payments,...report.entries.filter(r=>r.voided!=null)].map(scoped);
  const fragment=document.createDocumentFragment();
  if(!rows.length)fragment.append(make('p','tiny','등록된 거래 내역이 없습니다.'));
  for(const row of rows)fragment.append(ledgerRow(row));
  if(deleted.length){
   const details=make('details');
   details.append(make('summary','','삭제·제외된 기록'));
   for(const row of deleted)details.append(ledgerRow(row,true));
   fragment.append(details);
  }
  list.replaceChildren(fragment);
  return true;
 }catch(error){
  if(!active())return false;
  list.replaceChildren(make('p','tiny',error.message));
  if(afterWrite)throw error;
  return false;
 }
}
function renderStudentAccounting(host,owner,epoch){
 const actions=make('div','board-actions'),list=make('div');
 list.id='memberLedgerRows';
 list.dataset.owner=owner.id;
 actions.append(button('+ 수동 결제 등록','secondary',()=>acctOpen('sale',null,owner.id)),button('+ 수동 환불 기록','secondary',()=>acctOpen('refund',null,owner.id)));
 host.replaceChildren(make('h3','','수납 및 거래 내역'),actions,make('p','tiny','회계 기록만 변경합니다. 실제 결제 및 수강권 잔여 횟수는 별도 관리됩니다.'),list);
 void loadMemberLedger(list,owner.id,epoch);
}
async function loadAccounting(){if(!admin||student)return;const request=++acctRequest;$('#accountingStatus').textContent='Loading…';if(local){$('#accountingStatus').textContent='Accounting needs the deployed server.';return}const [r,o]=await Promise.all([api('admin/accounting?month='+encodeURIComponent($('#accountingMonth').value)+'&basis='+encodeURIComponent($('#acctPeriod').value)),api('admin/passes')]);if(!admin||student||request!==acctRequest)return;acctReport=r;accountingOrders=o.orders;paintAcctReport();if(acctTab==='reconcile')reconLoad();$('#accountingStatus').textContent=r.totals.legacy_gross||r.totals.legacy_refund?'Older payment records included; verify amounts and dates against bank records.':''}
