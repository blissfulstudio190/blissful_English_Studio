// Accounting reconciliation: read-only import preview and explicit reviewed allocations.
// Static, trusted markup belongs in the cached accounting bundle, not every startup shell.
function mountReconciliationPanel(){
 const before=document.querySelector('[data-acct-tab="expenses"]');
 before.insertAdjacentHTML('beforebegin', `<button type="button" data-acct-tab="reconcile">Reconciliation</button>`);
 const tab=before.previousElementSibling;
 tab.setAttribute('aria-selected',String(acctTab==='reconcile'));
 tab.onclick=()=>acctSwitch('reconcile');
 document.querySelector('[data-acct-panel="expenses"]').insertAdjacentHTML('beforebegin', `<div class="card acct-panel hidden" data-acct-panel="reconcile">
<div class="acct-inline"><div><h3>Payment reconciliation · 결제 대사</h3><p class="tiny">Compare verified receipts with existing accounting records and manually issued passes. Links never charge, refund or issue another pass.</p></div></div>
<div class="acct-kpis" id="reconTotals"></div>
<div class="studio-action-group"><button type="button" class="secondary" id="reconExport">Export reconciliation CSV</button></div><p id="reconStatus" class="tiny" role="status"></p>
<details id="reconImport" class="acct-note"><summary>Import external transactions</summary>
<p class="tiny">Use the original 결제선생 transaction-history Excel file or normalized CSV for verified card, bank and cash evidence. Excel imports supported approved card invoices only; review cancellations, other channels and debit-card classifications separately. Never include card/account numbers or credentials.</p>
<div class="studio-action-group"><a class="secondary" href="/static/reconciliation-template.csv" download>CSV template</a><label class="secondary">Choose CSV / Excel file<input id="reconFile" type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"></label></div>
<label>Or paste CSV<textarea id="reconInput" rows="4" placeholder="source,reference,day,kind,amount,method,buyer"></textarea></label>
<div class="studio-action-group"><button class="secondary" id="reconPreview" type="button">Preview import</button></div>
<section id="reconReview" hidden></section>
</details>
<section class="recon-section"><h3>External receipts & refunds</h3><div id="reconEvidence" class="acct-list"></div></section>
<section class="recon-section"><h3>Manually issued passes</h3><p class="tiny">Link recorded sales or classify free, pending and administrative grants. Unreviewed historical passes are not counted as new sales.</p><div id="reconGrants" class="acct-list"></div></section>
</div>
`);
}
mountReconciliationPanel();
let reconSequence=0,reconPreviewPayload=null,reconWorkbook=null,reconFileSequence=0,reconReport=null;
const reconLabels={payssam:'결제선생',bank:'Bank transfer',cash:'Cash'};
const reconStates={unreviewed:'Needs review',pending:'Payment pending',complimentary:'Free / compensation',adjustment:'Administrative adjustment'};
function reconContext(){
 return admin&&!student&&!local&&qaIdentity()==='teacher'&&currentStudioView==='accountingPage'&&acctTab==='reconcile';
}
function reconMessage(text,error=false){setStudioNotice($('#reconStatus'),text,error?'error':undefined)}
async function reconLoad(){
 if(!reconContext())return;
 const sequence=++reconSequence;
 reconReport=null;$('#reconExport').disabled=true;
 reconMessage('Loading reconciliation…');
 try{
  const report=await api('admin/accounting/reconcile?month='+encodeURIComponent($('#accountingMonth').value)+'&basis='+encodeURIComponent($('#acctPeriod').value));
  if(sequence!==reconSequence||!reconContext())return;
  reconReport=report;reconPaint(report);$('#reconExport').disabled=false;reconMessage('');
 }catch(e){if(sequence===reconSequence&&reconContext())reconMessage(e.message,true)}
}
function reconPaint(report){
 const evidence=report.evidence||[],grants=report.grants||[];
 acctKPIs('reconTotals',[['External evidence',String(evidence.length)],['Reconciled',String(evidence.filter(e=>e.allocated===e.amount).length)],['External amount to review',fmt(evidence.reduce((n,e)=>n+Math.max(0,e.amount-e.allocated),0))],['Manual passes to review',String(grants.filter(g=>!g.funded&&g.state==='unreviewed').length)]]);
 acctRows('reconEvidence',evidence,e=>reconEvidenceRow(e,report.students||[]));
 acctRows('reconGrants',grants,reconGrantRow);
}
function reconRecord(title,description,status,matched){
 const outer=make('article','recon-record'),meta=make('div','recon-meta');
 meta.append(make('h4','',title),make('span','recon-status'+(matched?' matched':''),status));
 outer.append(meta,make('div','tiny',description));return outer;
}
function reconActionLabel(text,control){
 const label=make('label','',text);label.append(control);return label;
}
function reconField(type,name,value=''){
 const el=make('input');el.type=type;el.name=name;el.value=value;el.required=true;return el;
}
async function reconWrite(route,data,control){
 if(!reconContext()||control.disabled)return;
 control.disabled=true;
 try{
  await api('admin/accounting/reconcile/'+route,{...data,verified:true});
  if(reconContext())await loadAccounting();
 }catch(e){if(reconContext())reconMessage(e.message,true)}
 finally{control.disabled=false}
}
function reconLinks(row,record,route){
 const host=make('div','recon-links');
 for(const link of record.links){
  const line=make('div','recon-link');
  line.append(make('span','tiny',link.label+' · '+fmt(link.amount)+(link.valid===false?' · Needs review':'')));
  const remove=button('Unlink','secondary',()=>{
   if(confirm('Remove this accounting link? The original payment and pass will remain unchanged.'))
    reconWrite(route,{subject:record.id,target:link.target,action:'unlink',reason:'Administrator removed allocation'},remove)
  });
  line.append(remove);host.append(line);
 }
 row.append(host);
}
function reconAllocation(record,route,limit){
 if(!record.candidates.length)return make('p','tiny','No eligible existing transaction. Review the Transactions tab before adding an actual missing receipt.');
 const form=make('form','recon-form'),select=make('select');select.required=true;select.name='target';
 const blank=make('option','','Select existing transaction');blank.value='';select.append(blank);
 for(const item of record.candidates){
  const label=(item.name||item.description)+' · '+item.day+' · '+fmt(item.available);
  const option=make('option','',label);option.value=item.id;select.append(option);
 }
 const amount=reconField('number','amount');amount.min='1';amount.step='1';
 const reason=reconField('text','reason');reason.maxLength=500;reason.placeholder='Reason / evidence checked';
 select.onchange=()=>{const choice=record.candidates.find(c=>c.id===select.value);amount.value=choice?Math.min(limit,choice.available):'';amount.max=choice?Math.min(limit,choice.available):''};
 const note=reconActionLabel('Confirmation note',reason);note.className='full';
 const units=route==='link-grant'&&record.units==null?reconField('number','units',record.quantity):null;
 if(units){units.step='0.5';units.min=String(record.quantity-0.5);units.max=String(record.quantity)}
 const save=submitButton('Confirm link','primary full');
 form.append(reconActionLabel('Existing accounting transaction',select),reconActionLabel('Allocated amount (KRW)',amount));
 if(units)form.append(reconActionLabel('Original issued passes',units));
 form.append(note,save);
 form.onsubmit=event=>{
  event.preventDefault();
  if(confirm('Confirm this is the same payment? No money or pass will be created.'))
   reconWrite(route,{subject:record.id,target:select.value,amount:Number(amount.value),reason:reason.value,units:units?Number(units.value):record.units},save)
 };
 return form;
}
function reconEvidenceRow(e,students){
 const status=e.allocated===e.amount?'Reconciled':e.allocated>0?'Partially linked':'Needs review';
 const row=reconRecord((e.buyer||'Unidentified payer')+' · '+fmt(e.amount),reconLabels[e.source]+' · '+e.day+' · '+(e.kind==='refund'?'Refund':'Payment')+' · Ref '+e.reference_hint,status,e.allocated===e.amount);
 reconLinks(row,e,'link-evidence');
 if(e.allocated<e.amount)row.append(reconAllocation(e,'link-evidence',e.amount-e.allocated));
 if(!e.links.length&&students.length)row.append(reconMissing(e,students));
 return row;
}
function reconMissing(e,students){
 const details=make('details','acct-note');details.append(make('summary','','Record genuinely missing transaction'));
 const form=make('form','recon-form'),select=make('select');select.required=true;select.name='student_id';
 const first=make('option','','Choose student');first.value='';select.append(first);
 for(const student of students){const option=make('option','',student.name);option.value=student.id;select.append(option)}
 const reason=reconField('text','reason');reason.maxLength=500;
 const save=submitButton('Record verified receipt','primary full');
 form.append(reconActionLabel('Student',select),reconActionLabel('Evidence reviewed / reason',reason),save);
 form.onsubmit=event=>{
  event.preventDefault();
  if(confirm('Record this actual missing transaction in Accounting? Confirm no existing sale or order already represents it. This does not issue a pass, charge or refund money.'))
   reconWrite('record-missing',{subject:e.id,student_id:select.value,reason:reason.value},save);
 };
 details.append(form);return details;
}
function reconClassification(g){
 const form=make('form','recon-form'),select=make('select');select.name='state';
 for(const [key,label] of Object.entries(reconStates)){const option=make('option','',label);option.value=key;select.append(option)}
 select.value=g.state;const reason=reconField('text','reason');reason.maxLength=500;reason.placeholder='Reason';
 const save=submitButton('Save classification','secondary full');
 form.append(reconActionLabel('Issuance reason',select),reconActionLabel('Note',reason),save);
 form.onsubmit=event=>{event.preventDefault();reconWrite('classify-grant',{subject:g.id,state:select.value,reason:reason.value},save)};
 return form;
}
function reconGrantRow(g){
 const status=g.funded?'Linked · '+fmt(g.funded):reconStates[g.state]||'Needs review';
 const row=reconRecord(g.name+' · '+g.duration+' min × '+g.quantity,g.day+' · '+g.remaining+' remaining'+(g.status==='revoked'?' · Revoked':''),status,g.funded>0);
 reconLinks(row,g,'link-grant');
 if(g.status==='paid'){
  const details=make('details','acct-note');details.append(make('summary','','Link recorded sale'),reconAllocation(g,'link-grant',1000000000));row.append(details);
  if(!g.links.length)row.append(reconClassification(g));
 }
 return row;
}
// Strict CSV parser: quoted commas, escaped quotes and CRLF; no ambiguous headings.
function reconParseCSV(raw){
 const parsed=[];let row=[],field='',quoted=false;
 for(let i=0;i<raw.length;i++){
  const char=raw[i];
  if(char==='"'){if(quoted&&raw[i+1]==='"'){field+='"';i++}else quoted=!quoted;continue}
  if(!quoted&&(char===','||char==='\n'||char==='\r')){
   row.push(field.trim());field='';
   if(char!==','){if(row.some(Boolean))parsed.push(row);row=[];if(char==='\r'&&raw[i+1]==='\n')i++}
  }else field+=char;
 }
 if(quoted)throw Error('Unclosed quoted CSV field.');
 row.push(field.trim());if(row.some(Boolean))parsed.push(row);
 const fields=['source','reference','day','kind','amount','method','buyer'];
 if(parsed.shift()?.join(',').replace(/^\uFEFF/,'')!==fields.join(','))throw Error('Use the reconciliation CSV template headings.');
 if(!parsed.length||parsed.length>500||parsed.some(r=>r.length!==fields.length||!/^\d+$/.test(r[4])))throw Error('Check CSV rows and integer KRW amounts (1–500 rows).');
 return parsed.map(r=>({...Object.fromEntries(fields.map((key,i)=>[key,r[i]])),amount:Number(r[4])}));
}
function reconResetPreview(){
 $('#reconReview').hidden=true;reconPreviewPayload=null;
}
$('#reconFile').onchange=async event=>{
 const file=event.target.files[0],sequence=++reconFileSequence;
 reconWorkbook=null;reconResetPreview();$('#reconInput').value='';
 if(!file)return;
 const control=$('#reconPreview');control.disabled=true;
 try{
  if(/\.xlsx$/i.test(file.name)){
   if(file.size>STUDIO_UPLOAD_MAX)throw Error('Choose an Excel file up to 3 MB.');
   const encoded=await new Promise((resolve,reject)=>{
    const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);
    reader.onerror=()=>reject(Error('Unable to read Excel file.'));reader.readAsDataURL(file);
   });
   if(sequence!==reconFileSequence||!reconContext())return;
   reconWorkbook=encoded;reconMessage('Excel ready. Preview before saving.');
  }else{
   if(!/\.csv$/i.test(file.name)||file.size>500000)throw Error('Choose a CSV file up to 500 KB.');
   const raw=await file.text();if(sequence!==reconFileSequence||!reconContext())return;
   $('#reconInput').value=raw;reconMessage('');
  }
 }catch(e){if(sequence===reconFileSequence&&reconContext()){event.target.value='';reconMessage(e.message,true)}}
 finally{if(sequence===reconFileSequence)control.disabled=false}
};
$('#reconInput').oninput=()=>{reconFileSequence++;reconWorkbook=null;$('#reconFile').value='';$('#reconPreview').disabled=false;reconResetPreview()};
$('#reconPreview').onclick=async()=>{
 if(!reconContext())return;
 const control=$('#reconPreview'),sequence=reconFileSequence;control.disabled=true;reconResetPreview();
 try{
  const payload=reconWorkbook?{payssam_file:reconWorkbook}:{rows:reconParseCSV($('#reconInput').value)};
  const result=await api('admin/accounting/reconcile/preview',payload);
  if(sequence!==reconFileSequence||!reconContext())return;
  reconPreviewPayload=payload;
  const host=$('#reconReview');host.replaceChildren(make('h4','','Import preview · '+result.rows.length+' transactions'));
  for(const item of result.rows)host.append(acctRow(item.buyer||'Unidentified payer',item.day+' · '+reconLabels[item.source]+' · '+item.method+(item.recorded?' · Already imported':' · New evidence'),fmt(item.amount)));
  const save=button('Save verified evidence','primary',async()=>{
   if(!reconContext()||reconPreviewPayload!==payload||!confirm('Save these verified external receipts as evidence only? Confirm method and amounts; this will not add sales or issue passes.'))return;
   save.disabled=true;
   try{await api('admin/accounting/reconcile/import',{...payload,verified:true});if(reconContext()&&sequence===reconFileSequence){reconResetPreview();$('#reconInput').value='';$('#reconFile').value='';reconWorkbook=null;await reconLoad()}}
   catch(e){if(reconContext())reconMessage(e.message,true)}
   finally{save.disabled=false}
  });
  host.append(save);host.hidden=false;reconMessage('');
 }catch(e){if(sequence===reconFileSequence&&reconContext())reconMessage(e.message,true)}
 finally{if(sequence===reconFileSequence)control.disabled=false}
};

$('#reconExport').onclick=()=>{
 if(!reconContext()||!reconReport)return;
 const rows=[['Reconciliation for selected period', $('#accountingMonth').value],['External source','Date','Type','Buyer','Reference fingerprint','Amount KRW','Linked KRW','Remaining KRW'],
  ...(reconReport.evidence||[]).map(e=>[e.source,e.day,e.kind,e.buyer,e.reference_hint,e.amount,e.allocated,e.amount-e.allocated]),
  [],['Manual pass member','Grant date','Duration','Quantity','Remaining','Recorded funding KRW','Classification'],
  ...(reconReport.grants||[]).map(g=>[g.name,g.day,g.duration,g.units??g.quantity,g.remaining,g.funded,g.state])];
 acctCSV('studio-reconciliation-'+$('#accountingMonth').value,rows);
};
