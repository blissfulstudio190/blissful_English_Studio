// Sample-only Reader. Each preview window owns its own library. No storage or provider calls.
function studioSampleReader(state){
 const {unavailable}=state,documents=new Map(),folders=new Set(),limit=30;
 let seq=0,clock=state.ts;
 const id=()=> 'sample-reader-'+(++seq);
 const copy=value=>JSON.parse(JSON.stringify(value));
 const meta=({id,name,filename,size,created,accessed,position_page,position_offset,folder,tags,favorite,pages})=>
  ({id,name,filename,size,created,accessed,position_page,position_offset,folder,tags,favorite,expires:null,
    progress:position_page||position_offset?(position_page+position_offset/Math.max(1,pages[position_page].text.length))/pages.length:null});
 const latest=()=>Array.from(documents.values()).sort((a,b)=>b.accessed-a.accessed);
 function add(name,filename,texts,folder='',edit_rich=''){
  if(documents.size>=limit)throw Error('샘플 문서함이 가득 찼어요.');
  if(folder&&!folders.has(folder))throw Error('폴더를 찾을 수 없어요.');
  const pages=texts.map((text,i)=>({text,page:i+1,source:filename.endsWith('.pdf')?'embedded':'text'}));
  const doc={id:id(),name,filename,pages,folder,tags:[],favorite:false,size:new TextEncoder().encode(texts.join('')).length,
   accessed:++clock,created:clock,position_page:0,position_offset:0,annotations:[],page_notes:[],bookmarks:[],reading_areas:{},edit_rich};
  documents.set(doc.id,doc);return doc;
 }
 // Use known page text for the simulated PDF. User files never reach the PDF service.
 const pdf=add('A Walk in the Rain','A Walk in the Rain.pdf',[
  'A Walk in the Rain\n\nI forgot my umbrella this morning. At the bus stop, a stranger took a step closer and held her umbrella over both of us.\n\nWe waited in silence until the bus came.',
  'A Little Kindness\n\nThe rain was still falling when I got off the bus. This time I noticed someone standing alone.\n\nWhat small kindness do you remember today?'
 ]);
 add('A Letter of Joy','A Letter of Joy.txt',['Paul was in chains when he wrote this letter. Yet the feeling that comes through is joy.\n\nIf you wrote a letter about today, what feeling would come through?']);
 state.readerOverview=info=>{
  const docs=latest(),last=docs[0],started=docs.find(d=>d.position_page||d.position_offset);
  if(started)(info.continue_learning||={}).document={id:started.id,name:started.name};
  info.latest_document=last?{name:last.name,position_page:last.position_page}:null;
  info.expiring_count=0;
  return info;
 };
 state.readerSearch=term=>latest().filter(doc=>[doc.name,...doc.tags,...doc.pages.map(p=>p.text)].join(' ').toLowerCase().includes(term.toLowerCase()))
  .slice(0,8).map(doc=>({kind:'document',id:doc.id,title:doc.name,detail:doc.pages[0].text.slice(0,100)}));
 function find(key){
  const doc=documents.get(key);
  if(!doc)throw Error('샘플 문서를 찾을 수 없어요.');
  return doc;
 }
 function source(doc,n){
  const page=doc.pages.find(p=>p.page===n);
  if(!page)throw Error('페이지를 찾을 수 없어요.');
  return page.text;
 }
 function upload({name,title,data,folder}){
  if(!/\.txt$/i.test(name))throw Error('샘플에서는 TXT를 열 수 있어요. PDF 도구는 문서함의 A Walk in the Rain에서 사용해 주세요.');
  const bytes=Uint8Array.from(atob(data),ch=>ch.charCodeAt(0));
  const text=new TextDecoder().decode(bytes);
  if(!text.trim()||bytes.length>2097152)throw Error('내용이 있는 2MB 이하 TXT 파일을 선택해 주세요.');
  const existing=latest().find(d=>/\.txt$/i.test(d.filename)&&d.pages[0].text===text);
  if(existing){existing.accessed=++clock;return existing}
  return add(title||name,name,[text],folder);
 }
 function folderChange({action,folder,name}){
  if(action!=='create_folder'&&!folders.has(folder))throw Error('폴더를 찾을 수 없어요.');
  const target=action==='create_folder'?folder:action==='rename_folder'?name:'';
  if(action!=='delete_folder'){
   if(!target?.trim()||folders.has(target))throw Error('새 폴더 이름을 입력해 주세요.');
   folders.add(target);
  }
  if(action!=='create_folder'){
   folders.delete(folder);
   for(const doc of documents.values())if(doc.folder===folder)doc.folder=target;
  }
  return {ok:true};
 }
 function edit(doc,x){
  const {action}=x;
  const group=action==='restore_edit'?x.group:action.endsWith('page_note')?'page_notes':'annotations';
  if(!['page_notes','annotations'].includes(group)||(group==='page_notes'&&doc!==pdf))return unavailable();
  const old=new Map(doc[group].map(v=>[v.id,v])),next=new Map(old);
  function replace(key,patch){
   if(!next.has(key))throw Error('해당 주석을 찾을 수 없어요.');
   next.set(key,{...next.get(key),...patch});
  }
  switch(action){
   case 'annotate':case 'annotate_ranges':{
    const ranges=action==='annotate'?[x]:x.ranges;
    for(const {page,start,end} of ranges){
     const text=source(doc,page);
     if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>text.length||!text.slice(start,end).trim())throw Error('본문을 선택해 주세요.');
     const existing=Array.from(next.values()).find(a=>a.page===page&&a.start===start&&a.end===end);
     const color=x.color||'yellow';
     if(existing&&x.note===undefined){replace(existing.id,{color});continue}
     const key=id();
     next.set(key,{id:key,page,start,end,quote:text.slice(start,end),color,note:x.note||'',note_color:x.note_color||'black'});
    }
    break;
   }
   case 'edit_annotation':replace(x.annotation_id,{note:x.note,note_color:x.note_color||'black'});break;
   case 'delete_annotation':next.delete(x.annotation_id);break;
   case 'page_note':{
    source(doc,x.page);
    const key=x.note_id||id(),item={id:key};
    for(const field of ['page','kind','x','y','width','height','text','font_family','font_size','font_color']){
     if(x[field]!==undefined)item[field]=x[field];
    }
    next.set(key,item);break;
   }
   case 'delete_page_note':next.delete(x.note_id);break;
   case 'restore_edit':
    for(const {before,after} of x.changes){
     const key=(before||after).id;
     if(JSON.stringify(next.get(key)||null)!==JSON.stringify(before))throw Error('주석이 바뀌었어요. 문서를 다시 열어 주세요.');
     if(after)next.set(key,copy(after));else next.delete(key);
    }
    break;
   default:return unavailable();
  }
  const changes=[];
  for(const key of new Set([...old.keys(),...next.keys()])){
   const before=old.get(key)||null,after=next.get(key)||null;
   if(before!==after)changes.push({before,after});
  }
  doc[group]=Array.from(next.values());
  return {group,changes,[group]:doc[group]};
 }
 function library(x){
  if(['create_folder','rename_folder','delete_folder'].includes(x.action))return folderChange(x);
  if(x.action==='move_documents'){
   for(const {folder} of x.items)if(folder&&!folders.has(folder)){
    if(!x.create_folder)throw Error('폴더를 찾을 수 없어요.');
    folders.add(folder);
   }
   for(const item of x.items)find(item.id).folder=item.folder;
   return {ok:true};
  }
  const doc=find(x.id);
  switch(x.action){
   case 'open':doc.accessed=++clock;return doc;
   case 'download':return doc;
   case 'position':
    doc.position_page=x.page;doc.position_offset=x.offset;doc.accessed=++clock;break;
   case 'rename':doc.name=x.name;break;
   case 'edit_text':{
    if(!/\.txt$/i.test(doc.filename))throw Error('수정할 수 있는 글을 찾을 수 없어요.');
    if(!x.text?.trim())throw Error('본문을 입력해 주세요.');
    const kept=[];
    for(const mark of doc.annotations){
     const start=x.text.indexOf(mark.quote);
     if(start>=0)kept.push({...mark,start,end:start+mark.quote.length});
    }
    if(kept.length<doc.annotations.length&&!x.drop_marks)return {ok:false,lost:doc.annotations.length-kept.length};
    doc.annotations=kept;doc.pages[0].text=x.text;doc.size=new TextEncoder().encode(x.text).length;
    doc.bookmarks=doc.bookmarks.map(b=>({...b,offset:Math.min(b.offset,x.text.length)}));
    doc.position_page=0;doc.position_offset=Math.min(doc.position_offset,x.text.length);doc.accessed=++clock;break;
   }
   case 'favorite':doc.favorite=x.favorite;break;
   case 'organize':
    if(x.folder&&!folders.has(x.folder)){
     if(x.require_existing_folder)throw Error('폴더를 찾을 수 없어요.');
     folders.add(x.folder);
    }
    doc.folder=x.folder;doc.tags=Array.from(new Set(x.tags||[]));break;
   case 'delete':documents.delete(x.id);break;
   case 'bookmark':{
    const {page,offset}=x;
    const text=source(doc,page);
    if(!doc.bookmarks.some(b=>b.page===page&&b.offset===offset)){
     doc.bookmarks.push({id:id(),page,offset,title:text.slice(offset).trim().slice(0,100)||'페이지 '+page});
     doc.bookmarks.sort((a,b)=>a.page-b.page||a.offset-b.offset);
    }
    return {bookmarks:doc.bookmarks};
   }
   case 'delete_bookmark':
    doc.bookmarks=doc.bookmarks.filter(b=>b.id!==x.bookmark_id);
    return {bookmarks:doc.bookmarks};
   case 'reading_area':
    if(doc!==pdf)return unavailable();
    source(doc,x.page);
    if(x.scope==='all')doc.reading_areas={all:copy(x.area)};
    else doc.reading_areas[x.page]=copy(x.area);
    return {reading_areas:doc.reading_areas};
   case 'save_edit':{
    if(!x.text?.trim())throw Error('본문을 입력해 주세요.');
    const edited=add(doc.name+' · 편집본','Sample.docx',[x.text],doc.folder,x.rich);
    edited.tags=doc.tags.slice();return {id:edited.id};
   }
   default:return edit(doc,x);
  }
  return {ok:true};
 }
 function request(key,q,x,write){
  if(key==='student/reader/usage'&&!write)return {voice_enabled:false,document_enabled:true,introductory_unlimited:true,document_remaining:limit};
  if(key==='studio/tts'&&!write)return {enabled:false};
  if(key==='studio/pronunciation'){
   if(!write)return {enabled:true,sample:true};
   const word=String(x.reference||'').match(/[a-zA-Z]{4,}/)?.[0]||'practice';
   return {sample:true,metrics:{accuracy:88,fluency:82,completeness:96},words:[{word,issue:'Mispronunciation'}],
    tips:['샘플 피드백입니다. 실제 음성을 분석하지 않았어요.',word+' — 강세를 살려 천천히 읽어 보세요.']};
  }
  if(key==='student/reader/document'&&write)return copy(upload(x));
  if(key==='reader/library')return write?copy(library(x)):copy({items:latest().map(meta),folders:Array.from(folders),limit,expiring:[]});
  const match=/^reader\/library\/([^/]+)\/(thumbnail|layout|outline)$/.exec(key);
  if(!match||write)return undefined;
  const doc=find(match[1]);
  if(match[2]==='thumbnail')return {text:doc.pages[0].text.slice(0,140)};
  if(match[2]==='outline')return {items:doc.pages.map(({page,text})=>({page,title:text.split('\n')[0],level:0}))};
  const text=source(doc,Number(q.get('page')));
  if(doc!==pdf)return {blocks:text.split('\n').map(line=>({kind:'paragraph',text:line}))};
  return samplePage(text);
 }
 // Reuse the production PDF overlay, selection, note and zoom code against local word coordinates.
 function samplePage(text){
  const canvas=document.createElement('canvas'),width=canvas.width=720,height=canvas.height=880;
  const ctx=canvas.getContext('2d'),words=[];
  ctx.fillStyle='#fffefa';ctx.fillRect(0,0,width,height);
  ctx.fillStyle='#526d60';ctx.font='18px sans-serif';ctx.fillText('BLISSFUL ENGLISH STUDIO   /   SAMPLE',56,68);
  let y=148;
  for(const [i,line] of text.split('\n').entries()){
   ctx.font=i?'25px Georgia, serif':'36px Georgia, serif';ctx.fillStyle='#293a34';
   let x=56;
   for(const part of line.match(/\S+/g)||[]){
    const w=ctx.measureText(part).width;
    if(x+w>width-56){x=56;y+=42}
    ctx.fillText(part,x,y);
    words.push({text:part,x:x/width,y:(y-(i?24:34))/height,w:w/width,h:(i?30:40)/height});
    x+=w+ctx.measureText(' ').width;
   }
   y+=42;
  }
  return {width,height,image:canvas.toDataURL('image/jpeg').split(',')[1],words};
 }
 return request;
}
