// One uploaded Excel file, reviewed in place of the Accounting tabs before anything is saved.
let acctImport=null,acctImportRequest=0;
const acctKindLabels={expense:'Expense',sale:'Income',refund:'Refund',settlement:'Income'};
// A deposit that pays out card sales already recorded keeps its own kind, so it is not counted twice.
const acctImportMethods=['Card','Debit card','Bank transfer','Cash','Other'].map(method=>[method,acctMethodName(method)]);
function acctImportKinds(r){return Object.entries(acctKindLabels).filter(([kind])=>kind!==(r.kind==='settlement'?'sale':'settlement'))}
function acctImportFee(r){
 if(r.kind==='settlement')return r.fees||0;
 const card=['Card','Debit card'].includes(r.method)&&['sale','refund'].includes(r.kind)&&acctImport.rates.find(x=>x.start<=r.day);
 const rate=!card?0:r.method==='Debit card'?card.debit??card.rate:card.rate;
 if(!rate||!r.amount)return 0;
 // The file lists the deposit after the fee; find the sale it came from, as Save does.
 const fee=amount=>Math.floor((amount*rate+5000)/10000);
 let amount=Math.round(r.amount*10000/(10000-rate));
 while(amount-fee(amount)<r.amount)amount++;
 while(amount-fee(amount)>r.amount)amount--;
 return fee(amount)*(r.kind==='sale'?1:-1);
}
function acctImportId(){return [...crypto.getRandomValues(new Uint8Array(16))].map(n=>n.toString(16).padStart(2,'0')).join('')}
function closeAcctImport(){
 acctImport=null;acctImportRequest++;
 $('#acctImport').hidden=true;$('#acctImport').replaceChildren();
 $('#acctImportStatus').replaceChildren();
 $('#accountingPage').classList.remove('acct-importing');
}
function acctImportIssues(r){
 const issues=[];
 if(!r.day||r.day>today())issues.push('day');
 if(!r.kind)issues.push('kind');
 if(!r.description)issues.push('description');
 if(r.amount==null||(!r.amount&&r.kind!=='settlement'))issues.push('amount');
 if(r.kind==='settlement'&&!r.reference)issues.push('reference');
 if(r.possible)issues.push('possible');
 return issues;
}
async function openAcctUpload(file){
 if(!file||!admin||student||local)return;
 const status=$('#acctImportStatus');
 if(acctImport){setStudioNotice(status,'Save or cancel this upload first.','error');return}
 const request=++acctImportRequest;
 if(!/\.xlsx$/i.test(file.name)){setStudioNotice(status,'Choose the .xlsx template.','error');return}
 if(file.size>STUDIO_UPLOAD_MAX){setStudioNotice(status,'Choose an Excel file up to 3 MB.','error');return}
 setStudioNotice(status,'Reading '+file.name+'…');
 try{
  const encoded=await new Promise((resolve,reject)=>{
   const reader=new FileReader();
   reader.onload=()=>resolve(String(reader.result).split(',')[1]);
   reader.onerror=()=>reject(reader.error);
   reader.readAsDataURL(file);
  });
  const [result,roster]=await Promise.all([api('admin/accounting/import/preview',{file:encoded}),api('studio/workspace',undefined,'GET',{headers:{'X-Studio-Scope':'ledger'}})]);
  if(request!==acctImportRequest||!admin||student)return;
  acctImport={id:acctImportId(),
   saved:[],count:0,name:file.name,rates:result.card_rates||[],students:roster.students||[],saving:false,open:false,
   rows:result.rows.map(r=>({...r,out:!!r.recorded,fields:new Set()}))};
  setStudioNotice(status);
  $('#acctImport').hidden=false;$('#accountingPage').classList.add('acct-importing');
  paintAcctImport();$('#acctImportTitle').focus({preventScroll:true});scrollTo({top:0});
 }catch(e){if(request===acctImportRequest)setStudioNotice(status,e.message,'error')}
}
function setAcctImportValue(r,key,value){
 r[key]=value;
 if(key==='category')r.suggested=false;
 // Saving finds the fee again when these change.
 if(['kind','amount','day'].includes(key))r.fees=0;
}
function acctImportField(r,key){
 const labels={day:'Date',kind:'Type',description:'Description',amount:'Amount',category:'Category',reference:'Reference',method:'Payment method',student_id:'Member'};
 let input;
 if(['kind','student_id','method'].includes(key)){
  input=document.createElement('select');
  const options=key==='kind'?acctImportKinds(r):key==='method'?acctImportMethods:
   [['','No member'],...studentRoster(acctImport.students,undefined,r.student_id).map(s=>[s.id,teacherStudentName(s,acctImport.students)])];
  if(key==='kind'&&!r.kind)input.append(new Option('Choose type',''));
  input.append(...options.map(([value,label])=>new Option(label,value)));
  input.value=r[key];
 }else{
  input=document.createElement('input');
  input.type=key==='day'?'date':key==='amount'?'number':'text';
  if(key==='day')input.max=today();
  if(input.type==='number'){input.min=0;input.step=1;input.placeholder=labels[key]}
  if(input.type==='text'){input.maxLength={category:60,reference:160}[key]||200;input.placeholder=key==='category'?'Category (optional)':labels[key]}
  input.value=r[key]??'';
 }
 input.setAttribute('aria-label',labels[key]+', row '+r.row);
 input.dataset.importField=r.row+':'+key;
 input.onchange=()=>{
  if(!acctImport||acctImport.saving)return;
  // A category changes nothing else on screen, so the list stays still.
  if(key==='category'){setAcctImportValue(r,key,input.value.trim());input.parentElement.querySelector('.acct-import-suggested')?.remove();return}
  setAcctImportValue(r,key,key==='amount'?(input.value===''||!input.checkValidity()?null:Number(input.value)):input.value.trim());
  paintAcctImport(r.row);
 };
 return input;
}
function acctImportCheckbox(label,onchange){
 const box=make('label','acct-import-pick'),input=document.createElement('input');
 input.type='checkbox';input.setAttribute('aria-label',label);
 input.onclick=e=>{if(acctImport&&!acctImport.saving)onchange(input.checked,e.shiftKey);paintAcctImportPicks()};
 box.append(input);return box;
}
function pickAcctImportRow(r,on,range){
 // Shift selects everything between the last two rows, in the order on screen.
 const shown=[...$('#acctImport').querySelectorAll('[data-import-pick]')].map(x=>Number(x.dataset.importPick));
 const from=shown.indexOf(acctImport.lastPick),to=shown.indexOf(r.row);
 const rows=range&&from>=0?shown.slice(Math.min(from,to),Math.max(from,to)+1):[r.row];
 for(const x of acctImport.rows)if(rows.includes(x.row))x.picked=on;
 acctImport.lastPick=r.row;
}
function applyAcctImportPicks(change){
 if(!acctImport||acctImport.saving)return;
 for(const r of acctImport.rows)if(r.picked){change(r);r.picked=false}
 acctImport.lastPick=null;paintAcctImport();
 $('#acctImport').querySelector('.acct-import-bar>.primary:enabled,.acct-import-bar>button')?.focus({preventScroll:true});
}
function acctImportPickBar(){
 const bar=make('div','acct-import-picks');bar.hidden=true;
 bar.setAttribute('role','group');bar.setAttribute('aria-label','Change selected entries');
 const choose=(key,title,options)=>{
  const input=document.createElement('select');
  input.append(new Option(title,''),...options.map(([value,label])=>new Option(label,value)));
  input.setAttribute('aria-label',title+' for selected entries');input.dataset.pickField=key;
  input.onchange=()=>{const value=input.value;if(value)applyAcctImportPicks(r=>setAcctImportValue(r,key,value))};
  return input;
 };
 const category=document.createElement('input');
 category.maxLength=60;category.placeholder='Set category';category.dataset.pickField='category';
 category.setAttribute('aria-label','Set category for selected entries');
 const applyCategory=()=>{const value=category.value.trim();if(value&&category.isConnected)applyAcctImportPicks(r=>{if(r.kind==='expense')setAcctImportValue(r,'category',value)})};
 category.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();applyCategory()}};
 category.onblur=e=>{if(!bar.contains(e.relatedTarget))applyCategory()};
 const count=make('b','acct-import-picked');count.setAttribute('role','status');
 bar.append(count,choose('kind','Set type',acctImportKinds({})),choose('method','Set method',acctImportMethods),
  category,
  button('Leave out','secondary',()=>applyAcctImportPicks(r=>{r.out=true;r.possible=''})),
  button('Clear','secondary',()=>applyAcctImportPicks(()=>{})));
 return bar;
}
function paintAcctImportPicks(){
 if(!acctImport)return;
 const host=$('#acctImport'),picked=acctImport.rows.filter(r=>r.picked),ids=new Set(picked.map(r=>r.row));
 for(const row of host.querySelectorAll('[data-import-pick]')){
  const on=ids.has(Number(row.dataset.importPick));
  row.classList.toggle('is-picked',on);row.querySelector('.acct-import-pick input').checked=on;
 }
 for(const group of host.querySelectorAll('.acct-import-group')){
  const all=group.querySelector('h3 input'),rows=[...group.querySelectorAll('[data-import-pick]')];
  const on=rows.filter(r=>r.classList.contains('is-picked')).length;
  all.checked=on===rows.length;all.indeterminate=on>0&&on<rows.length;
 }
 const bar=host.querySelector('.acct-import-picks');
 bar.hidden=!picked.length;bar.querySelector('.acct-import-picked').textContent=picked.length+' selected';
 // Only expenses have a category.
 bar.querySelector('[data-pick-field=category]').disabled=!picked.some(r=>r.kind==='expense');
}
function acctImportRow(r){
 const issues=r.out?[]:acctImportIssues(r),row=make('div','acct-import-row'+(issues.length?' needs-check':''));
 row.setAttribute('role','listitem');
 // A field that needed a check stays editable after it is fixed.
 for(const key of issues)if(key!=='possible')r.fields.add(key);
 const cell=(key,text)=>{
  const editable=!r.out&&(r.fields.has(key)||['kind','category','student_id','method'].includes(key));
  const box=make('div','acct-import-'+key+(issues.includes(key)?' field-check':''));
  box.append(editable?acctImportField(r,key):make('span','',text));
  return box;
 };
 const member=acctImport.students.find(s=>s.id===r.student_id);
 const description=cell('description',r.description);
 const detail=['sale','refund'].includes(r.kind)?cell('student_id',member?teacherStudentName(member,acctImport.students):'')
  :r.kind==='expense'?cell('category',r.category):cell('reference',r.kind?r.covers||'':'');
 detail.classList.add('acct-import-detail');
 const fee=r.out?0:acctImportFee(r);
 if(fee)detail.append(make('span','acct-import-suggested acct-import-fee',fee<0?'Fee refund':'Fee '+fmt(fee)));
 if(r.suggested&&!r.out)detail.append(make('span','acct-import-suggested','Suggested'));
 const toggle=button(r.out?'Add':'Leave out','secondary',()=>{r.out=!r.out;r.possible='';r.picked=false;paintAcctImport(r.row)});
 toggle.setAttribute('aria-label',toggle.textContent+': row '+r.row+' '+r.description);
 // Phones show two lines; type and Leave out open from the arrow.
 const more=button('','secondary acct-import-more',()=>{r.more=!r.more;row.classList.toggle('show-more',r.more);more.setAttribute('aria-expanded',String(r.more))});
 more.setAttribute('aria-label','Type and options: row '+r.row+' '+r.description);more.setAttribute('aria-expanded',String(!!r.more));
 row.classList.toggle('show-more',!!r.more);toggle.classList.add('acct-import-toggle');
 if(!r.out){
  row.dataset.importPick=r.row;
  row.append(acctImportCheckbox('Select row '+r.row+' '+r.description,(on,range)=>pickAcctImportRow(r,on,range)));
 }
 row.append(cell('day',r.day),cell('kind',acctKindLabels[r.kind]||''),description,cell('method',acctMethodName(r.method)),detail,
  cell('amount',r.amount==null?'':(['expense','refund'].includes(r.kind)?'−':'')+fmt(r.amount)),toggle,more);
 if(!r.out&&r.possible){
  const ask=make('div','acct-import-question');
  ask.append(make('span','','Is this the same payment? '+r.possible),
   button('Yes, leave out','secondary',()=>{r.recorded=r.possible;r.possible='';r.out=true;r.picked=false;paintAcctImport(r.row)}),
   button('No, add it','secondary',()=>{r.possible='';paintAcctImport(r.row)}));
  row.append(ask);toggle.hidden=true;
 }
 if(r.out&&r.recorded)description.append(make('span','acct-import-match',r.recorded));
 return row;
}
function acctImportGroup(title,rows,cls=''){
 const group=make('section','acct-import-group '+cls),list=make('div','acct-import-list');
 list.setAttribute('role','list');list.append(...rows.map(acctImportRow));
 const heading=make('h3','',title+' ('+rows.length+')');
 heading.prepend(acctImportCheckbox('Select all: '+title,on=>{for(const r of rows)r.picked=on}));
 group.append(heading,list);return group;
}
function paintAcctImport(changedRow=null){
 if(!acctImport)return;
 const host=$('#acctImport'),rows=acctImport.rows,active=document.activeElement?.dataset?.importField,checking=!!document.activeElement?.closest('.needs-check');
 const out=rows.filter(r=>r.out),check=rows.filter(r=>!r.out&&acctImportIssues(r).length);
 const ready=rows.filter(r=>!r.out&&!acctImportIssues(r).length);
 const title=make('h3','acct-import-title',acctImport.name);title.id='acctImportTitle';title.tabIndex=-1;
 const groups=[];
 if(check.length)groups.push(acctImportGroup('Needs a check',check,'is-check'));
 if(ready.length)groups.push(acctImportGroup('Ready',ready));
 if(out.length){
  const details=make('details','acct-import-out'),list=make('div','acct-import-list');
  details.open=acctImport.open;details.ontoggle=()=>{if(acctImport)acctImport.open=details.open};
  list.setAttribute('role','list');list.append(...out.map(acctImportRow));
  details.append(make('summary','','Already recorded or left out ('+out.length+')'),list);groups.push(details);
 }
 const sum=kind=>ready.filter(r=>r.kind===kind).reduce((n,r)=>n+r.amount+(kind==='expense'?0:Math.abs(acctImportFee(r))),0);
 const bar=make('div','acct-import-bar'),totals=make('div','acct-import-totals');
 for(const [label,value] of [['Income',sum('sale')],['Refunds',sum('refund')],['Expenses + fees',sum('expense')+ready.reduce((n,r)=>n+acctImportFee(r),0)]]){
  const item=make('span','',label+' ');item.append(make('b','',fmt(value)));totals.append(item);
 }
 const status=make('p','acct-import-error');status.setAttribute('role','status');
 const cancel=button('Cancel','secondary',closeAcctImport);
 const save=button(ready.length===1?'Save 1 entry':'Save '+ready.length+' entries','primary',()=>saveAcctImport(ready,check,status,[save,cancel]));
 save.disabled=!ready.length;
 bar.append(acctImportPickBar(),totals,cancel,save,status);
 host.replaceChildren(title,...groups,bar);paintAcctImportPicks();
 if(changedRow!==null){
  const next=host.querySelector('.field-check :is(input,select)');
  const same=active&&host.querySelector('[data-import-field="'+CSS.escape(active)+'"]');
  (same&&(!checking||same.closest('.field-check'))?same:next||save).focus({preventScroll:true});
 }
}
async function saveAcctImport(ready,left,status,controls){
 const current=acctImport;
 if(!current||current.saving)return;
 current.saving=true;for(const c of controls)c.disabled=true;setStudioNotice(status,'Saving…');
 try{
  await api('admin/accounting/import/save',{import_id:current.id,entries:ready.map(r=>({
   row:r.row,kind:r.kind,day:r.day,description:r.description,category:r.kind==='expense'?r.category:'',amount:r.amount,
   method:r.method,reference:r.kind==='settlement'?r.reference:'',student_id:['sale','refund'].includes(r.kind)?r.student_id:''}))});
 }catch(e){
  current.saving=false;for(const c of controls)c.disabled=false;setStudioNotice(status,e.message,'error');return;
 }
 if(acctImport!==current)return;
 const saved=[...current.saved,current.id],count=current.count+ready.length;
 closeAcctImport();
 // Rows that still need a check stay open, ready for a second save.
 if(left.length){
  acctImport={...current,id:acctImportId(),saved,count,saving:false,rows:left};
  $('#acctImport').hidden=false;$('#accountingPage').classList.add('acct-importing');paintAcctImport();scrollTo({top:0});
 }
 // Open the month of the newest saved entry so the result is on screen.
 $('#accountingMonth').value=ready.reduce((last,r)=>r.day>last?r.day:last,'').slice(0,7);
 const done=$('#acctImportStatus'),undo=button('Undo','secondary',async()=>{
  undo.disabled=true;
  try{for(const id of saved)await api('admin/accounting/import/undo',{import_id:id});setStudioNotice(done,'Upload removed.');await loadAccounting()}
  catch(e){undo.disabled=false;setStudioNotice($('#accountingStatus'),e.message,'error')}
 });
 setStudioNotice(done,count===1?'1 entry saved.':count+' entries saved.','success');done.append(undo);
 loadAccounting().catch(e=>setStudioNotice($('#accountingStatus'),e.message,'error'));
}
$('#acctUpload').onclick=()=>$('#acctUploadFile').click();
$('#acctUploadFile').onchange=e=>{const file=e.target.files[0];e.target.value='';void openAcctUpload(file)};
// Anywhere on the page counts, so a near miss never opens the file in place of the studio.
for(const type of ['dragover','drop'])document.addEventListener(type,e=>{
 if(currentStudioView!=='accountingPage'||document.querySelector('dialog[open]')||![...e.dataTransfer?.types||[]].includes('Files'))return;
 e.preventDefault();if(type==='drop')void openAcctUpload(e.dataTransfer.files[0]);
});
