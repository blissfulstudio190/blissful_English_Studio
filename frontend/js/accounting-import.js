// One uploaded Excel file, reviewed in place of the Accounting tabs before anything is saved.
let acctImport=null,acctImportRequest=0;
const acctKindLabels={expense:'Expense',sale:'Income',refund:'Refund',settlement:'Settlement'};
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
 if(r.kind==='expense'&&!r.category)issues.push('category');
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
  const [result,roster]=await Promise.all([api('admin/accounting/import/preview',{file:encoded}),api('studio/workspace')]);
  if(request!==acctImportRequest||!admin||student)return;
  acctImport={id:acctImportId(),
   saved:[],count:0,name:file.name,categories:result.categories,students:roster.students||[],saving:false,open:false,
   rows:result.rows.map(r=>({...r,out:!!r.recorded,fields:new Set()}))};
  setStudioNotice(status);
  $('#acctImport').hidden=false;$('#accountingPage').classList.add('acct-importing');
  paintAcctImport();$('#acctImportTitle').focus({preventScroll:true});scrollTo({top:0});
 }catch(e){if(request===acctImportRequest)setStudioNotice(status,e.message,'error')}
}
function acctImportField(r,key){
 const labels={day:'Date',kind:'Type',description:'Description',amount:'Amount',category:'Category',reference:'Reference',student_id:'Member'};
 let input;
 if(['kind','category','student_id'].includes(key)){
  input=document.createElement('select');
  const options=key==='kind'?Object.entries(acctKindLabels):key==='category'?acctImport.categories.map(c=>[c,c])
   :[['','No member'],...studentRoster(acctImport.students,undefined,r.student_id).map(s=>[s.id,teacherStudentName(s,acctImport.students)])];
  if(!r[key]&&key!=='student_id')input.append(new Option('Choose '+labels[key].toLowerCase(),''));
  input.append(...options.map(([value,label])=>new Option(label,value)));
  input.value=r[key];
 }else{
  input=document.createElement('input');
  input.type=key==='day'?'date':key==='amount'?'number':'text';
  if(key==='day')input.max=today();
  if(input.type==='number'){input.min=0;input.step=1;input.placeholder=labels[key]}
  if(input.type==='text'){input.maxLength=key==='reference'?160:200;input.placeholder=labels[key]}
  input.value=r[key]??'';
 }
 input.setAttribute('aria-label',labels[key]+', row '+r.row);
 input.dataset.importField=r.row+':'+key;
 input.onchange=()=>{
  if(!acctImport||acctImport.saving)return;
  if(key==='amount')r[key]=input.value===''||!input.checkValidity()?null:Number(input.value);
  else r[key]=input.value.trim();
  if(key==='category')r.suggested=false;
  // Saving finds the fee again when these change.
  if(['kind','amount','day'].includes(key))r.fees=0;
  if(key==='kind'&&r.kind==='settlement'&&!r.reference)r.reference=(r.day+' '+r.merchant).trim().slice(0,160);
  paintAcctImport(r.row);
 };
 return input;
}
function acctImportRow(r){
 const issues=r.out?[]:acctImportIssues(r),row=make('div','acct-import-row'+(issues.length?' needs-check':''));
 row.setAttribute('role','listitem');
 // A field that needed a check stays editable after it is fixed.
 for(const key of issues)if(key!=='possible')r.fields.add(key);
 const cell=(key,text)=>{
  const editable=!r.out&&(r.fields.has(key)||['kind','category','student_id'].includes(key));
  const box=make('div','acct-import-'+key+(issues.includes(key)?' field-check':''));
  box.append(editable?acctImportField(r,key):make('span','',text));
  return box;
 };
 const member=acctImport.students.find(s=>s.id===r.student_id);
 const description=cell('description',r.description);
 const detail=['sale','refund'].includes(r.kind)?cell('student_id',member?teacherStudentName(member,acctImport.students):'')
  :r.kind==='expense'?cell('category',r.category):cell('reference',r.kind?r.reference:'');
 detail.classList.add('acct-import-detail');
 if(r.kind==='settlement'&&r.fees&&!r.out)detail.append(make('span','acct-import-suggested',r.fees<0?'Fee refund':'Fee '+fmt(r.fees)));
 if(r.suggested&&!r.out)detail.append(make('span','acct-import-suggested','Suggested'));
 const toggle=button(r.out?'Add':'Leave out','secondary',()=>{r.out=!r.out;r.possible='';paintAcctImport(r.row)});
 toggle.setAttribute('aria-label',toggle.textContent+': row '+r.row+' '+r.description);
 // Phones show two lines; type and Leave out open from the arrow.
 const more=button('','secondary acct-import-more',()=>{r.more=!r.more;row.classList.toggle('show-more',r.more);more.setAttribute('aria-expanded',String(r.more))});
 more.setAttribute('aria-label','Type and options: row '+r.row+' '+r.description);more.setAttribute('aria-expanded',String(!!r.more));
 row.classList.toggle('show-more',!!r.more);toggle.classList.add('acct-import-toggle');
 row.append(cell('day',r.day),cell('kind',acctKindLabels[r.kind]||''),description,detail,
  cell('amount',r.amount==null?'':(['expense','refund'].includes(r.kind)?'−':'')+fmt(r.amount)),toggle,more);
 if(!r.out&&r.possible){
  const ask=make('div','acct-import-question');
  ask.append(make('span','','Is this the same payment? '+r.possible),
   button('Yes, leave out','secondary',()=>{r.recorded=r.possible;r.possible='';r.out=true;paintAcctImport(r.row)}),
   button('No, add it','secondary',()=>{r.possible='';paintAcctImport(r.row)}));
  row.append(ask);toggle.hidden=true;
 }
 if(r.out&&r.recorded)description.append(make('span','acct-import-match',r.recorded));
 return row;
}
function acctImportGroup(title,rows,cls=''){
 const group=make('section','acct-import-group '+cls),list=make('div','acct-import-list');
 list.setAttribute('role','list');list.append(...rows.map(acctImportRow));
 group.append(make('h3','',title+' ('+rows.length+')'),list);return group;
}
function paintAcctImport(changedRow=null){
 if(!acctImport)return;
 const host=$('#acctImport'),rows=acctImport.rows,active=document.activeElement?.dataset?.importField;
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
 const sum=kind=>ready.filter(r=>r.kind===kind).reduce((n,r)=>n+r.amount,0);
 const bar=make('div','acct-import-bar'),totals=make('div','acct-import-totals');
 for(const [label,value] of [['Income',sum('sale')],['Refunds',sum('refund')],['Expenses + fees',sum('expense')+ready.reduce((n,r)=>n+(r.kind==='settlement'?r.fees||0:0),0)]]){
  const item=make('span','',label+' ');item.append(make('b','',fmt(value)));totals.append(item);
 }
 const status=make('p','acct-import-error');status.setAttribute('role','status');
 const cancel=button('Cancel','secondary',closeAcctImport);
 const save=button(ready.length===1?'Save 1 entry':'Save '+ready.length+' entries','primary',()=>saveAcctImport(ready,check,status,[save,cancel]));
 save.disabled=!ready.length;
 bar.append(totals,cancel,save,status);
 host.replaceChildren(title,...groups,bar);
 if(changedRow!==null){
  const next=host.querySelector('.field-check :is(input,select)');
  const same=active&&host.querySelector('[data-import-field="'+CSS.escape(active)+'"]');
  (same&&same.closest('.field-check')?same:next||save).focus({preventScroll:true});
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
