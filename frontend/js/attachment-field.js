// One file list for every teacher form that takes documents. The server keeps the first
// file with the item and the others beside it; see studio_attachment_files.py.
const STUDIO_ATTACHMENT_MAX=10,STUDIO_ATTACHMENT_TYPES=/\.(pdf|png|jpe?g|txt|docx|xlsx|pptx)$/i;
function readFileData(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(String(reader.result).split(',')[1]||'');
  reader.onerror=()=>reject(Error(file.name+' · 파일을 읽지 못했어요.'));
  reader.readAsDataURL(file);
 });
}
function attachmentProblem(file,types=STUDIO_ATTACHMENT_TYPES){
 if(!types.test(file.name))return '지원하지 않는 파일이에요.';
 if(!file.size)return '빈 파일이에요.';
 return file.size>STUDIO_UPLOAD_MAX?'3MB 이하 파일만 첨부할 수 있어요.':'';
}
// Keep the extension when a long name has to be shortened.
function attachmentFileName(name){
 const dot=name.lastIndexOf('.'),extension=dot>0?name.slice(dot):'';
 return name.length<=120?name:name.slice(0,120-extension.length)+extension;
}
async function uploadAttachmentFile(file){
 return (await api('admin/attachment-file',{name:attachmentFileName(file.name),data:await readFileData(file)})).id;
}
function attachmentSummary(attachment){
 const more=attachment?.more?.length||0;
 return attachment?attachment.name+(more?' 외 '+more+'개':''):'';
}
const attachmentFields=new WeakMap();
function attachmentField(input,types=STUDIO_ATTACHMENT_TYPES,{max=STUDIO_ATTACHMENT_MAX,unit='개',sorted=false,view=null,onOrder=null}={}){
 if(attachmentFields.has(input))return attachmentFields.get(input);
 // `current` is the saved first file, other saved files have an id, and new ones hold a File.
 // `view` draws the same list as pictures; `onOrder` hears which earlier place each item came from.
 let items=[],original='',source=null,busy=false,paintView=null;
 const noun=view?'사진':'파일';
 const list=make('ul','attachment-files'),status=make('p','message attachment-status');
 list.setAttribute('aria-label','첨부한 파일');status.setAttribute('role','status');
 input.multiple=true;(input.closest('label')||input).after(list,status);
 const key=item=>item.id||[item.file.name,item.file.size,item.file.lastModified].join('/');
 const snapshot=()=>JSON.stringify(items.map(key));
 const changed=()=>snapshot()!==original;
 function notify(){input.dispatchEvent(new Event('input',{bubbles:true}))}
 function arrange(next){
  const before=items;items=next;status.textContent='';
  onOrder?.(items.map(item=>before.indexOf(item)),before.length);
  paint();notify();
 }
 function remove(item){if(!busy&&items.includes(item))arrange(items.filter(other=>other!==item))}
 function move(from,to){
  if(busy||from===to||!items[from]||!items[to])return;
  const next=[...items];next.splice(to,0,...next.splice(from,1));arrange(next);
 }
 function paint(){
  if(view){paintView||=view({list,input,remove,move});paintView(items,busy);return}
  list.hidden=!items.length;
  list.replaceChildren(...items.map(item=>{
   const row=make('li','attachment-file'),drop=button('삭제','secondary',()=>{
    const at=items.indexOf(item);remove(item);
    (list.querySelectorAll('button')[Math.min(at,items.length-1)]||input).focus({preventScroll:true});
   });
   drop.disabled=busy;drop.setAttribute('aria-label',item.name+' 삭제');
   row.append(make('span','attachment-file-name',item.name),drop);return row;
  }));
 }
 function set(attachment){
  source=attachment||null;
  items=attachment?[{id:'current',name:attachment.name},...(attachment.more||[]).map(({id,name})=>({id,name}))]:[];
  original=snapshot();input.value='';status.textContent='';paint();
 }
 // Files that are all stored beside the item, such as a post's slides.
 function setFiles(files){set(null);source={more:files||[]};items=source.more.map(({id,name,data})=>({id,name,...(data?{data}:{})}));original=snapshot();paint()}
 function add(files){
  // File pickers return their own order; numbered pictures follow their names.
  if(sorted)files.sort((a,b)=>a.name.localeCompare(b.name,'en',{numeric:true}));
  const problems=[],left=new Map();
  for(const file of files){
   const problem=attachmentProblem(file,types)||(items.length>=max?noun+'은 '+max+unit+'까지 첨부할 수 있어요.':'');
   if(problem){problems.push(file.name+' · '+problem);left.set(problem,(left.get(problem)||0)+1);continue}
   const item={name:file.name,file};
   if(!items.some(other=>other.file&&key(other)===key(item)))items.push(item);
  }
  // Shown beside the list only; the accepted files are still added.
  status.textContent=(view?[...left].map(([problem,count])=>problem+' ('+count+unit+' 제외)'):problems).join('\n');paint();
 }
 input.addEventListener('change',()=>{
  // Copy first: clearing the input empties its live list, and lets the same file be picked again.
  const files=Array.from(input.files||[]);input.value='';
  if(!busy&&files.length){add(files);notify()}
 });
 input.form?.addEventListener('reset',()=>set(null));
 async function send(){
  const waiting=items.filter(item=>!item.id);
  for(const [index,item] of waiting.entries()){
   status.textContent=noun+'을 올리는 중… '+(index+1)+'/'+waiting.length;
   // A finished upload keeps its id, so trying again sends only the rest.
   try{item.id=await uploadAttachmentFile(item.file)}
   catch(e){e.message=(view?items.indexOf(item)+1+'번째 사진':item.name)+' · '+e.message;throw e}
  }
  return items.map(item=>item.id);
 }
 // Every file's id in order, for work on the files before the form is saved.
 async function upload(){
  busy=true;paint();
  try{return await send()}finally{busy=false;status.textContent='';paint()}
 }
 async function collect(){
  if(!changed())return {};
  busy=true;paint();
  try{
   if(local){
    const files=[];
    for(const item of items){
     const saved=item.id==='current'?source:source?.more?.find(f=>f.id===item.id);
     files.push({id:crypto.randomUUID(),name:item.name,data:item.file?await readFileData(item.file):saved?.data});
    }
    const [first,...more]=files;
    return {attachment:first?{id:first.id,name:first.name,data:first.data,...(more.length?{more}:{})}:null};
   }
   return {attachment_files:await send()};
  }finally{busy=false;status.textContent='';paint()}
 }
 // The first file with its contents, for a preview made before the page reloads.
 async function first(){
  const item=items[0];
  return !item?null:item.file?{name:item.name,data:await readFileData(item.file)}:item.id==='current'?source:null;
 }
 const field={set,setFiles,collect,upload,first,snapshot,count:()=>items.length,names:()=>items.map(item=>item.name),ids:()=>items.map(item=>item.id)};
 attachmentFields.set(input,field);paint();return field;
}
// A new post opens its form as it is, so these lists must exist before the first edit.
for(const form of ['boardForm','dailyAdminForm','noteForm','inlineNoteForm','materialNoteForm']){
 const input=document.getElementById(form)?.elements.attachment;
 if(input)attachmentField(input);
}
