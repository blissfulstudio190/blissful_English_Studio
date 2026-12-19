/* Private student diary: reuse the existing speech, recording and feedback tools. */
(function(){
 const journalTitles=Object.freeze({diary:'Counting My Blessings',archive:'7 Days of Beatitudes',community:'Favbread'});
 const entry=document.createElement('button');
 entry.type='button';entry.className='secondary compact-action hidden';entry.hidden=true;entry.textContent='My Journal';
 const reader=document.getElementById('studentReaderOpen');
 if(!reader)return;
 const journeyTab=document.getElementById('journeyTab'),lessonTabs=document.getElementById('myLessonTabs');
 if(journeyTab&&lessonTabs){
  entry.id='todayBlessingOpen';entry.className='hidden';entry.setAttribute('aria-controls','studentJournalPage');
  const art=document.createElementNS('http://www.w3.org/2000/svg','svg');art.setAttribute('viewBox','0 0 24 24');art.setAttribute('aria-hidden','true');art.setAttribute('fill','none');art.setAttribute('stroke','currentColor');art.setAttribute('stroke-width','1.6');art.setAttribute('stroke-linecap','round');art.setAttribute('stroke-linejoin','round');
  const sprout=document.createElementNS('http://www.w3.org/2000/svg','path');sprout.setAttribute('d','M12 21V11M12 14C5 14 3 10 3 5c6 0 9 3 9 9Zm0-3c0-5 3-8 9-8 0 5-3 8-9 8Z');art.append(sprout);
  const label=document.createElement('span');label.textContent='My Journal';entry.replaceChildren(art,label);
  journeyTab.after(entry);
 }else reader.after(entry);
 const canParticipate=id=>id==='teacher'||id.startsWith('student:');
 const isTeacher=()=>qaIdentity()==='teacher';
 const eligible=()=>!local&&canParticipate(qaIdentity())&&!student?.guest_trial&&!config.review;
 const visibilityLabels=Object.freeze({private:'나만 보기',member_only:'회원만 공개',public:'전체 공개'});
 // Older direct shares retain their real audience until the owner changes it.
 const visibilityLabel=value=>value==='teacher_only'?'기존 개별 공유':visibilityLabels[value]||visibilityLabels.private;
 const returnLabel=()=>isTeacher()?'Teacher calendar로 돌아가기':'My Learning으로 돌아가기';
 const teacherEntry=document.getElementById('teacherJournalNav');if(teacherEntry)teacherEntry.onclick=()=>{if(isTeacher()&&eligible())view('studentJournalPage')};
 // Version the notice and isolate consent by the signed-in account.
 const JOURNAL_MAX_CHARS=2000;
 const dialog=document.createElement('section');dialog.id='studentJournalPage';dialog.className='hidden';dialog.setAttribute('aria-label','일기');
 (document.querySelector('main.wrap')||reader.closest('section')?.parentElement||document.body).append(dialog);
 let epoch=0,identity='',items=[],today='',aiAvailable=false,dirty=false,cancelAutosave=()=>{},leaveEditor=null,practiceHeaderObserver=null;
 // In-memory, account-scoped caret metadata only; no draft content or new storage.
 let cursorOwner='',journalCursors=new Map(),rememberCursor=()=>{};
 const entryKey=item=>item.entry_id||item.day;
 const journalOrder=(a,b)=>b.day.localeCompare(a.day)||String(b.updated||'').localeCompare(String(a.updated||''))||entryKey(b).localeCompare(entryKey(a));
 const newEntryKey=day=>day+'~'+Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 function newJournal(day=today){editor(day,newEntryKey(day))}
 function rememberEntry(row){items=items.filter(x=>entryKey(x)!==entryKey(row));items.push(row)}
 const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el};
 const b=(text,fn,cls='secondary')=>{const el=node('button',text,cls);el.type='button';el.onclick=fn;return el};
 function stop(){rememberCursor();rememberCursor=()=>{};window.CSS?.highlights?.delete('journal-correction');practiceHeaderObserver?.disconnect();practiceHeaderObserver=null;dialog.onkeydown=null;dialog.classList.remove('writing-focus','practice-focus','journal-menu-open');cancelAutosave();cancelAutosave=()=>{};leaveEditor=null;if(typeof disposeInlineStudy==='function')disposeInlineStudy(dialog);window.speechSynthesis?.cancel();for(const audio of dialog.querySelectorAll('audio')){audio.pause();audio.removeAttribute('src');audio.load()}}
 function clear(){epoch++;stop();dialog.replaceChildren();items=[];aiAvailable=false;dirty=false}
 function activePage(){return currentStudioView==='studentJournalPage'&&!dialog.classList.contains('hidden')}
 function current(e){return e===epoch&&activePage()&&eligible()&&identity===qaIdentity()}
 async function call(data){return studioJsonRequest('student/diary',data,undefined,{noStore:true,failureMessage:'일기를 불러오지 못했습니다.'})}
 function sync(){const valid=eligible();if(cursorOwner&&cursorOwner!==qaIdentity()){journalCursors.clear();cursorOwner=''}entry.hidden=!valid||isTeacher();entry.classList.toggle('hidden',!valid||isTeacher());if(journeyTab&&lessonTabs)lessonTabs.classList.toggle('has-blessing-shortcut',valid&&!isTeacher());if(identity&&(!valid||identity!==qaIdentity()||!activePage())){clear();identity='';dialog.classList.add('hidden')}}
 const observer=new MutationObserver(sync);observer.observe(reader,{attributes:true,attributeFilter:['hidden','class']});
 const learning=document.getElementById('myLessons');if(learning)observer.observe(learning,{attributes:true,attributeFilter:['class','hidden']});
 function closePage(){view(isTeacher()?'teacher':'myLessons')}
 let leaving=false,allowLeave=false;
 function beforeLeave(next,cancel){
  if(allowLeave||!identity||!eligible()||identity!==qaIdentity()||!leaveEditor)return false;
  if(leaving)return true;
  leaving=true;
  Promise.resolve(leaveEditor(()=>{allowLeave=true;try{next()}finally{allowLeave=false}})).then(ok=>{if(!ok)cancel?.()}).catch(()=>cancel?.()).finally(()=>{leaving=false});
  return true;
 }
 window.addEventListener('beforeunload',e=>{if(dirty&&activePage()){e.preventDefault();e.returnValue=''}});
 async function openPage(pane='diary'){if(!eligible()||!activePage()||identity===qaIdentity())return;clear();identity=qaIdentity();if(cursorOwner!==identity){journalCursors.clear();cursorOwner=identity}const e=epoch;dialog.append(node('p','불러오는 중…'));try{const data=await call();if(!current(e))return;items=data.items;today=data.today;aiAvailable=data.ai_enabled===true;if(typeof pane==='string'&&(pane.startsWith('entry:')||pane.startsWith('community-entry:')||pane.startsWith('resume-entry:'))){const fromCommunity=pane.startsWith('community-entry:'),key=pane.slice(pane.indexOf(':')+1);const found=items.find(r=>entryKey(r)===key);if(found)editor(found.day,entryKey(found),fromCommunity,pane.startsWith('resume-entry:'));else journal()}else if(pane==='archive')journal();else if(pane==='new')newJournal();else if(pane==='resume'){const recent=items.slice().sort((a,b)=>String(b.updated||b.day).localeCompare(String(a.updated||a.day)))[0];editor(recent?.day||today,recent?entryKey(recent):undefined)}else editor(today)}catch(err){if(current(e)){dialog.replaceChildren(node('p',err.message),b('다시 시도',()=>{identity='';openPage(pane)}),b(returnLabel(),closePage))}}}
 window.studentJournal={open:openPage,sync,beforeLeave,close(){clear();identity='';dialog.classList.add('hidden')}};
 entry.onclick=()=>{if(eligible())view('studentJournalPage')};
 function appendPicture(parent,src,alt='첨부 사진'){
  if(!src)return;const img=node('img');img.src=src;img.alt=alt;img.loading='lazy';img.style.cssText='display:block;max-width:100%;max-height:520px;object-fit:contain;border-radius:8px;margin:10px auto';parent.append(img);
 }
 function renderIllustrated(parent,text,src,position,alt){
  parent.replaceChildren();const lines=String(text||'').split('\n');const index=position>=0?Math.min(position,lines.length):lines.length;
  const part=lines=>{const t=lines.join('\n');if(t){const p=node('p',t);p.style.whiteSpace='pre-wrap';parent.append(p)}};
  if(!src){part(lines);return}part(lines.slice(0,index));appendPicture(parent,src,alt);part(lines.slice(index));
 }
 // The public preview and the feed use the same text, photo and card renderer.
 function renderSharedEntry(parent,item){
  const text=String(item.corrected||'');
  const reading=node('div','','journal-shared-text');
  renderIllustrated(reading,text,item.image_url,item.image_position,'일기 사진');
  // Compact excess blank lines only after the original photo position is resolved.
  const compact=value=>value.replace(/\n{3,}/g,'\n\n');
  for(const part of reading.querySelectorAll('p'))part.textContent=compact(part.textContent);
  parent.append(reading);
  if(!item.card_design)return;
  const image=reading.querySelector('img');
  const cardHost=node('details','','journal-card-disclosure');
  cardHost.append(node('summary','카드 디자인 보기'));parent.append(cardHost);
  let rendered=false;
  function showCard(){
   if(rendered||!parent.contains(reading)||!cardHost.open)return;
   if(image&&!image.complete)return;
   rendered=true;
   const canvas=node('canvas'),pager=node('div','','journal-card-pager'),count=node('span');
   canvas.setAttribute('role','img');count.setAttribute('aria-live','polite');
   let page=0;
   const previous=b('이전 카드',()=>paint(page-1)),next=b('다음 카드',()=>paint(page+1));
   const projection={text:compact(text),title:item.topic_title,day:item.day,style:item.card_design,image:image?.naturalWidth?image:null};
   function paint(index){
    const pages=drawJournalCard(canvas,projection,index,0.75);
    page=index;
    count.textContent=(page+1)+' / '+pages;
    previous.disabled=page===0;next.disabled=page===pages-1;pager.hidden=pages===1;
   }
   paint(0);
   pager.append(previous,count,next);
   const card=node('div','','journal-shared-card');card.append(canvas,pager);
   cardHost.append(card);
  }
  cardHost.addEventListener('toggle',showCard);
  if(image&&!image.complete){image.addEventListener('load',showCard,{once:true});image.addEventListener('error',showCard,{once:true})}
 }
 function pictureField(input,initial,initialPosition,onChange,active){
  const root=node('div','','diary-illustrated-editor'),toolbar=node('div','','board-actions'),file=node('input'),preview=node('div'),tail=node('textarea'),message=node('p','','tiny');
  tail.rows=3;tail.maxLength=input.maxLength;tail.setAttribute('aria-label','사진 아래 글');tail.placeholder='이어서 글을 써 보세요…';tail.hidden=true;
  file.type='file';file.accept='image/jpeg,image/png,image/webp';file.hidden=true;
  let value,source='',generation=0,anchor=0,disabled=false;
  const choose=b('사진 삽입',()=>{anchor=input.selectionStart??input.value.length;file.click()});
  const remove=b('사진 삭제',()=>{generation++;input.value=text();tail.value='';value='';source='';file.value='';message.textContent='';paint();onChange()});
  function text(){return source?[input.value,tail.value].filter(t=>t.length).join('\n'):input.value}
  function position(){return source?(input.value?input.value.split('\n').length:0):-1}
  function paint(){preview.replaceChildren();appendPicture(preview,source);preview.hidden=!source;tail.hidden=!source;remove.hidden=!source;choose.textContent=source?'사진 교체':'사진 삽입'}
  function reset(src,pos){generation++;value=undefined;source=src||'';tail.value='';file.value='';message.textContent='';if(source){const lines=input.value.split('\n'),i=pos>=0?Math.min(pos,lines.length):lines.length;input.value=lines.slice(0,i).join('\n');tail.value=lines.slice(i).join('\n')}paint()}
  file.onchange=()=>{const f=file.files?.[0];file.value='';if(!f)return;const token=++generation;if(f.size>2*1024*1024||!['image/jpeg','image/png','image/webp'].includes(f.type)){message.textContent='JPG, PNG, WebP 사진을 2MB 이하로 첨부해 주세요.';return}const reader=new FileReader();reader.onload=()=>{if(token!==generation||!active()||disabled)return;if(!source){const whole=input.value;input.value=whole.slice(0,anchor).replace(/\n$/,'');tail.value=whole.slice(anchor).replace(/^\n/,'')}source=String(reader.result);value=source.split(',')[1];message.textContent='';paint();onChange();tail.focus()};reader.onerror=()=>{if(active())message.textContent='사진을 읽지 못했어요.'};reader.readAsDataURL(f)};
  tail.oninput=()=>onChange();toolbar.append(choose,remove,file);root.append(input,preview,tail,toolbar,message);reset(initial,initialPosition);
  return {root,get value(){return value},get position(){return position()},get text(){return text()},get hasImage(){return !!source},acknowledge(sent){if(value===sent)value=undefined},reset,disable(flag){disabled=flag;file.disabled=choose.disabled=remove.disabled=tail.disabled=flag;if(flag)generation++}};
 }
 function diaryRichPicture(input,row,onChange,active){
  const root=node('div','','diary-illustrated-editor diary-rich-wrap'),bar=node('div','','diary-rich-toolbar'),file=node('input'),preview=node('div'),message=node('p','','tiny');
  const front=node('div','','diary-rich-editor'),tail=node('div','','diary-rich-editor diary-rich-tail');
  for(const [ed,label] of [[front,'영어 일기'],[tail,'사진 아래 글']]){ed.contentEditable='true';ed.spellcheck=true;ed.lang='en';ed.setAttribute('role','textbox');ed.setAttribute('aria-multiline','true');ed.setAttribute('aria-label',label);}
  input.hidden=true;input.removeAttribute('aria-label');file.type='file';file.accept='image/jpeg,image/png,image/webp';file.hidden=true;
  let source=row?.image_url||'',value,generation=0,disabled=false;const selection=richSelection([front,tail],()=>!disabled&&active());
  const safe=html=>sanitizedRichHtml(html,false);
  function load(ed,html,plain){if(typeof html==='string'){ed.innerHTML=safe(html)}else ed.textContent=plain||'';}
  // Keep both rich fragments for legacy inline photos. New photos precede the entire entry.
  const lines=String(row?.original||'').split('\n');
  const atTop=source&&row.image_position===0&&!row.rich?.[0];
  let legacy=!!source&&!atTop;
  const split=legacy&&row.image_position>=0?row.image_position:lines.length;
  load(front,row?.rich?.[atTop?1:0],lines.slice(0,split).join('\n'));
  if(legacy)load(tail,row.rich?.[1],lines.slice(split).join('\n'));
  function plain(ed){return ed.innerText.replace(/\r/g,'').replace(/\u00a0/g,' ')}
  function text(){return source?[plain(front),plain(tail)].filter(t=>t.length).join('\n'):plain(front)}
  function format(){return source&&!legacy?['',safe(front.innerHTML)]:[safe(front.innerHTML),legacy?safe(tail.innerHTML):'']}
  let acknowledged=JSON.stringify(format());
  const saveSelection=selection.save;
  function sync(){input.value=text();onChange()}
  function command(cmd,val){if(!selection.restore())return;document.execCommand(cmd,false,val);saveSelection();sync()}
  for(const ed of [front,tail]){
   for(const event of ['focus','keyup','mouseup','touchend','blur'])ed.addEventListener(event,()=>{selection.select(ed);saveSelection()});
   ed.addEventListener('input',()=>{selection.select(ed);saveSelection();sync()});
   ed.addEventListener('paste',e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'));sync()});
   ed.addEventListener('drop',e=>e.preventDefault());
  }
  function tool(label,aria,fn){const btn=b(label,fn);btn.title=aria;btn.setAttribute('aria-label',aria);btn.onmousedown=e=>{saveSelection();e.preventDefault()};bar.append(btn);return btn}
  const fontGroup=node('div','','study-tool-group');bar.append(fontGroup);const font=node('select');font.setAttribute('aria-label','글꼴');font.title='글꼴';for(const name of richFonts.slice(0,7))font.add(new Option(name,name));font.value='Georgia';font.onmousedown=saveSelection;font.onchange=()=>command('fontName',font.value);fontGroup.append(font);
  const size=node('select');size.setAttribute('aria-label','글자 크기');size.title='글자 크기';size.add(new Option('기본 22px','default'));size.options[0].disabled=true;richSizes.forEach((n,i)=>size.add(new Option(n+'px',String(i+1))));size.value='default';size.onmousedown=saveSelection;size.onchange=()=>{if(size.value!=='default')command('fontSize',size.value)};fontGroup.append(size);
  const formatGroup=node('div','','study-tool-group');bar.append(formatGroup);
  formatGroup.append(tool('B','굵게',()=>command('bold')),tool('I','기울임',()=>command('italic')),tool('U','밑줄',()=>command('underline')));
  const [boldButton,italicButton,underlineButton]=formatGroup.children;boldButton.style.fontWeight='bold';italicButton.style.fontStyle='italic';underlineButton.style.textDecoration='underline';
  for(const [label,cmd,initial] of [['글자색','foreColor','#332b3e'],['형광펜','hiliteColor','#fff1a8']]){
   const wrap=node('label','','diary-color-tool'),color=node('input');wrap.title=label;color.type='color';color.value=initial;color.setAttribute('aria-label',label);color.onmousedown=saveSelection;color.onchange=()=>command(cmd,color.value);
   const apply=tool(cmd==='foreColor'?'A':'▰',label+' 적용',()=>command(cmd,color.value));wrap.append(apply,color);bar.append(wrap);
  }
  const undoGroup=node('div','','study-tool-group diary-undo-group');undoGroup.append(tool('↶','실행 취소',()=>command('undo')),tool('↷','다시 실행',()=>command('redo')));bar.append(undoGroup);
  const choose=b('사진 추가',()=>file.click()),media=node('div','','journal-photo');
  const gallery=node('div','','journal-photo-gallery'),thumbs=node('div','','journal-photo-thumbnails'),galleryHead=node('div','','journal-photo-gallery-heading');
  galleryHead.append(node('span','첨부할 사진 선택'),b('닫기',()=>{gallery.hidden=true;thumbs.replaceChildren();paint()}));
  gallery.append(galleryHead,thumbs);gallery.hidden=true;file.multiple=true;
  function attachPhoto(src){combine();source=src;value=src.split(',')[1];message.textContent='';gallery.hidden=true;thumbs.replaceChildren();paint();sync()}
  function readPhoto(f){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=reject;reader.readAsDataURL(f)})}

  function combine(){
   if(legacy&&plain(tail)){
    if(plain(front))front.append(node('br'));
    front.append(...tail.childNodes);
   }
   legacy=false;tail.replaceChildren();
  }
  const remove=b('사진 삭제',()=>{generation++;combine();source='';value='';gallery.hidden=true;thumbs.replaceChildren();paint();sync()});
  preview.className='journal-photo-preview';media.append(gallery,preview);
  function paint(){
   preview.replaceChildren();appendPicture(preview,source);preview.append(remove);
   media.hidden=!source&&gallery.hidden;preview.hidden=remove.hidden=!source;tail.hidden=!legacy;
   journalMediaLabel(choose,'photo',source?'사진 교체':'사진 추가');
  }
  file.onchange=async()=>{
   const files=Array.from(file.files||[]);file.value='';if(!files.length)return;
   const token=++generation,valid=files.filter(f=>f.size<=2*1024*1024&&['image/jpeg','image/png','image/webp'].includes(f.type)).slice(0,8);
   if(!valid.length){message.textContent='JPG, PNG, WebP 사진을 2MB 이하로 첨부해 주세요.';return}
   try{
    const results=await Promise.allSettled(valid.map(readPhoto));
    if(token!==generation||!active()||disabled)return;
    const images=results.flatMap((r,i)=>r.status==='fulfilled'?[{src:r.value,name:valid[i].name}]:[]);
    if(!images.length){message.textContent='사진을 읽지 못했어요.';return}
    if(files.length===1){attachPhoto(images[0].src);return}
    thumbs.replaceChildren();
    images.forEach(({src,name},i)=>{const button=b('',()=>attachPhoto(src),'secondary journal-photo-thumbnail');button.setAttribute('aria-label','사진 '+(i+1)+' 선택: '+name);appendPicture(button,src);thumbs.append(button)});
    gallery.hidden=false;paint();if(images.length!==files.length)message.textContent='첨부 가능한 사진만 표시합니다 (최대 8장 미리보기).';
   }catch{if(active()&&token===generation)message.textContent='사진을 읽지 못했어요.'}
  };
  const formatting=node('details','','journal-format');
  formatting.append(node('summary','Aa  글자 서식'),bar);
  const heading=node('div','','diary-writing-heading');
  heading.append(node('h3','Writing'),formatting);
  root.append(front,tail,file,input);studyEditingDisclosure(formatting);formatting.querySelector('summary').textContent='편집';paint();
  return {root,heading,formatting,media,choose,message,get image(){return preview.querySelector('img')},get readingRoots(){return [front,tail]},bookmark:()=>selection.bookmark?.(),restoreBookmark:mark=>{if(!selection.restoreBookmark?.(mark))return false;return selection.restore()},get value(){return value},get position(){return source?(legacy?row.image_position:0):-1},get text(){return text()},get rich(){return format()},get formatDirty(){return JSON.stringify(format())!==acknowledged},get hasImage(){return !!source},acknowledge(sent,rich){if(value===sent)value=undefined;if(rich)acknowledged=JSON.stringify(rich)},disable(flag){disabled=flag;for(const ed of [front,tail])ed.contentEditable=String(!flag);for(const el of [...bar.querySelectorAll('button,input,select'),...gallery.querySelectorAll('button')])el.disabled=flag;choose.disabled=remove.disabled=file.disabled=flag;if(flag)generation++}};
 }
 function blessingTabs(active,leave){
  const tabs=node('nav','','blessing-subnav');tabs.setAttribute('aria-label','일기 메뉴');
  const diary=b(journalTitles.diary,()=>leave(()=>active==='community'?view('studentJournalPage',false,{journalPane:'diary'}):editor(today)));
  const archive=b(journalTitles.archive,()=>leave(()=>active==='community'?view('studentJournalPage',false,{journalPane:'archive'}):journal()));archive.append(node('span','일기 모음','blessing-archive-label'));archive.setAttribute('aria-label',journalTitles.archive+' 일기 모음');
  const community=b(journalTitles.community,()=>{if(active!=='community')leave(()=>view('sevenBeatitudes',false,{blessingFromLearning:true}))});community.append(node('span','공개 게시판','blessing-archive-label'));community.setAttribute('aria-label',journalTitles.community+' 공개 게시판');
  for(const [key,button,icon] of [['diary',diary,'edit'],['archive',archive,'book'],['community',community,'message']]){button.dataset.actionIcon=icon;button.setAttribute('aria-current',key===active?'page':'false');tabs.append(button)}
  return tabs;
 }
 function journalMenu(){
  const menu=b('',()=>paint(dialog.classList.toggle('journal-menu-open')),'secondary journal-menu');
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.8');svg.setAttribute('stroke-linecap','round');svg.append(path);menu.append(svg);
  function paint(open){const label=open?'메뉴 닫기':'메뉴';menu.setAttribute('aria-label',label);menu.title=label;menu.setAttribute('aria-expanded',String(open));path.setAttribute('d',open?'M6 6l12 12M18 6L6 18':'M4 6h16M4 12h16M4 18h16')}
  paint(false);
  return menu;
 }
 function journalBackButton(action=closePage){
  const back=b('돌아가기',action,'secondary journal-back-button');
  back.setAttribute('aria-label',returnLabel());back.title=returnLabel();
  back.replaceChildren();
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.8');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');
  const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d','M19 12H5m7-7-7 7 7 7');svg.append(path);back.append(svg);
  return back;
 }
 function journal(){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  const heading=node('div','','journal-heading journal-archive-heading');heading.append(node('h2',journalTitles.archive));const headingActions=node('div','','journal-heading-actions');headingActions.append(b('새 일기',()=>newJournal()),journalBackButton());heading.append(headingActions);dialog.append(blessingTabs('archive',next=>next()),heading);
  const menu=journalMenu();
  headingActions.append(menu);
  const month=node('select');month.setAttribute('aria-label','일기 작성 연월');const all=node('option','전체 기간');all.value='';month.append(all);
  for(const m of [...new Set(items.map(x=>x.day.slice(0,7)))].sort().reverse()){const o=node('option',new Intl.DateTimeFormat('ko-KR',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(m+'-01T00:00:00Z')));o.value=m;month.append(o)}
  const list=node('div','','journal-list'),pager=node('div','','board-actions');month.classList.add('journal-month-filter');headingActions.prepend(month);const search=node('input'),bottomSearch=node('input'),bottomBar=node('div','','journal-bottom-bar');
  function configureSearch(field,label){field.type='search';field.className='journal-search';field.placeholder='내용, 주제, 기분, 날짜 검색';field.setAttribute('aria-label',label);field.autocomplete='off';field.maxLength=200;field.hidden=true}
  configureSearch(search,'일기 검색 (상단)');configureSearch(bottomSearch,'일기 검색 (하단)');
  function searchToggle(field){const button=b('',()=>{field.hidden=!field.hidden;button.setAttribute('aria-expanded',String(!field.hidden));if(!field.hidden)field.focus()});button.classList.add('journal-search-toggle');button.setAttribute('aria-label','일기 검색');button.setAttribute('aria-expanded','false');button.title='일기 검색';const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.8');const circle=document.createElementNS(svg.namespaceURI,'circle');circle.setAttribute('cx','10.5');circle.setAttribute('cy','10.5');circle.setAttribute('r','6.5');const line=document.createElementNS(svg.namespaceURI,'path');line.setAttribute('d','M15.5 15.5L21 21');svg.append(circle,line);button.append(svg);return button}
  search.hidden=false;bottomBar.append(searchToggle(bottomSearch));dialog.append(search,list,pager,bottomBar,bottomSearch);let page=0;
  const modes=node('div','','journal-switch'),summary=node('div'),calendar=node('div');
  let mode='list',dayFilter='';
  for(const [id,name] of [['list','목록'],['gallery','갤러리'],['calendar','달력']]){
   const button=b(name,()=>{
    mode=id;page=0;dayFilter='';
    if(mode==='calendar'&&!month.value)month.value=month.options[1]?.value||'';
    paint();
   });
   button.dataset.mode=id;modes.append(button);
  }
  list.before(modes,summary,calendar);
  function paint(){
   for(const el of modes.children)el.setAttribute('aria-pressed',String(el.dataset.mode===mode));
   const selected=month.value||today.slice(0,7);
   summary.replaceChildren(journalSummary(node,items,selected));
   const memories=items.filter(x=>x.day<today&&x.day.slice(5)===today.slice(5)).sort(journalOrder);
   if(memories.length){
    const past=node('details');past.append(node('summary','지난 오늘 · '+memories.length+'편'));
    for(const item of memories)past.append(b(item.day+' · '+(item.topic_title||item.original.slice(0,45)),()=>editor(item.day,entryKey(item))));
    summary.append(past);
   }
   list.classList.toggle('journal-gallery',mode==='gallery');
   list.replaceChildren();pager.replaceChildren();calendar.replaceChildren();
   const terms=search.value.normalize('NFKC').toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
   const matches=items.filter(x=>{
    if(month.value&&!x.day.startsWith(month.value))return false;
    const content=[x.day,x.topic_title,x.custom_title,x.original,x.corrected,x.design?.mood,journalMoods[x.design?.mood]]
     .filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase();
    return terms.every(term=>content.includes(term));
   }).sort(journalOrder);
   if(mode==='calendar'){
    calendar.append(journalCalendar(node,b,matches,selected,day=>{dayFilter=day;page=0;paint()}));
    if(dayFilter)calendar.append(b(dayFilter+' ×',()=>{dayFilter='';page=0;paint()}));
   }
   const filtered=matches.filter(x=>!dayFilter||x.day===dayFilter);
   if(!filtered.length){list.append(node('p',terms.length?'검색 결과가 없어요.':month.value?'선택한 월에 저장된 일기가 없어요.':'아직 저장된 일기가 없어요.','tiny'));return}
   for(const item of filtered.slice(page*6,page*6+6)){
    const row=b('',()=>{if(current(e))editor(item.day,entryKey(item))},'journal-row'),left=node('span','','journal-copy');
    const date=node('time',item.day,'journal-entry-date');date.dateTime=item.day;
    const topic=node('span',item.topic_title||journalTitles.diary,'journal-topic journal-entry-topic');topic.title=topic.textContent;left.append(topic,node('span',item.original,'journal-preview'));
    const vis=node('span',visibilityLabel(item.visibility),'journal-visibility');
    if(mode==='gallery')row.append(journalThumbnail(node,item));
    if(item.design?.mood)left.append(node('span',journalMoods[item.design.mood],'tiny'));
    row.append(date,left,vis);list.append(row);
   }
   if(filtered.length>6){const prev=b('이전',()=>{page--;paint()}),next=b('다음',()=>{page++;paint()});prev.disabled=page===0;next.disabled=(page+1)*6>=filtered.length;pager.append(prev,node('span',(page+1)+' / '+Math.ceil(filtered.length/6),'tiny'),next)}
  }
  function reset(){page=0;dayFilter='';paint()}
  month.onchange=()=>{if(!month.value&&mode==='calendar')mode='list';reset()};
  search.oninput=()=>{bottomSearch.value=search.value;reset()};
  bottomSearch.oninput=()=>{search.value=bottomSearch.value;reset()};paint();
 }
 function savedRecordings(day,entryId,e,parent,initialCount=0){
  const section=node('section','','diary-saved-recordings'),header=node('div','','diary-recordings-header'),label=node('span','지난 녹음 ('+initialCount+')'),list=node('div','','diary-recordings-list'),status=node('p','','tiny');
  section.dataset.entryId=entryId;list.hidden=true;const play=b('▶',()=>{if(play.disabled)return;list.hidden=!list.hidden;play.setAttribute('aria-expanded',String(!list.hidden));if(list.hidden)for(const a of list.querySelectorAll('audio'))a.pause()},'secondary diary-recordings-play');
  play.disabled=!initialCount;play.title='저장된 녹음 목록';play.setAttribute('aria-label','저장된 녹음 목록');play.setAttribute('aria-expanded','false');header.append(play,label);section.append(header,list,status);parent.append(section);let requestId=0;
  function render(rows){
   if(!current(e)||!Array.isArray(rows))return;
   for(const a of list.querySelectorAll('audio')){a.pause();a.removeAttribute('src');a.load()}list.replaceChildren();status.textContent='';
   label.textContent='지난 녹음 ('+rows.length+')';play.disabled=!rows.length;
   if(!rows.length){list.hidden=true;play.setAttribute('aria-expanded','false')}
   const item=items.find(x=>entryKey(x)===entryId);if(item)item.recording_count=rows.length;
   for(const item of rows){const line=node('div','','diary-recording-item');line.append(node('p',item.reference,'tiny'),node('p',item.created.replace('T',' ').slice(0,16),'tiny'));const audio=node('audio');audio.controls=true;audio.preload='none';audio.src='/api/student/diary/recordings/audio?id='+encodeURIComponent(item.id);audio.addEventListener('play',()=>{for(const other of list.querySelectorAll('audio'))if(other!==audio)other.pause()});line.append(audio,b('삭제',()=>{if(confirm('녹음을 삭제할까요?'))load({action:'delete',id:item.id})}));list.append(line)}
  }
  async function load(data){
   if(!current(e))return;const token=++requestId;
   try{const d=await studioJsonRequest('student/diary/recordings?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),data?{day,entry_id:entryId,...data}:undefined,undefined,{noStore:true,failureMessage:'녹음을 불러오지 못했어요.'});if(current(e)&&token===requestId)render(d.items)}
   catch(err){if(current(e)&&token===requestId)status.textContent=err.message||'녹음을 불러오지 못했어요.'}
  }
  section.addEventListener('diary-recordings-changed',event=>{if((event.detail?.entry_id||event.detail?.day)===entryId&&current(e)){requestId++;render(event.detail.items)}});
  load();return section;
 }
 function editor(day,entryId,fromCommunity=false,resumeReading=false){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  let row=entryId?items.find(x=>entryKey(x)===entryId):items.filter(x=>x.day===day).sort(journalOrder)[0];
  entryId=entryId||(row?entryKey(row):newEntryKey(day));
  const cursorKey=entryId,initialCursor=cursorOwner===identity?journalCursors.get(cursorKey):null;
  const header=node('div','','month diary-editor-heading');
  const focus=b('집중 모드',()=>{
   const on=dialog.classList.toggle('writing-focus');
   paintStudyFocusButton(focus,on,'집중 모드','집중 모드 끝내기');
   if(on){
    lesson.open=false;placePracticeSource();
    switchVersion('original');card.music.pause();
    if(typeof suspendInlineStudy==='function')suspendInlineStudy();
    picture.readingRoots[0].focus();
   }
   placePracticeSource();window.scrollTo(0,0);
  });
  const menu=journalMenu();
  paintStudyFocusButton(focus,false);
  const back=journalBackButton(fromCommunity?()=>view('sevenBeatitudes',false,{blessingFromLearning:true}):closePage);
  if(fromCommunity){back.setAttribute('aria-label','공개 게시판으로 돌아가기');back.title='공개 게시판으로 돌아가기'}
  header.append(node('h2',journalTitles.diary),menu,focus,back);dialog.append(blessingTabs('diary',next=>leave(next)),header);
  const date=node('input');date.type='date';date.max=today;date.value=day;date.setAttribute('aria-label','일기 날짜');
  date.onchange=()=>{const chosen=date.value;if(chosen&&chosen!==day)leave(()=>editor(chosen)).then(ok=>{if(!ok&&current(e))date.value=day});else date.value=day};
  const newButton=b('새 일기',()=>leave(()=>newJournal(day)));
  const nav=node('div','','diary-date-row');const free=node('input'),freeLabel=node('label','','check');
  free.type='checkbox';free.checked=!!row?.free_topic;freeLabel.append(free,node('span','자유 주제'));
  nav.append(date,newButton);header.append(nav);
  const topicBox=node('div','','card diary-topic-box');topicBox.setAttribute('aria-label','오늘의 글쓰기 주제');topicBox.hidden=true;dialog.append(topicBox);
  let prompt='',hasTopic=null;
  function showPrompt(){
   topicBox.hidden=free.checked||hasTopic!==true;
   titleField.placeholder=free.checked?'Free writing':prompt||'제목을 입력해 주세요';
  }
  free.onchange=()=>{showPrompt();changed()};
  studioJsonRequest('student/diary/topic?day='+encodeURIComponent(day),undefined,undefined,{noStore:true}).then(({topic:t})=>{
   if(!current(e))return;prompt=t?.topic||'';hasTopic=Boolean(t);showPrompt();if(!t){topicBox.replaceChildren();return}topicBox.replaceChildren(node('h3',t.topic));if(t.hint)topicBox.append(node('p',t.hint,'tiny'));const example=node('div');renderIllustrated(example,t.example,t.image_url,t.image_position,'오늘의 주제 사진');topicBox.append(example);
  }).catch(()=>{if(current(e)){hasTopic=false;showPrompt()}});
  const titleField=node('input');titleField.type='text';titleField.maxLength=200;titleField.value=row?.custom_title||'';titleField.setAttribute('aria-label','Title (Topic)');const titleLabel=node('label','','diary-title-field');titleLabel.append(titleField);showPrompt();
  const input=node('textarea');input.rows=4;input.maxLength=JOURNAL_MAX_CHARS;input.value=row?.original||'';input.placeholder='';input.setAttribute('aria-label','영어 일기');
  let scope=Object.hasOwn(visibilityLabels,row?.visibility)?row.visibility:'private',displayName='',consentedClip='',nameRequest=null;
  const visLabel=node('section','','diary-publish-panel journal-inline-publish'),settings=node('div','','diary-publish-settings');
  const scopeOptions=node('select'),visibilityNote=node('p');
  visLabel.setAttribute('aria-label','공개 설정');
  scopeOptions.setAttribute('aria-label','공개 범위');
  visibilityNote.id='journalVisibilityNote';
  scopeOptions.setAttribute('aria-describedby',visibilityNote.id);
  for(const [value,label] of Object.entries(visibilityLabels))scopeOptions.add(new Option(label,value));
  scopeOptions.value=scope;
  scopeOptions.onchange=()=>{
   scope=scopeOptions.value;
   includeMusic.checked=false;consentedClip='';
   updateVisibility();paint();if(scope!=='private')void loadDisplayName();
  };
  const musicConsent=node('label','','diary-music-consent'),includeMusic=node('input'),musicLabel=node('span');
  includeMusic.type='checkbox';musicConsent.append(includeMusic,musicLabel);
  // Native focus can scroll the page between pointer-down and pointer-up on narrow
  // screens, losing the checkbox click. Keep the native click/keyboard toggle.
  includeMusic.addEventListener('mousedown',event=>{
   if(event.button!==0)return;
   event.preventDefault();
  });
  includeMusic.addEventListener('click',()=>includeMusic.focus({preventScroll:true}));
  includeMusic.onchange=()=>{consentedClip=includeMusic.checked?JSON.stringify(card.music.selection):'';updatePublishAction()};
  const audience=node('details','','journal-audience'),previewContent=node('div','','journal-audience-content'),privacy=node('p','','tiny');
  audience.append(node('summary','공개 미리보기'),previewContent);audience.addEventListener('toggle',()=>{if(audience.open&&!previewContent.childElementCount)paintPreview()});
  const publishError=node('p','','message');
  publishError.setAttribute('role','alert');
  settings.append(visibilityNote,musicConsent,privacy);
  visLabel.append(settings);

  function sharedDesign(){
   if(scope==='private')return;
   const design=card.dirty?card.design():row?.design;if(!design)return;
   const fields=['layout','font','ratio','photo','align','zoom','x','y'];
   return Object.fromEntries(fields.filter(key=>key in design).map(key=>[key,design[key]]));
  }
  function updatePublishAction(){
   publish.textContent=scope==='private'?'저장':'게시하기';
  }
  async function loadDisplayName(){
   if(displayName||!current(e))return;
   if(nameRequest)return nameRequest;
   nameRequest=(async()=>{
    try{const result=await call({action:'preview',day,entry_id:entryId});if(current(e)){if(!result.display_name)throw Error('Missing display name');displayName=result.display_name;publishError.textContent='';if(audience.open)paintPreview()}}
    catch{if(current(e))publishError.textContent='표시 이름을 확인하지 못했어요. 다시 시도해 주세요.'}
   })();
   try{await nameRequest}finally{nameRequest=null}
  }
  function updateVisibility(){
   scopeOptions.value=scope;updatePublishAction();
   const track=journalSong(card.music.selection.track);
   musicConsent.hidden=scope==='private'||!track;
   if(includeMusic.checked&&consentedClip!==JSON.stringify(card.music.selection))includeMusic.checked=false;
   if(track){
    musicLabel.replaceChildren(node('strong','음악도 함께 공개'),node('span',track.title));
    includeMusic.setAttribute('aria-label','음악도 함께 공개 · '+track.title);
   }
   const shared=sharedDesign()?'글, 사진, 카드 디자인과 표시 이름':'글, 사진과 표시 이름';
   const audienceText=scope==='member_only'?'로그인한 회원만':'비회원도';
   visibilityNote.textContent=scope==='private'?'':shared+'은 '+audienceText+' 볼 수 있어요.';
   privacy.hidden=audience.hidden=scope==='private';
   privacy.textContent='기분, 녹음과 학습 피드백은 공유되지 않아요.';
   visLabel.hidden=scope==='private';
   if(audience.open&&!audience.hidden)paintPreview();
  }
  function paintPreview(){
   if(!current(e)||audience.hidden||!audience.open)return;
   previewContent.replaceChildren();
   if(!displayName){void loadDisplayName();return}
   const meta=node('div','','journal-preview-heading');
   meta.append(node('strong',titleField.value.trim()||row?.topic_title||journalTitles.diary),node('span',displayName+' · '+day,'tiny'));
   previewContent.append(meta);
   renderSharedEntry(previewContent,{...row,original:picture.text,corrected:picture.text,image_url:picture.image?.src,image_position:picture.position,card_design:sharedDesign()});
  }
  const picture=diaryRichPicture(input,row,()=>changed(),()=>current(e));
  const card=journalCard({node,b,day,maxChars:JOURNAL_MAX_CHARS,initial:row?.design,changed,active:()=>current(e),
   read:()=>({original:picture.root.hidden?row.original:picture.text,corrected:picture.root.hidden||picture.text===row?.original?row.corrected:'',
    title:titleField.value.trim(),image:picture.image})});
  const mediaTools=node('div','','journal-media-tools');
  mediaTools.setAttribute('role','group');mediaTools.setAttribute('aria-label','일기 첨부 및 꾸미기');
  mediaTools.append(freeLabel,card.mood,picture.choose,card.music.toggle,card.toggle);header.after(mediaTools);
  const status=node('p','','message diary-save-status');status.setAttribute('role','status');
  const wordCount=node('span','','tiny journal-word-count'),visibilityState=node('span','','tiny journal-current-visibility');
  const editorMeta=node('div','','journal-editor-meta');editorMeta.append(wordCount,visibilityState);
  const corrected=node('div','','learning-passage diary-corrected-card');corrected.append(node('h3','After Edit'));const correctedText=node('div');corrected.append(correctedText);
  const feedback=node('section','','learning-feedback journal-learning-points');feedback.append(node('h3','Learning Points'));feedback.hidden=true;
  const versions=node('div','','journal-switch'),comparison=node('div','','journal-comparison');
  let version='original';
  function switchVersion(id){
   version=id;
   picture.root.hidden=id!=='original';picture.formatting.hidden=id!=='original';
   corrected.hidden=id!=='corrected';comparison.hidden=id!=='compare';
   if(id==='compare'&&!comparison.childElementCount){
    const originalPane=node('section','','journal-compare-original'),changedPane=node('section','','journal-compare-changes');
    originalPane.append(node('h3','Before Edit'),node('p',row.original,'journal-compare-text'));
    changedPane.append(node('h3','After Edit · 변경 사항'),node('p','삭제한 표현은 취소선, 추가한 표현은 밑줄로 표시해요.','tiny'),journalDiff(node,row.original,row.corrected));
    comparison.replaceChildren(originalPane,changedPane);
   }
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===id));
   if(typeof suspendInlineStudy==='function')suspendInlineStudy();
   mountStudy(id!=='original');placePracticeSource();refreshReview();
  }
  for(const [id,label] of [['original','원문'],['corrected','교정문'],['compare','비교']]){
   const button=b(label,()=>switchVersion(id));
   button.dataset.version=id;versions.append(button);
  }
  let feedbackGeneration=0,review=null;
  // Highlight ranges are a view-only overlay. Never write markers into saved rich HTML.
  const issueRanges=new Map();
  const cssHighlights=typeof Highlight==='function'&&window.CSS?.highlights;
  function phraseOffsets(text,phrase){
   if(!phrase)return [];
   const offsets=[];const word=c=>!!c&&/[\p{L}\p{N}_]/u.test(c);
   let offset=0;
   while((offset=text.indexOf(phrase,offset))!==-1){
    const end=offset+phrase.length;
    if(!(word(phrase[0])&&word(text[offset-1]))&&!(word(phrase.at(-1))&&word(text[end])))offsets.push(offset);
    offset=end;
   }
   return offsets;
  }
  function rangesFor(phrase){
   const ranges=[];
   if(!phrase)return ranges;
   if(version!=='original')return ranges;
   for(const root of picture.readingRoots){
    if(root.hidden)continue;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),parts=[];let text='',piece;
    while((piece=walker.nextNode())){parts.push({piece,start:text.length});text+=piece.data}
    if(!phraseOffsets(root.innerText,phrase).length)continue;
    for(const offset of phraseOffsets(text,phrase)){
     const end=offset+phrase.length,a=parts.findLast(p=>p.start<=offset),z=parts.findLast(p=>p.start<end);
     if(a&&z){const range=document.createRange();range.setStart(a.piece,offset-a.start);range.setEnd(z.piece,end-z.start);ranges.push(range)}
    }
   }
   return ranges;
  }
  function refreshReview(){
   issueRanges.clear();
   const highlights=[];
   for(const item of review?.issues||[]){
    const ranges=rangesFor(item.before);issueRanges.set(item,ranges);
    const resolved=!phraseOffsets(picture.text,item.before).length;
    item.card.classList.toggle('journal-issue-resolved',resolved);
    item.state.textContent=resolved?(phraseOffsets(picture.text,item.after).length?'직접 수정함':'원문 변경됨'):item.priority?'중요 교정':'표현 제안';
    item.locate.disabled=resolved||!ranges.length;
    if(item.priority&&!resolved)highlights.push(...ranges);
    if(item.save)item.save.disabled=!!item.saved||row?.original!==review.original||!row?.corrected;
   }
   if(cssHighlights){if(highlights.length)cssHighlights.set('journal-correction',new Highlight(...highlights));else cssHighlights.delete('journal-correction')}
  }
  function focusIssue(item,select){
   for(const issue of review?.issues||[])issue.card.classList.toggle('journal-issue-active',issue===item);
   if(select){
    if(version!=='original')switchVersion('original');
    const range=issueRanges.get(item)?.[0];if(!range)return;
    range.startContainer.parentElement.closest('[contenteditable]').focus({preventScroll:true});
    const selection=getSelection();selection.removeAllRanges();selection.addRange(range);range.startContainer.parentElement.scrollIntoView({block:'nearest'});
   }else item.card.scrollIntoView({block:'nearest'});
  }
  for(const root of picture.readingRoots)root.addEventListener('click',event=>{
   if(!review||version!=='original'||lesson.open)return;
   const caret=document.caretPositionFromPoint?.(event.clientX,event.clientY)||document.caretRangeFromPoint?.(event.clientX,event.clientY);
   const target=caret?.offsetNode||caret?.startContainer,offset=caret?.offset??caret?.startOffset;
   if(!target)return;
   for(const [item,ranges] of issueRanges)if(ranges.some(range=>range.isPointInRange(target,offset))){focusIssue(item,false);break}
  });
  function showCorrection(){
   comparison.replaceChildren();
   renderIllustrated(correctedText,row?.corrected||'',row?.image_url,row?.image_position,'일기 사진');
   if(!row?.corrected){refreshReview();return}
   if(review?.original===row.original&&review.corrected===row.corrected&&review.feedback===row.feedback){refreshReview();return}
   const generation=++feedbackGeneration;
   const data={original:row.original,corrected:row.corrected,feedback:row.feedback||'',issues:[]};review=data;
   feedback.replaceChildren(node('h3','Learning Points'));
   const parse=data.feedback.split(/\n\s*\n/).flatMap(block=>{
    const [line,...notes]=block.trim().split('\n'),match=line.match(/^\[(필수 교정|표현 제안)\]\s*(.*?)\s*→\s*(.+)$/);
    if(!match)return [];
    const before=match[2].replace(/^["“]|["”]$/g,'').trim(),after=match[3].replace(/^["“]|["”]$/g,'').trim();
    if(!before||!after||before===after||!phraseOffsets(data.original,before).length||!phraseOffsets(data.corrected,after).length)return [];
    return [{before,after,notes:notes.join('\n'),priority:match[1]==='필수 교정'}];
   });
   const required=parse.filter(x=>x.priority).slice(0,3),optional=parse.filter(x=>!x.priority);
   const extra=node('details','','journal-optional-corrections');extra.append(node('summary','추가 표현 제안 ('+optional.length+')'));
   for(const item of [...required,...optional]){
    item.card=node('article','','journal-issue');
    item.state=node('span','','journal-issue-label');
    const change=node('div','','journal-issue-change');change.append(node('del',item.before),node('span','→'),node('ins',item.after));
    const reason=node('p',item.notes,'journal-issue-explanation');item.locate=b('원문에서 확인',()=>focusIssue(item,true),'secondary journal-issue-locate');
    item.card.append(item.state,change,reason,item.locate);data.issues.push(item);
    (item.priority?feedback:extra).append(item.card);
   }
   if(!data.issues.length){const note=node('p',data.feedback||'확인할 주요 교정 사항이 없어요.','journal-issue-explanation');feedback.append(note)}
   if(optional.length)feedback.append(extra);
   feedback.hidden=false;refreshReview();
   if(isTeacher()||!data.issues.length)return;
   studioJsonRequest('learning/mistakes?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),undefined,undefined,{noStore:true}).then(result=>{
    if(generation!==feedbackGeneration||!current(e)||review!==data)return;
    for(const item of data.issues){
     const candidate=result.candidates?.find(x=>x.before===item.before&&x.after===item.after);if(!candidate)continue;
     item.saved=candidate.saved;
     const save=b(item.saved?'오답노트 저장됨':'오답노트에 추가',async()=>{if(!current(e)||row?.original!==data.original||!row.corrected)return;save.disabled=true;
      try{await studioJsonRequest('learning/mistakes',{action:'save',day,entry_id:entryId,keys:[candidate.key]});if(current(e)){item.saved=true;save.textContent='오답노트 저장됨'}}
      catch(err){if(current(e))setStudioNotice(status,err.message,'error')}finally{refreshReview()}
     },'secondary journal-issue-save');item.save=save;item.card.append(save);
    }
    refreshReview();
   }).catch(()=>{});
  }
  showCorrection();
  const actions=node('div','','board-actions diary-study-actions'),studyActions=node('div','','diary-study-flow');
  const lesson=node('details','','journal-lesson'),playerModes=node('div','','journal-switch');
  const workspace=node('div','','journal-practice-workspace'),practiceSource=node('div','','journal-practice-source');
  const readingSize=studyReadingSizeControl(()=>[...picture.readingRoots,correctedText,...comparison.querySelectorAll('.journal-compare-text,.journal-diff')],{label:'읽기 글자 크기'});
  workspace.append(lesson,practiceSource);
  const pageHeader=document.querySelector('body > header');
  function syncPracticeHeader(){const header=dialog.classList.contains('practice-focus')?playerModes:pageHeader;const height=(header?.getBoundingClientRect().height||0)+'px';if(workspace.style.getPropertyValue('--journal-sticky-top')!==height)workspace.style.setProperty('--journal-sticky-top',height)}
  if(typeof ResizeObserver==='function'){practiceHeaderObserver=new ResizeObserver(syncPracticeHeader);if(pageHeader)practiceHeaderObserver.observe(pageHeader);practiceHeaderObserver.observe(playerModes)}
  let practiceReturnScroll=0;
  function setPracticeFullscreen(on){
   if(on===dialog.classList.contains('practice-focus'))return;
   if(on)practiceReturnScroll=window.scrollY;
   dialog.classList.toggle('practice-focus',on);dialog.classList.toggle('writing-focus',on);
   paintStudyFocusButton(practiceFocus,on,'전체화면','전체화면 종료');syncPracticeHeader();
   if(on)dialog.scrollTop=0;
   else requestAnimationFrame(()=>{if(current(e)&&!dialog.classList.contains('practice-focus'))window.scrollTo(0,practiceReturnScroll)});
  }
  const practiceFocus=b('전체화면',()=>setPracticeFullscreen(!dialog.classList.contains('practice-focus')),'secondary journal-practice-focus');
  paintStudyFocusButton(practiceFocus,false,'전체화면','전체화면 종료');
  dialog.onkeydown=event=>{
   if(event.key==='Escape'&&dialog.classList.contains('practice-focus')&&!event.defaultPrevented&&!document.querySelector('dialog[open]')&&!event.target.closest('select,input,textarea,[contenteditable=true]')){
    event.preventDefault();setPracticeFullscreen(false);practiceFocus.focus({preventScroll:true});
   }
  };
  const practiceToggle=b('Listen & Practice',()=>{lesson.hidden=false;lesson.open=true;mountStudy(version!=='original');placePracticeSource();lesson.querySelector('summary').focus({preventScroll:true})},'secondary journal-practice-toggle');
  practiceToggle.dataset.actionIcon='book';practiceToggle.setAttribute('aria-expanded','false');
  picture.heading.append(practiceToggle);
  function placePracticeSource(){
   const active=lesson.open?studyActions.querySelector('[data-practice="'+practice+'"]'):null;
   const hideToggle=lesson.open||dialog.classList.contains('writing-focus');if(lesson.hidden===lesson.open)lesson.hidden=!lesson.open;if(practiceToggle.hidden!==hideToggle)practiceToggle.hidden=hideToggle;if(practiceToggle.getAttribute('aria-expanded')!==String(lesson.open))practiceToggle.setAttribute('aria-expanded',String(lesson.open));
   if(!lesson.open&&dialog.classList.contains('practice-focus')){setPracticeFullscreen(false);practiceToggle.hidden=false}
   syncPracticeHeader();
   if(active){
    const dock=active.querySelector('.reader-control-dock');
    if(dock){if(dock.nextElementSibling!==practiceSource)dock.after(practiceSource)}
    else if(practiceSource.parentElement!==active)active.insertBefore(practiceSource,active.querySelector('.diary-saved-recordings'));
    readingSize.refresh();
   }else{
    if(practiceSource.parentElement!==workspace)workspace.append(practiceSource);
    readingSize.clear();
   }
  }
  lesson.open=!!resumeReading;
  lesson.append(node('summary','Listen & Practice'));
  lesson.addEventListener('toggle',()=>{if(!current(e))return;if(lesson.open){mountStudy(version!=='original');placePracticeSource()}else{const restoreFocus=document.activeElement===lesson.querySelector('summary');if(typeof suspendInlineStudy==='function')suspendInlineStudy();placePracticeSource();if(restoreFocus&&!practiceToggle.hidden)practiceToggle.focus({preventScroll:true})}});
  let practice='Reader';
  function showPractice(name){
   if(name!==practice&&typeof suspendInlineStudy==='function')suspendInlineStudy();
   practice=name;
   for(const button of playerModes.querySelectorAll('button[data-practice]'))button.setAttribute('aria-pressed',String(button.dataset.practice===name));
   for(const section of studyActions.children)section.hidden=section.dataset.practice!==name;
   placePracticeSource();
  }
  for(const [name,icon] of [['Reader','book'],['Shadowing','mic']]){
   const option=b(name,()=>showPractice(name));option.dataset.practice=name;option.dataset.actionIcon=icon;playerModes.append(option);
  }
  playerModes.append(readingSize.element,practiceFocus);
  lesson.append(playerModes,studyActions);
  studyActions.addEventListener('click',event=>{
   if(event.target.closest('.learning-actions button'))card.music.pause();
  },true);
  let busy=false,autoInFlight=null,saveFailed=false;
  const autoTimer=StudioAutosave.createTimer(900);
  const cancelTimer=()=>autoTimer.cancel();cancelAutosave=cancelTimer;
  function setBusy(flag){
   busy=flag;
   for(const group of [actions,lesson,visLabel])group.inert=flag;
   for(const field of [publish,scopeOptions,correct,savedCorrection,checkCorrection,titleField,input,date,newButton,free,focus,...versions.children])field.disabled=flag;
   picture.disable(flag);card.disable(flag);
  }
  async function run(fn){
   if(busy||!current(e))return;
   setBusy(true);cancelTimer();
   try{
    if(autoInFlight)await autoInFlight;
    if(current(e))await fn();
   }catch(err){if(current(e))setStudioNotice(status,err.message,'error')}
   finally{if(current(e)){setBusy(false);paint();if(dirty)scheduleSave()}}
  }
  function snapshot(){
   const key={day,entry_id:entryId};
   if(card.dirty)key.design=card.design();
   if(row&&!draftChanged())return {...key,action:'design'};
   return {...key,action:'save',free_topic:free.checked,title:titleField.value.trim(),
    original:picture.text,rich:picture.rich,
    ...(picture.hasImage?{image_position:picture.position}:{}),
    ...(picture.value===undefined?{}:{image:picture.value})};
  }
  function isDirty(){return card.dirty||draftChanged()}
  function draftChanged(){
   if(free.checked!==!!row?.free_topic||titleField.value.trim()!==(row?.custom_title||'')||picture.value!==undefined)return true;
   if(picture.root.hidden)return false;
   return picture.formatDirty||picture.text!==(row?.original||'')||
    (picture.hasImage&&row?.image_position>=0&&picture.position!==row.image_position);
  }
  async function persist(){
   if(!current(e))return false;
   const data=snapshot(),designOnly=data.action==='design';
   let result;
   try{
    result=await call(data);
    if(!(designOnly?result.design:result.item))throw Error('저장 결과를 확인하지 못했어요.');
   }catch(err){if(current(e))saveFailed=true;throw err}
   if(!current(e))return false;
   saveFailed=false;
   if(data.design)card.acknowledge(data.design);
   if(designOnly){
    if(['track','start','length'].some(key=>row.design?.[key]!==result.design[key]))delete row.share_music;
    row.design=result.design;dirty=isDirty();return true;
   }
   const previous=row;
   row={...row,...result.item,free_topic:!!result.item.free_topic,entry_id:result.item.entry_id||entryId};
   if(!result.item.image_url){delete row.image_url;delete row.image_position}
   if(!result.item.share_music)delete row.share_music;
   rememberEntry(row);
   picture.acknowledge(data.image,data.rich);dirty=isDirty();
   if(previous?.corrected!==row.corrected||previous?.feedback!==row.feedback||
      data.image!==undefined||previous?.image_position!==row.image_position){
    showCorrection();
    if(row.corrected)card.refresh();
   }

   return true;
  }
  async function autosave(){
   cancelTimer();if(autoInFlight)return autoInFlight;
   if(!current(e)||!dirty||busy||!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS)return false;
   setStudioNotice(status,'저장 중…','info');retryDraft.disabled=true;
   let ok=false;
   autoInFlight=(async()=>{try{ok=await persist();if(ok&&current(e))setStudioNotice(status,dirty?'':'자동 저장됨','success');return ok}catch(err){if(current(e))setStudioNotice(status,'자동 저장 실패 · '+err.message,'error');return false}})();
   try{return await autoInFlight}finally{autoInFlight=null;if(current(e)){paint();if(ok&&dirty&&!busy)scheduleSave()}}
  }
  function scheduleSave(){cancelTimer();if(current(e)&&dirty&&!busy&&picture.text.trim()&&picture.text.length<=JOURNAL_MAX_CHARS)autoTimer.schedule(autosave)}
  async function leave(next){if(busy||!current(e))return false;cancelTimer();if(autoInFlight)await autoInFlight;if(!current(e))return false;if(dirty)await autosave();if(!current(e))return false;if(dirty&&!confirm('저장되지 않은 변경사항이 있어요. 이 화면을 나갈까요?')){scheduleSave();return false}next();return true}
  leaveEditor=leave;
  const publish=b('저장',()=>run(async()=>{
   if(!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS)return;
   if((dirty||!row)&&!await persist())return;
   if(!current(e))return;
   if(scope==='private'&&row.visibility==='private'){setStudioNotice(status,'저장되었습니다.','success');return}
   if(scope!=='private'){
    await loadDisplayName();if(!current(e)||!displayName)return;
   }
   const music=scope!=='private'&&includeMusic.checked&&card.music.selection.track?card.music.selection:undefined;
   try{
    await call({action:'publish',day,entry_id:entryId,music,card_design:sharedDesign(),manual_review:true,
     visibility:scope,share_consent:scope!=='private',search_policy:scope==='public'?'public-search-v1':undefined,updated:row.updated});
   }catch(err){if(current(e))publishError.textContent=err.message;throw err}
   if(!current(e))return;
   row={...row,visibility:scope,share_music:!!music};rememberEntry(row);dirty=false;
   if(scope==='private'){setStudioNotice(status,'저장되었습니다.','success');return}
   journal();
   if(fromCommunity){window.studioSevenBeatitudes.openLatest();return}
   const result=node('div','','journal-published'),notice=node('p',music?'음악과 함께 게시했어요.':visibilityLabel(scope)+'로 게시했어요.');
   notice.setAttribute('role','status');result.append(notice,b('게시판에서 보기',()=>window.studioSevenBeatitudes.openLatest()));
   dialog.querySelector('.journal-heading').after(result);
   window.scrollTo(0,0);
  }),'primary diary-publish-button');
  publish.addEventListener('mousedown',event=>event.preventDefault());
  visLabel.append(publishError,audience);
  includeMusic.checked=!!row?.share_music;consentedClip=includeMusic.checked?JSON.stringify(card.music.selection):'';
  updateVisibility();if(scope!=='private')void loadDisplayName();
  function canCorrect(){
   const text=picture.text;
   return aiAvailable&&!picture.root.hidden&&!!text.trim()&&text.length<=JOURNAL_MAX_CHARS&&(!row?.corrected||text!==row.original);
  }
  const correct=b('AI 교정',()=>run(async()=>{
   if(!canCorrect())return;
   // Serialize correction behind autosave and use the saved owner-scoped entry.
   if((dirty||!row)&&!await persist())return;
   if(!current(e))return;
   if(!row?.corrected){
    const consent=await StudioStudyNotices.request('correction',{owner:identity,current:()=>current(e)});
    if(!consent||!current(e))return;
    setStudioNotice(status,'AI 교정 중…','info');
    // A temporary 503 does not revoke the server's availability flag.
    const result=await call({action:'correct',day,entry_id:entryId,consent:true,manual_review:true,updated:row.updated});
    if(!current(e))return;
    if(typeof result.corrected!=='string'||!result.corrected.trim()||typeof result.feedback!=='string')throw Error('교정 결과를 확인하지 못했어요. 다시 시도해 주세요.');
    row={...row,corrected:result.corrected,feedback:result.feedback};rememberEntry(row);
   }
   showCorrection();card.refresh();switchVersion('original');
   setStudioNotice(status,'AI 교정이 완료되었습니다.','success');
  }),'secondary diary-ai-correction');
  const savedCorrection=b('교정 결과 보기',()=>{
   if(busy||!row?.corrected||picture.text!==row.original)return;
   switchVersion('corrected');
   corrected.scrollIntoView({block:'center'});
  },'secondary diary-ai-correction');
  const checkCorrection=b('AI 교정 상태 다시 확인',()=>run(async()=>{
   const data=await call();
   if(!current(e))return;
   aiAvailable=data.ai_enabled===true;
   setStudioNotice(status,aiAvailable?'AI 교정을 사용할 수 있어요.':'현재 AI 교정을 사용할 수 없어요.',aiAvailable?'info':'error');
  }));
  function paintCorrection(){
   const saved=!!row?.corrected&&picture.text===row.original;
   savedCorrection.hidden=!saved;
   correct.hidden=saved;
   correct.disabled=!canCorrect();
   correct.title=!aiAvailable?'현재 AI 교정을 사용할 수 없어요.':'';
   checkCorrection.hidden=aiAvailable||saved||!picture.text.trim()||!!window.studioStudentPreview;
  }
  let mountedText=null,mountedMode='',recordingsSection=null;
  function mountStudy(useCorrected){
   const text=String(useCorrected?row.corrected:picture.text).trim();
   const mode=useCorrected?version:'original';
   studyActions.hidden=false;
   if(!lesson.open)return;
   if(mountedText===text&&mountedMode===mode)return;
   const focused=document.activeElement,selection=window.getSelection(),selected=selection?.rangeCount?selection.getRangeAt(0):null;
   const caret=selected&&practiceSource.contains(selected.startContainer)&&practiceSource.contains(selected.endContainer)?[selected.startContainer,selected.startOffset,selected.endContainer,selected.endOffset]:null;
   function finishMount(){
    showPractice(practice);
    if(practiceSource.contains(focused)){focused.focus({preventScroll:true});if(caret&&practiceSource.contains(caret[0])&&practiceSource.contains(caret[2])){try{const range=document.createRange();range.setStart(caret[0],caret[1]);range.setEnd(caret[2],caret[3]);selection.removeAllRanges();selection.addRange(range)}catch{}}}
   }
   workspace.append(practiceSource);disposeInlineStudy(studyActions);studyActions.replaceChildren();mountedText=text;mountedMode=mode;
   const reading=node('section','','diary-reading-section'),shadow=node('section','','diary-shadowing-section');reading.dataset.practice='Reader';shadow.dataset.practice='Shadowing';studyActions.append(reading,shadow);
   if(!text){
    for(const [section,label,icons] of [[reading,'Reader',['play','stop']],[shadow,'Shadowing',['record','stop','play']]]){
     const panel=node('div','','learning-practice inline-study diary-speech-compact');panel.append(node('h3',label));
     const toolbar=node('div','','diary-playback-toolbar'),controls=node('div','','learning-actions');
     for(const icon of icons){const control=b(({play:'▶',pause:'Ⅱ',stop:'■',record:'●'})[icon],()=>{});control.disabled=true;control.setAttribute('aria-label',icon);controls.append(control)}
     toolbar.append(controls);panel.append(toolbar);section.append(panel);
    }
    const results=node('div','','learning-actions diary-recording-actions');for(const label of ['녹음 저장','발음 피드백']){const control=b(label,()=>{});control.disabled=true;results.append(control)}shadow.firstChild.append(results);
    const feedback=node('div','','learning-feedback');feedback.append(node('h3','Feedback'),node('p','일기를 작성하면 듣기와 녹음 연습을 할 수 있어요.','tiny'));shadow.firstChild.append(feedback);attachRecordings(shadow);finishMount();
    return;
   }
   const liveSource=version==='compare'?[...comparison.querySelectorAll('.journal-diff > :not(del)')]:
    useCorrected?[correctedText]:picture.readingRoots;
   openReadAloud(journalTitles.diary+' · Reader · '+day,text,reading,useCorrected?correctedText:null,{liveSource,diaryReader:true,externalReadingSize:true,resumeSource:{kind:'journal',id:entryId,part:useCorrected?'corrected':'original'}});
   openPractice(journalTitles.diary+' · Shadowing · '+day,text,[],false,true,shadow,null,true,day,{liveSource,diaryEntryId:entryId,externalReadingSize:true});attachRecordings(shadow);finishMount();
  }
  function attachRecordings(shadow){if(recordingsSection)shadow.append(recordingsSection);else recordingsSection=savedRecordings(day,entryId,e,shadow,row?.recording_count||0)}
  const del=b('삭제',()=>{if(!confirm('이 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day,entry_id:entryId});if(!current(e))return;items=items.filter(x=>entryKey(x)!==entryId);journalCursors.delete(cursorKey);rememberCursor=()=>{};dirty=false;journal()})});
  const retryDraft=b('초안 다시 저장',()=>{if(!busy&&!autoInFlight&&current(e))void autosave()},'secondary');retryDraft.hidden=true;
  function paint(){if(busy)return;
   const words=picture.text.trim().match(/[^\s]+/gu)||[];wordCount.textContent=words.length+' '+(words.length===1?'word':'words');
   visibilityState.hidden=scope===(row?.visibility||'private');
   visibilityState.textContent='현재: '+visibilityLabel(row?.visibility);
   retryDraft.hidden=!saveFailed||!dirty;retryDraft.disabled=!!autoInFlight||!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;
   publish.disabled=!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;versions.hidden=!row?.corrected||draftChanged();
   picture.heading.querySelector('h3').hidden=!versions.hidden;if(versions.hidden)version='original';picture.formatting.hidden=version!=='original';
   picture.root.hidden=version!=='original';corrected.hidden=version!=='corrected';comparison.hidden=version!=='compare';paintCorrection();
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===version));
   feedback.hidden=!review;refreshReview();mountStudy(version!=='original');placePracticeSource();del.disabled=!row;
  }
  function changed(){
   updateVisibility();
   if(version!=='original'&&draftChanged())switchVersion('original');
   dirty=isDirty();card.refresh();paint();setStudioNotice(status);if(picture.text.length>JOURNAL_MAX_CHARS)setStudioNotice(status,'일기는 최대 2,000자까지 저장할 수 있어요.','error');scheduleSave()}input.oninput=changed;titleField.oninput=changed;
  const notebookTools=typeof notebookSelectionTools==='function'&&canUseVocabulary()?notebookSelectionTools([...picture.readingRoots,correctedText],()=>({source_kind:'journal',...(row?{source_id:entryId}:{})})):null;
  del.classList.add('journal-delete-action');
  const footer=node('div','','journal-save-controls');footer.append(scopeOptions,publish);
  actions.append(del,retryDraft,footer);
  editorMeta.append(checkCorrection,correct,savedCorrection);
  dialog.append(picture.media,picture.message,card.music.panel,card.panel,titleLabel,workspace,editorMeta,feedback);
  picture.heading.prepend(versions);
  practiceSource.append(picture.heading,picture.root,corrected,comparison);
  dialog.append(visLabel,actions,status);
  if(notebookTools)dialog.append(notebookTools);
  if(row)setStudioNotice(status,'저장됨','success');
  paint();
  rememberCursor=()=>{
   if(cursorOwner!==identity||identity!==qaIdentity()||!row||version!=='original'||lesson.open)return;
   const mark=picture.bookmark?.();if(!mark)return;
   journalCursors.set(cursorKey,{mark,scroll:window.scrollY});
   if(journalCursors.size>40)journalCursors.delete(journalCursors.keys().next().value);
  };
  if(row&&initialCursor&&!resumeReading)requestAnimationFrame(()=>{
   if(!current(e)||version!=='original'||lesson.open||dirty)return;
   if(picture.restoreBookmark?.(initialCursor.mark))window.scrollTo(0,initialCursor.scroll);
  });
  if(resumeReading&&row?.corrected){
   studioJsonRequest('learning/position?'+new URLSearchParams({kind:'journal',id:entryId}),undefined,undefined,{noStore:true})
    .then(data=>{if(current(e)&&!dirty&&data.position?.part==='corrected'&&!versions.hidden)switchVersion('corrected')}).catch(()=>{});
  }
 }
 const dashboard=document.getElementById('dashboard'),teacherPage=document.getElementById('teacher');
 if(dashboard&&teacherPage){
  const openTopics=b('일기 주제 관리',()=>topicDialog.showModal());dashboard.prepend(openTopics);
  const sharedDialog=node('dialog');sharedDialog.className='diary-compact-dialog';sharedDialog.style.width='min(620px, 94vw)';sharedDialog.setAttribute('aria-label','공유받은 일기');document.body.append(sharedDialog);
  const openShared=b('공유받은 일기',async()=>{sharedDialog.replaceChildren(node('h2','공유받은 일기'),b('닫기',()=>sharedDialog.close()));sharedDialog.showModal();const list=node('div');list.textContent='불러오는 중…';sharedDialog.append(list);try{const d=await studioJsonRequest('admin/diary/shared',undefined,undefined,{noStore:true,failureMessage:'공유된 일기를 불러오지 못했어요.'});if(!sharedDialog.open||qaIdentity()!=='teacher')return;list.replaceChildren();if(!d.items.length)list.append(node('p','공유받은 일기가 없어요.','tiny'));for(const item of d.items){const card=node('article','','card');card.append(node('h3',item.topic_title||journalTitles.diary),node('p',item.display_name+' · '+item.day,'tiny'));const body=node('div','','teacher-journal-version');body.append(node('h4',item.corrected?.trim()?'After Edit · 교정문':'Before Edit · 원문'));const text=node('div');renderIllustrated(text,item.corrected?.trim()?item.corrected:item.original,item.image_url,item.image_position,'일기 사진');body.append(text);card.append(body);if(item.corrected?.trim()){const original=node('details','','teacher-journal-version');const originalText=node('p',item.original);originalText.style.whiteSpace='pre-wrap';original.append(node('summary','Before Edit · 원문 보기'),originalText);card.append(original)}list.append(card)}}catch(err){if(sharedDialog.open)list.textContent=err.message}});dashboard.prepend(openShared);
  const sharedGuard=new MutationObserver(()=>{if(sharedDialog.open&&(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden')||qaIdentity()!=='teacher'))sharedDialog.close()});sharedGuard.observe(dashboard,{attributes:true,attributeFilter:['class','hidden']});sharedGuard.observe(teacherPage,{attributes:true,attributeFilter:['class','hidden']});sharedDialog.addEventListener('close',()=>sharedDialog.replaceChildren());
  const topicDialog=document.createElement('dialog');topicDialog.setAttribute('aria-label','일기 주제 관리');topicDialog.classList.add('diary-compact-dialog');topicDialog.style.width='min(620px, 94vw)';document.body.append(topicDialog);
  let topicEpoch=0,topicDirty=false;
  const closeTopics=()=>{if(!topicDirty||confirm('저장하지 않은 변경사항을 버릴까요?'))topicDialog.close()};
  const hd=node('div','','month');hd.append(node('h2','일기 주제 관리'),b('닫기',closeTopics));
  const dateField=node('input');dateField.type='date';dateField.setAttribute('aria-label','주제 날짜');
  const topicField=node('textarea');topicField.rows=2;topicField.maxLength=200;topicField.setAttribute('aria-label','영어 일기 주제');
  const hintField=node('textarea');hintField.rows=2;hintField.maxLength=300;hintField.setAttribute('aria-label','한국어 주제 설명');
  const exampleField=node('textarea');exampleField.rows=3;exampleField.maxLength=500;exampleField.setAttribute('aria-label','짧은 영어 예문');
  const label=(text,el)=>{const l=node('label',text);l.append(el);return l};
  const source=node('p','','tiny'),msg=node('p','','message');msg.setAttribute('role','status');
  let loadedDay='',isTeacher=false,hasDraft=false;
  async function topicRequest(data,day){return studioJsonRequest('admin/diary/topic'+(day?'?day='+encodeURIComponent(day):''),data,undefined,{noStore:true,failureMessage:'주제를 불러오지 못했습니다.'})}
  const saveTopic=b('승인 · 게시',()=>changeTopic('approve'),'primary'),draftTopic=b('초안 저장',()=>changeTopic('save_draft')),generateTopic=b('AI 주제 7개 추천',()=>{if(loadedDay&&confirm('선택한 날짜부터 7일간의 AI 추천 초안을 생성할까요? 기존 승인 주제는 유지되지만 초안은 대체됩니다.'))changeTopic('generate')}),deleteTopic=b('게시 취소',()=>{if(confirm('승인된 주제를 게시 취소할까요?'))changeTopic('delete')});
  const topicPicture=pictureField(exampleField,'',-1,()=>{topicDirty=true},()=>topicDialog.open);
  const fields=[dateField,topicField,hintField,exampleField];
  function busyTopics(flag){fields.forEach(el=>el.disabled=flag);topicPicture.disable(flag);saveTopic.disabled=flag||!loadedDay;deleteTopic.disabled=flag||!isTeacher;draftTopic.disabled=flag||!loadedDay;generateTopic.disabled=flag||!loadedDay}
  function displayTopic(data){loadedDay=dateField.value=data.day;const t=data.draft||data.topic||{};topicField.value=t.topic||'';hintField.value=t.hint||'';exampleField.value=t.example||'';topicPicture.reset(t.image_url,t.image_position);isTeacher=!!data.topic;hasDraft=!!data.draft;topicDirty=false;source.textContent=hasDraft?'승인 대기 · 학생에게 아직 표시되지 않아요.':isTeacher?'게시 중':'등록된 주제 없음'}
  async function loadTopic(day){const token=++topicEpoch;loadedDay='';isTeacher=false;busyTopics(true);msg.textContent='불러오는 중…';try{const data=await topicRequest(null,day);if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data);msg.textContent=''}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  async function changeTopic(action){if(!loadedDay)return;const token=++topicEpoch;busyTopics(true);msg.textContent='저장 중…';try{const data=await topicRequest({action,day:loadedDay,topic:topicField.value,hint:hintField.value,example:topicPicture.text,...(topicPicture.hasImage?{image_position:topicPicture.position}:{}),...(topicPicture.value===undefined?{}:{image:topicPicture.value})});if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data);msg.textContent=action==='generate'?'7일치 추천 초안이 준비됐어요. 날짜를 바꿔 각각 검토하고 승인하세요.':action==='approve'?'승인되었습니다. 지정 날짜에 표시됩니다.':'저장되었습니다.'}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  dateField.onchange=()=>{if(!dateField.value){dateField.value=loadedDay;return}if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?')){dateField.value=loadedDay;return}loadTopic(dateField.value)};
  for(const field of [topicField,hintField,exampleField])field.oninput=()=>{topicDirty=true};
  topicDialog.append(hd,node('p','AI가 추천한 7일치 주제와 예문을 날짜별로 검토하고 승인하세요. 승인된 주제만 해당 날짜에 표시됩니다.','tiny'),label('날짜',dateField),source,label('영어 주제',topicField),label('한국어 설명 (선택)',hintField),label('짧은 영어 예문',topicPicture.root),generateTopic,draftTopic,saveTopic,deleteTopic,msg);
  openTopics.onclick=()=>{if(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden'))return;topicDialog.showModal();loadTopic()};
  topicDialog.addEventListener('cancel',event=>{if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?'))event.preventDefault()});
  topicDialog.addEventListener('close',()=>{if(!topicDialog.open){topicEpoch++;topicDirty=false;loadedDay='';fields.forEach(el=>el.value='');topicPicture.reset('')}});
  const guardTopics=()=>{if(topicDialog.open&&(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden')))topicDialog.close()};
  const topicObserver=new MutationObserver(guardTopics);topicObserver.observe(dashboard,{attributes:true,attributeFilter:['class','hidden']});topicObserver.observe(teacherPage,{attributes:true,attributeFilter:['class','hidden']});
 }
 dialog.classList.add('diary-compact-dialog');
 const compactStyle=node('style',`
 .diary-compact-dialog .teacher-journal-version{margin:8px 0 0;overflow-wrap:anywhere}
 .diary-compact-dialog .teacher-journal-version h4{font-size:13px;margin:0 0 4px;color:#52664c}
 .diary-compact-dialog details.teacher-journal-version summary{font-size:13px;color:#79649f;cursor:pointer}
 .diary-compact-dialog .diary-illustrated-editor textarea{display:block;width:100%!important;max-width:100%!important;box-sizing:border-box;min-height:100px;border:1px solid #ddd7df;border-radius:8px;font:inherit;resize:vertical;margin:0!important}
 .diary-compact-dialog .diary-illustrated-editor textarea[hidden]{display:none!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions{display:flex!important;justify-content:flex-end;gap:4px;margin:4px 0!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions button{width:auto!important;min-width:0!important;min-height:32px!important;padding:4px 9px!important;margin:0!important}
 .diary-compact-dialog .diary-study-flow:not([hidden]){grid-template-columns:minmax(0,1fr);max-width:none;gap:6px;margin:4px 0}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section{padding:6px 0 0;border-top:1px solid #dce3d7}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section::before{display:none}
 .diary-compact-dialog .diary-study-flow .diary-speech-compact h3{text-align:left;margin:0!important;font-weight:400}
 .diary-compact-dialog .diary-study-flow .diary-playback-toolbar{justify-content:flex-start;gap:4px}
 .diary-compact-dialog .diary-study-flow .diary-recording-actions{justify-content:flex-end!important}

 .diary-compact-dialog{padding:14px;max-height:90dvh}
 #studentJournalPage.diary-compact-dialog{width:100%;max-height:none;overflow:visible;box-sizing:border-box;background:transparent;border:0;box-shadow:none}
 #studentJournalPage.hidden{display:none!important}
 #studentJournalPage .journal-list{max-height:none;overflow:visible}
 .diary-compact-dialog h2,.diary-compact-dialog h3,.diary-compact-dialog p{margin:4px 0 6px}
 .diary-compact-dialog .card,.diary-compact-dialog .learning-passage,.diary-compact-dialog .learning-feedback{padding:10px;margin:6px 0}
 .diary-compact-dialog textarea{min-height:0;line-height:1.55;padding:8px}
 .diary-compact-dialog [hidden]{display:none!important}
 .diary-compact-dialog .diary-rich-wrap{min-width:0;width:100%;box-sizing:border-box}
 .diary-compact-dialog .diary-rich-editor{width:100%!important;box-sizing:border-box;min-height:108px;max-width:100%;overflow-wrap:anywhere}
 .diary-compact-dialog .diary-topic-box{padding:8px 10px;margin:4px 0}
 .diary-compact-dialog .diary-save-status{font-size:12px;margin:2px 0 4px;min-height:0}
 .diary-study-flow .diary-speech-compact{background:transparent!important;border:0!important;box-shadow:none!important;padding:4px!important;margin:0!important}
 .diary-study-flow .diary-speech-compact .message{font-size:12px;line-height:1.4;margin:3px 0}
 .diary-study-flow .diary-speech-compact input[type=range]{accent-color:#829479}
 .diary-compact-dialog .board-actions{gap:6px;margin:6px 0}
 .diary-compact-dialog .diary-study-actions{display:flex!important;justify-content:flex-end;align-items:center;flex-wrap:wrap;gap:4px!important;margin:3px 0!important;padding:0!important}
 .diary-compact-dialog .diary-study-actions button{flex:0 0 auto!important;width:auto!important;min-width:0!important;min-height:32px!important;height:auto!important;padding:5px 10px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-compact-dialog button{padding:6px 11px}
 .diary-compact-dialog label{margin:5px 0}
 .diary-compact-dialog input,.diary-compact-dialog select{padding:6px 8px}
 .diary-compact-dialog img{max-height:200px!important}
 .diary-compact-dialog p:empty{display:none}
 .diary-publish-panel:not([hidden]){
  box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr);gap:16px;
  width:min(100%,820px);margin:10px auto;padding:clamp(12px,2vw,18px);border-radius:12px;
  background:white;box-shadow:inset 0 0 0 1px #ddd7e6;text-align:left;scroll-margin-block:110px;
  word-break:keep-all;overflow-wrap:anywhere
 }
 #studentJournalPage .diary-publish-panel :is(h3,p){margin:0;line-height:1.6;text-align:left}
 .diary-publish-settings,.journal-audience-content{display:grid;min-width:0;align-content:start;gap:8px}
 .diary-publish-settings h3{font-size:18px}
 .diary-publish-settings p{font-size:15px}
 .diary-scope-options,.diary-publish-actions,.journal-card-pager,.journal-published,.journal-preview-heading{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap
 }
 .diary-scope-options button{flex:1 0 max-content}
 #studentJournalPage :is(.diary-publish-panel,.journal-published) button,.journal-card-pager button{
  width:auto;min-height:44px;line-height:1.4;margin:0;padding:8px 10px;font-size:14px;white-space:nowrap
 }
 .diary-publish-actions{justify-content:flex-end}
 #studentJournalPage .diary-publish-actions button{min-width:84px}
 .diary-publish-panel .message:empty{display:none}
 .diary-publish-panel .message{color:#922c38}
 .diary-music-consent:not([hidden]){
  display:grid;grid-template-columns:18px minmax(0,1fr);align-items:start;gap:10px;
  padding:12px;margin:0;background:#f5f1fa;border-radius:10px;cursor:pointer;line-height:1.55;font-size:14px
 }
 .diary-music-consent input[type=checkbox]{width:18px;height:18px;margin:2px 0 0;padding:0;accent-color:#655087}
 .diary-music-consent strong{display:block;font-size:15px;margin-bottom:4px}
 .diary-music-consent span span{font-weight:400;word-break:normal}
 .journal-preview-heading,.journal-published{justify-content:space-between}
 .journal-published{margin:12px 0;padding:10px 14px;background:#eff5ec;border-radius:10px;color:#365b40}
 .journal-audience{border-top:1px solid #e2deea;padding-top:6px;word-break:normal}
 :is(.journal-audience,.journal-card-disclosure)>summary{cursor:pointer;color:#594578;min-height:44px;display:list-item;align-content:center;font-size:14px;line-height:1.5}
 .journal-audience-content{padding:8px 0}
 .journal-shared-text{max-width:68ch;overflow-wrap:anywhere;font-size:16px;line-height:1.75;text-align:left}
 .journal-shared-text p{margin:0}
 .journal-shared-card{display:grid;gap:8px;max-width:500px;margin-inline:auto;min-width:0;width:100%}
 .journal-shared-card canvas{display:block;width:100%;height:auto;border-radius:10px;box-shadow:0 0 0 1px #e2deea}
 .journal-card-pager{justify-content:center;font-size:14px}
 .journal-card-pager[hidden]{display:none}
 .diary-scope-options button[aria-pressed='true']{background:#e3ebdd!important;color:#52664c!important;border:1px solid #829479!important}
 .diary-publish-panel[hidden]{display:none!important}
 .blessing-archive-label{display:block;font-size:10px;line-height:1.2;color:#71866a}
 .journal-heading{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:4px;margin:0 0 3px}
 .journal-heading-actions{display:flex;align-items:center;justify-content:flex-end;gap:4px;margin-left:auto;flex-wrap:wrap}
 .diary-compact-dialog .journal-heading-actions button,.diary-compact-dialog .journal-month-filter{width:auto!important;min-width:0!important;min-height:30px!important;height:auto!important;margin:0!important;padding:4px 7px!important;font-size:12px!important;line-height:1.3!important}
 .diary-compact-dialog .diary-title-field{display:flex;align-items:center;gap:6px;font-size:13px;margin:4px 0!important}
 .diary-compact-dialog .diary-title-field input{flex:1;min-width:0;width:auto!important;margin:0!important;padding:5px 8px!important}
 .diary-compact-dialog .journal-search{width:min(100%,240px);box-sizing:border-box;min-height:30px;margin:2px 0 2px auto!important;padding:5px 8px!important;font-size:13px;line-height:1.3;display:block}
 .diary-compact-dialog .journal-search[hidden]{display:none!important}
 .journal-bottom-bar{display:flex;justify-content:flex-end;margin:0;padding:0}
 .diary-compact-dialog .journal-search-toggle{width:30px!important;min-width:30px!important;height:30px!important;min-height:30px!important;display:inline-flex;align-items:center;justify-content:center;padding:3px!important;margin:0!important;background:transparent!important;border:0!important;box-shadow:none!important;color:#71866a!important}
 .journal-search-toggle svg{width:20px;height:20px}
 .journal-search-toggle[aria-expanded='true']{outline:1px solid #bcc8b5;outline-offset:-2px;border-radius:5px}
 .journal-list{display:grid;gap:0;margin:3px 0}
 .diary-compact-dialog .journal-row{display:flex;align-items:flex-start;justify-content:space-between;gap:6px;text-align:left;width:100%;background:transparent;border:0;border-bottom:1px solid #ddd;padding:6px 2px;border-radius:0;box-shadow:none;min-width:0;color:inherit}
 .journal-copy{display:grid;gap:2px;flex:1;min-width:0}
 .journal-topic{font-size:.95rem;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .journal-preview{font-size:.85rem;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
 .journal-visibility{font-size:.75rem;white-space:nowrap;color:#71866a;margin-top:2px}
 .diary-compact-dialog audio{max-width:100%}
 .diary-saved-recordings{margin:4px 0 0;padding:3px 0;border-top:1px solid #e1e5dd;min-width:0}
 .diary-recordings-header{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:13px;line-height:1.3}
 .diary-compact-dialog .diary-recordings-play{width:30px!important;min-width:30px!important;min-height:30px!important;height:30px!important;padding:0!important;margin:0!important;border:0!important;background:transparent!important;box-shadow:none!important;color:#71866a!important;font-size:16px!important}
 .diary-compact-dialog .diary-recordings-play:disabled{opacity:.35;cursor:default}
 .diary-recordings-list{display:grid;gap:3px;margin-top:3px}
 .diary-recording-item{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px;align-items:center;padding:4px 0;border-top:1px solid #e1e5dd}
 .diary-recording-item p{grid-column:1/-1;margin:0!important;overflow-wrap:anywhere}
 .diary-recording-item audio{width:100%;min-width:0;height:32px}
 .diary-compact-dialog .diary-recording-item button{width:auto!important;min-width:0!important;min-height:30px!important;margin:0!important;padding:3px 7px!important;font-size:12px!important}

 .diary-speech-compact{display:grid!important;gap:3px!important;margin:0!important;padding:0!important;min-width:0}
 dialog:has(.diary-speech-compact){padding:12px!important;max-height:90dvh}
 .diary-speech-compact p,.diary-speech-compact h3{margin:0!important}
 .diary-speech-compact .read-aloud-passage,.diary-speech-compact .learning-passage{padding:10px!important;margin:0!important;line-height:1.55}
 .diary-speech-compact .learning-actions{display:flex!important;align-items:center;justify-content:center;flex-wrap:wrap;gap:2px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-actions button{min-height:32px!important;height:auto!important;width:auto!important;padding:3px 7px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start;gap:12px;width:100%;max-width:460px;margin:3px auto 2px;border-top:0;padding-top:0;box-sizing:border-box}
 .diary-study-flow[hidden]{display:none!important}
 .diary-study-flow section{min-width:0;padding:0;margin:0;overflow-wrap:anywhere}
 .diary-study-flow .diary-shadowing-section{position:relative;border-left:0;padding-left:12px}
 .diary-study-flow .diary-shadowing-section::before{content:'';position:absolute;left:0;top:2px;width:1px;height:56px;background:#bcc8b5;pointer-events:none}
 .diary-study-flow .diary-speech-compact{min-width:0;width:100%;box-sizing:border-box}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{flex-wrap:wrap;gap:3px!important}
 .diary-study-flow .diary-speech-compact select{max-width:100%;min-width:0}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:flex-start}
 .diary-study-flow .diary-speech-compact .learning-feedback{min-width:0;overflow-wrap:anywhere}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:5px}.diary-study-flow .diary-shadowing-section{padding-left:5px}.diary-study-flow .diary-speech-compact .learning-controls label,.diary-study-flow .diary-speech-compact .read-aloud-settings label{gap:3px!important}}
 .diary-speech-compact .learning-actions .speech-control-icon{min-width:40px!important;min-height:40px!important;background:transparent!important;border:0!important;box-shadow:none!important;padding:3px!important}
 .diary-speech-compact .speech-control-icon svg{width:24px!important;height:24px!important}
 .diary-speech-compact .speech-control-label{display:none!important}
 .diary-speech-compact .learning-selected-passage{margin:0!important;padding:6px!important}
 .diary-speech-compact .learning-controls,.diary-speech-compact .read-aloud-settings{display:flex!important;justify-content:center;align-items:center;flex-wrap:nowrap;gap:10px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-controls label,.diary-speech-compact .read-aloud-settings label{display:flex!important;align-items:center;gap:5px!important;margin:0!important;font-size:12px!important;white-space:nowrap;min-width:0;width:auto!important}
 .diary-speech-compact .learning-controls select,.diary-speech-compact .read-aloud-settings select{width:auto!important;min-width:0!important;padding:4px 6px!important;font-size:12px!important;min-height:28px!important}
 .diary-speech-compact .check{margin:0!important;font-size:12px!important;line-height:1.35}
 .diary-speech-compact .tiny{font-size:11px!important;line-height:1.35}
 .diary-speech-compact .learning-feedback{margin:0!important;padding:8px!important;gap:4px!important}
 .diary-speech-compact audio{width:100%;height:36px;margin:0!important}
 .diary-speech-compact [hidden],.diary-speech-compact .hidden,.diary-speech-compact .message:empty,.diary-speech-compact .learning-feedback:empty{display:none!important}
 .diary-study-flow .diary-speech-compact{gap:2px!important;align-content:start}
 .diary-study-flow .diary-speech-compact h3{font-size:15px;line-height:1.3;text-align:center}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:center!important;gap:6px!important}
 .diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex:0 0 40px!important;width:40px!important;height:40px!important;min-width:40px!important;min-height:40px!important;max-width:40px!important;padding:0!important;display:inline-flex!important;align-items:center;justify-content:center;background:transparent!important;border:0!important;box-shadow:none!important}
 .diary-study-flow .diary-record-icon{font-size:0!important;line-height:0!important;color:#71866a!important}
 .diary-study-flow .diary-record-icon::before{content:'';display:block;width:24px;height:24px;background:currentColor;mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round'%3E%3Crect x='9' y='2' width='6' height='12' rx='3'/%3E%3Cpath d='M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6'/%3E%3C/svg%3E") center/contain no-repeat}
 .diary-study-flow .diary-record-icon[data-recording='true']{color:#b85c58!important}
 .diary-study-flow .diary-record-icon[data-recording='true']::before{mask:none;width:16px;height:16px;border-radius:2px}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{gap:4px!important;flex-wrap:wrap;justify-content:center}
 .diary-study-flow:not([hidden]){max-width:740px;gap:12px}
 .diary-study-flow .diary-playback-toolbar{display:flex;align-items:center;justify-content:center;gap:3px;flex-wrap:wrap;min-width:0}
 .diary-study-flow .diary-playback-toolbar .learning-actions{flex:0 0 auto;flex-wrap:nowrap!important;width:auto!important}
 .diary-study-flow .diary-playback-toolbar .learning-controls,.diary-study-flow .diary-playback-toolbar .read-aloud-settings{flex:0 1 auto;flex-wrap:nowrap!important;width:auto!important;gap:3px!important}
 @media(max-width:600px){.diary-study-flow:not([hidden]){gap:6px}.diary-study-flow .diary-shadowing-section{padding-left:6px}.diary-study-flow .diary-playback-toolbar{gap:0;row-gap:1px}}
 .diary-study-flow .diary-speech-compact .diary-recording-actions{gap:4px!important}
 .diary-study-flow .diary-speech-compact .diary-recording-actions button{min-height:30px!important;padding:3px 7px!important}
 .diary-study-flow .diary-speech-compact .learning-feedback{padding:5px!important;gap:3px!important}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:4px}.diary-study-flow .diary-shadowing-section{padding-left:4px}.diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex-basis:36px!important;width:36px!important;min-width:36px!important;max-width:36px!important}}
 .diary-study-flow .study-single-row :is(.speech-control-icon,.diary-record-icon){flex:0 0 44px!important;width:44px!important;height:44px!important;min-width:44px!important;min-height:44px!important;max-width:44px!important}



 /* Compact student-only editor and single-column practice. */
 .diary-compact-dialog[id='studentJournalPage']{padding:8px 10px!important;max-height:94dvh;gap:3px!important}
 .diary-compact-dialog[id='studentJournalPage'] h2,.diary-compact-dialog[id='studentJournalPage'] h3,.diary-compact-dialog[id='studentJournalPage'] p{margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .card,.diary-compact-dialog[id='studentJournalPage'] .learning-passage,.diary-compact-dialog[id='studentJournalPage'] .learning-feedback{padding:5px 7px!important;margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .board-actions{margin:2px 0!important;gap:4px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-study-flow:not([hidden]){gap:3px!important;margin:3px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-shadowing-section{padding:3px 0 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact{padding:4px 6px!important;gap:2px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-selected-passage,.diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .read-aloud-passage{padding:4px 6px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions{justify-content:flex-start!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions.diary-recording-actions{justify-content:flex-end!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-title-field{margin:2px 0!important}
 .diary-compact-dialog .diary-rich-wrap{display:grid;gap:3px;min-width:0}
 .diary-compact-dialog .diary-rich-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:3px;margin:0;padding:3px 4px;border:1px solid #ddd7df;border-radius:7px;background:#faf9f5}
 .diary-compact-dialog .diary-rich-toolbar button,.diary-compact-dialog .diary-rich-toolbar select{width:auto!important;min-width:0!important;min-height:30px!important;height:30px!important;margin:0!important;padding:3px 6px!important;font-size:12px!important;line-height:1.2!important;box-shadow:none!important}
 .diary-compact-dialog .diary-rich-toolbar label{display:inline-flex;align-items:center;gap:2px;margin:0!important}
 .diary-compact-dialog .diary-rich-toolbar input[type=color]{width:22px!important;height:28px!important;min-width:0!important;margin:0!important;padding:1px!important}
 .diary-compact-dialog .diary-rich-toolbar select:first-child{max-width:120px}
 .diary-compact-dialog .diary-rich-editor{width:100%;box-sizing:border-box;min-height:76px;padding:6px 8px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #ddd7df;border-radius:7px;line-height:1.6;font-size:16px;font-family:Arial,'Noto Sans KR','Malgun Gothic',sans-serif;outline-offset:1px}
 .diary-compact-dialog .diary-rich-tail{min-height:42px}
 .diary-compact-dialog .diary-rich-wrap [hidden]{display:none!important}
 .journal-photo{position:relative}
 .journal-photo button{position:absolute;right:8px;top:8px}
 .journal-media-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 .journal-media-tools button{display:inline-flex;align-items:center;justify-content:center;flex:0 1 auto;max-width:100%;width:auto;min-height:42px;margin:0;padding:6px 12px;font-size:14px;line-height:1.35;gap:5px;border-radius:14px}
 .journal-media-tools svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round}
 .journal-media-tools .tiny{flex-basis:100%;font-weight:400}
 .journal-media-tools button[aria-expanded=true]{background:#ede9f6;color:#493568;border-color:#9481b5}
 .journal-music .music-sheet{box-sizing:border-box;width:min(100%,460px);max-width:100%;max-height:90dvh;margin:auto;padding:16px;background:white;color:#252130;border:0;border-radius:22px;overflow:auto;overscroll-behavior:contain}
 .journal-apple-player{width:100%;max-width:500px;margin:10px auto;text-align:center}
 .journal-apple-player iframe{display:block;width:100%;border:0;border-radius:14px}
 .journal-apple-player a{display:inline-block;padding:8px;color:#624886;font-size:14px}
 .music-sheet::backdrop{background:rgb(22 17 33 / .52)}
 .music-row,.music-pick,.music-lengths{display:flex;align-items:center;gap:10px}
 .music-sheet .music-heading{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;margin-bottom:12px;text-align:center}
 .music-sheet .music-heading button{width:max-content;min-width:0;max-width:100%;min-height:44px;padding:8px 12px;white-space:nowrap;margin:0}
 .music-sheet .music-confirm{justify-self:end}
 .music-heading button,.music-lengths button{border:0;border-radius:18px;background:#f4f2f7;color:#51485e;min-height:38px;font-size:14px}
 .music-heading .music-confirm{background:#664594;color:white}
 .music-heading .music-confirm:disabled{opacity:.45}
 .music-heading .music-cancel{justify-self:start;background:transparent}
 .music-heading h3{margin:0;font-size:18px;grid-column:2;word-break:keep-all}
 .music-sheet input[type=search]{width:100%;margin:0 0 10px;padding:11px 14px;background:#f3f2f6;border:0;border-radius:12px;font-size:16px}
 .journal-music .music-row[hidden],.music-sheet .music-clip[hidden]{display:none}
 .journal-music .music-row{padding:5px 0;min-width:0}
 .journal-music .music-pick{flex:1;text-align:left;min-width:0;padding:6px;background:transparent;border:0;color:inherit;box-shadow:none}
 .journal-music .music-pick[aria-pressed=true],.music-lengths .music-length[aria-pressed=true]{background:#eee6fa;color:#50317e}
 .music-cover{width:46px;height:46px;border-radius:9px;flex:none;background:radial-gradient(circle at 65% 37%,#fff4b4 0 14%,transparent 15%),radial-gradient(ellipse 95% 55% at 15% 102%,#964d69 99%,transparent),linear-gradient(160deg,#ee8897,#ffce72 70%,#b86268 71%)}
 .music-cover[data-track=spring]{background:radial-gradient(ellipse at bottom left,#416648 34%,transparent 35%),linear-gradient(145deg,#ffdab0,#93b979)}
 .music-cover[data-track=winter]{background:linear-gradient(45deg,#e1ecf1 35%,transparent 36%),linear-gradient(140deg,#253f68,#a9cbdc)}
 .music-cover[data-track^=variation]{background:repeating-linear-gradient(120deg,#f1d6b1 0 5%,#5f3646 6% 12%)}
 .music-cover[data-track=variation25]{filter:hue-rotate(200deg)}
 .music-cover[data-track=breeze]{background:radial-gradient(ellipse 80% 49% at 77% 100%,#327770 98%,transparent),radial-gradient(ellipse 75% 60% at 9% 94%,#89bd94 98%,transparent),linear-gradient(#79ccde,#fcf8cc)}
 .music-cover[data-track=moonlight]{background:radial-gradient(circle at 66% 28%,#fff2ca 0 12%,transparent 13%),linear-gradient(35deg,#3b3168 35%,transparent 36%),linear-gradient(145deg,transparent 63%,#7567a3 64%),linear-gradient(#272752,#c69ad6)}
 .music-copy{display:grid;gap:2px;font-size:13px;line-height:1.4;font-weight:400;color:#625d6b}
 .music-copy strong{color:#211e2a;font-size:15px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
 .journal-music :is(.music-play,.music-remove){flex:none;width:40px;height:40px;border-radius:50%;padding:0;background:#f4f2f7;border:0;color:#392758}
 .journal-music .music-remove{font-size:22px}
 .music-clip{text-align:center}
 .music-sheet p.tiny{line-height:1.6;word-break:keep-all;overflow-wrap:anywhere;margin:8px 0 0;text-align:left}
 .music-sheet .music-clip p.tiny{margin:8px 0 0}
 .music-sheet .music-back,.music-sheet .music-current-choice{background:#f3eff9;color:#55377c;border:none;box-shadow:none;min-height:42px;border-radius:12px;font-size:14px;width:100%;overflow-wrap:anywhere}
 .music-sheet .music-back{display:block;width:auto;background:transparent;padding:0}
 .music-current{display:grid;justify-items:center;gap:10px;margin:4px 0 16px}
 .music-current .music-cover{width:clamp(86px,18dvh,150px);height:auto;aspect-ratio:1;border-radius:18px;box-shadow:0 6px 20px #30244524}
 .music-current .music-copy strong{font-size:19px}
 .journal-music .music-current .music-play{width:48px;height:48px;background:#624886;color:white}
 .music-current .music-copy,.music-row .music-copy{min-width:0;overflow-wrap:anywhere}
 .music-lengths{justify-content:center;gap:6px;margin-top:10px}
 .music-lengths button{min-width:52px}
 .music-clip .tiny:not([hidden]){display:block;margin-top:3px}
 .music-sheet .music-pick{border-radius:12px}
 .music-wave{position:relative;touch-action:none;height:60px;margin:14px 0 6px;isolation:isolate}
 .music-credit{flex:1 0 100%;display:block;overflow-wrap:anywhere;color:#655c6c;font-size:12px}.music-credit:empty{display:none}.music-credit a{text-decoration:underline;color:#52388a}.music-bars{border-radius:6px;background:#eee7f4;display:flex;align-items:center;justify-content:space-between;height:100%;gap:1px}
 .music-bars i{flex:1;border-radius:3px;background:#937bb6}
 .music-wave .music-window{position:absolute;top:0;bottom:0;border:3px solid #694696;border-inline-width:5px;border-radius:10px;background:#8360b51c;box-sizing:border-box}
 .music-wave .music-cursor{position:absolute;top:0;bottom:0;width:2px;background:#231734}
 .music-wave input[type=range]{position:absolute;inset:0;width:100%;height:100%;opacity:0;margin:0;cursor:grab}
 .music-wave:focus-within{outline:2px solid #52388a;outline-offset:3px}
 .music-timeline{display:flex;align-items:center;justify-content:space-between;gap:8px;color:#655c6c;font-size:12px;font-variant-numeric:tabular-nums}
 .music-clip output{font-size:14px;font-weight:600;color:#52388a;font-variant-numeric:tabular-nums}
 .journal-music p:empty{display:none}
 @media(max-width:540px){
  .journal-music .music-sheet{margin:auto 0 0;border-radius:22px 22px 0 0;padding:12px 14px max(16px,env(safe-area-inset-bottom))}
  .music-sheet::before{content:'';display:block;width:38px;height:4px;margin:0 auto 10px;border-radius:4px;background:#ccc8d4}
 }
 .journal-card-panel{padding:12px 0}
 .journal-card-panel canvas{display:block;margin:12px auto}
 .journal-card-panel canvas[hidden]{display:none}
 .diary-compact-dialog .diary-rich-editor p,.diary-compact-dialog .diary-rich-editor div{margin:0!important}

 .diary-compact-dialog[id='studentJournalPage'] .diary-topic-box{padding:8px 10px!important;margin:5px 0 6px!important;line-height:1.5}
 .diary-compact-dialog[id='studentJournalPage'] .diary-topic-box .tiny{font-size:13px;line-height:1.5;color:#655c6c}
 .diary-compact-dialog .diary-recordings-header{justify-content:flex-start;gap:4px;font-size:12px}
 .diary-compact-dialog .diary-saved-recordings{margin:2px 0 0;padding:2px 0 0}
 .diary-compact-dialog .diary-recordings-list[hidden]{display:none!important}
 .diary-compact-dialog .diary-seek{display:flex;align-items:center;gap:6px;min-width:0;margin:0!important;padding:0!important;flex:1 1 135px}
 .diary-compact-dialog .diary-seek input[type=range]{width:100%!important;min-width:50px;max-width:none!important;margin:0!important;accent-color:#79649f;flex:1}
 .diary-compact-dialog .diary-seek span{font-size:11px;white-space:nowrap;font-variant-numeric:tabular-nums}

 /* Journal page only: stronger contrast and comfortable writing, without enlarging archive or teacher dialogs. */
 #studentJournalPage :is(.diary-editor-heading,.diary-date-row){display:flex;align-items:center;justify-content:flex-start;flex-wrap:wrap;gap:8px}
 #studentJournalPage .diary-editor-heading{margin:8px 0}
 #studentJournalPage .diary-editor-heading h2{flex:1 1 auto;min-width:0}
 #studentJournalPage .diary-editor-heading button{flex:0 0 auto;width:auto;max-width:100%;margin:0}
 #studentJournalPage .diary-date-row{margin:0 0 8px}
 #studentJournalPage .diary-date-row > :is(input[type=date],button,select,.check){min-height:var(--studio-ui-control,38px);margin:0}
 #studentJournalPage .diary-date-row > :is(input[type=date],button,select){flex:0 1 auto;width:auto;min-width:0;max-width:100%;color:#111827;font-size:14px;box-sizing:border-box}
 #studentJournalPage .diary-date-row > .check{display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;padding:0 4px;cursor:pointer;white-space:nowrap}
 #studentJournalPage .diary-date-row > .check input[type=checkbox]{flex:none;width:16px;height:16px;min-height:0;margin:0;padding:0;accent-color:var(--studio-ui-accent)}
 #studentJournalPage .diary-date-row > .check span{font-size:14px}
 @media(max-width:760px){
  #studentJournalPage .diary-date-row > :is(input[type=date],button,select,.check){min-height:44px}
 }
 @media(max-width:480px){
  #studentJournalPage .diary-editor-heading h2{flex-basis:100%}
 }
 #studentJournalPage.diary-compact-dialog .diary-topic-box{background:var(--studio-notice-bg,#f3f4f6);border:1px solid #d1d5db;box-shadow:none;border-radius:10px;padding:10px 12px!important;margin:6px 0 10px!important;color:#1f2937;line-height:1.6}
 #studentJournalPage.diary-compact-dialog .diary-topic-box .tiny{color:#374151;font-size:14px;line-height:1.6}
 #studentJournalPage.diary-compact-dialog .diary-title-field{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:8px 0!important;font-size:15px;color:#111827}
 #studentJournalPage.diary-compact-dialog .diary-title-field input{width:100%!important;min-height:42px;padding:8px 11px!important;border:1px solid #9ca3af;border-radius:8px;color:#111827;background:#fff;font-size:16px;line-height:1.5}
 #studentJournalPage .diary-rich-wrap{gap:5px}
 #studentJournalPage .diary-writing-heading{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px;min-width:0}
 #studentJournalPage .diary-writing-heading h3{font-size:15px;margin:0!important}
 #studentJournalPage .diary-writing-heading .journal-format{min-width:0;max-width:100%;margin:0;flex:0 1 auto}
 #studentJournalPage .diary-writing-heading .journal-format[open]{flex:1 0 100%}
 #studentJournalPage .diary-writing-heading .journal-format>summary{display:flex!important;margin-inline-start:auto;align-items:center;justify-content:center}
 #studentJournalPage .diary-rich-toolbar{background:var(--studio-toolbar-bg,#f8f9fa);border-color:#d1d5db;gap:4px;padding:5px 6px}
 #studentJournalPage .diary-rich-toolbar :is(button,select){min-height:32px!important;height:32px!important;font-size:13px!important}
 #studentJournalPage .diary-rich-editor{min-height:clamp(150px,26dvh,240px);padding:16px 20px;border:1px solid #a5a7b2;border-radius:10px;background:#fff;color:#1f2937;font-size:18px;line-height:1.8;letter-spacing:0}
 #studentJournalPage .diary-rich-tail{min-height:72px}
 #studentJournalPage :is(.diary-rich-editor,.diary-title-field input,.diary-date-row input[type=date]):focus{outline:2px solid #79649f;outline-offset:1px;border-color:#79649f}
 #studentJournalPage.diary-compact-dialog .diary-study-actions{gap:8px!important;margin:6px 0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions button{min-height:36px!important;padding:6px 12px!important;font-size:13px!important}
 #studentJournalPage .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr)!important;gap:10px!important;width:100%;max-width:none;margin:5px 0!important}
 #studentJournalPage .diary-study-flow > :is(.diary-reading-section,.diary-shadowing-section){box-sizing:border-box;width:100%;min-width:0;margin:0!important;border:1px solid var(--studio-surface-border,#d1d5db);border-radius:10px;background:var(--studio-surface,#fff)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section::before{display:none!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact{padding:0!important;gap:5px!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact > h3{text-align:left;font-size:16px;line-height:1.4;margin:0 0 2px!important}
 #studentJournalPage .diary-study-flow > .diary-reading-section .diary-speech-compact > h3{color:var(--studio-ui-accent,#655087)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section .diary-speech-compact > h3{color:var(--studio-sage-ink,#40583b)}
 #studentJournalPage .diary-shadowing-section :is(.learning-selected-passage,.learning-feedback,.diary-saved-recordings){background:var(--studio-surface,#fff);border-color:var(--studio-surface-border,#d1d5db)}
 #studentJournalPage .diary-shadowing-section .diary-saved-recordings{border-top:1px solid var(--studio-surface-border,#d1d5db);padding-top:5px}
 #studentJournalPage .diary-reading-section .diary-speech-compact :is(.read-aloud-passage,.learning-selected-passage){background:transparent;color:#1f2937;font-size:18px;line-height:1.8}
 #studentJournalPage.diary-compact-dialog .diary-corrected-card{background:#fff;border:1px solid #d1d5db;border-radius:9px;padding:10px 12px!important;font-size:18px;line-height:1.8;color:#1f2937}
 #studentJournalPage.diary-compact-dialog .learning-feedback{background:var(--studio-notice-bg,#f3f4f6);border-color:#d1d5db;font-size:15px;line-height:1.65;color:#1f2937}
 @media(max-width:480px){
  #studentJournalPage .diary-rich-editor{min-height:150px;padding:12px;font-size:18px}
  #studentJournalPage .diary-rich-tail{min-height:72px}
  #studentJournalPage .diary-study-flow:not([hidden]){gap:8px!important}
  #studentJournalPage .diary-playback-toolbar :is(.learning-controls,.read-aloud-settings){flex-wrap:wrap!important}
 }
 `);document.head.append(compactStyle);
 const community=document.getElementById('sevenBeatitudes'),communityNav=document.getElementById('sevenBeatitudesNav');
 if(community&&communityNav){
  const feed=document.getElementById('sevenBeatitudesFeed'),topic=document.getElementById('sevenBeatitudesTopic'),status=document.getElementById('sevenBeatitudesStatus'),more=document.getElementById('sevenBeatitudesMore');
  let communityEpoch=0,pageNumber=1,communityIdentity='',loading=false,learningCommunityOwner='';
  const learningNav=node('div','','blessing-community-navigation');learningNav.hidden=true;community.prepend(learningNav);
  function setLearningContext(fromLearning){
   const owner=fromLearning&&eligible()?qaIdentity():'';
   if(owner!==learningCommunityOwner){
    learningCommunityOwner=owner;
    learningNav.replaceChildren();
    if(owner)learningNav.append(blessingTabs('community',next=>next()));
   }
   learningNav.hidden=!owner;
   community.querySelector('.admin-community-tabs')?.classList.toggle('hidden',!!owner);
  }
  const seenPosts=new Set();
  const style=node('style',`
   #sevenBeatitudesFeed {display:flex;flex-direction:column;gap:10px}
   #sevenBeatitudesFeed .diary-feed-post {margin:0;padding:12px 15px;min-width:0;overflow-wrap:anywhere}
   #sevenBeatitudesFeed .feed-music{
    display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px 12px;
    width:100%;min-height:44px;margin:8px 0;padding:10px 14px;border:0;border-radius:12px;
    font-size:14px;line-height:1.5;background:#f1edf7;color:#4c3467;text-align:left;white-space:normal
   }
   #sevenBeatitudesFeed .feed-music span:first-child{flex:1 1 180px;min-width:0;overflow-wrap:anywhere}
   #sevenBeatitudesFeed .feed-music span:last-child{font-weight:600;text-decoration:underline;text-underline-offset:3px}
   #sevenBeatitudesFeed .feed-music[aria-pressed=true]{background:#5e4384;color:white}
   #sevenBeatitudesFeed .diary-feed-heading {display:flex;flex-direction:column;gap:3px;margin-bottom:8px}
   #sevenBeatitudesFeed .diary-feed-heading h3,#sevenBeatitudesFeed .diary-feed-heading p {margin:0}
   #sevenBeatitudesFeed .diary-feed-heading h3{font-size:18px;line-height:1.4}
   #sevenBeatitudesFeed .diary-feed-body {line-height:1.75;margin:8px 0;max-inline-size:100%}
   #sevenBeatitudesFeed .journal-shared-text{max-width:68ch;font-family:Georgia,'Noto Sans KR',serif;font-size:clamp(17px,2vw,19px);line-height:1.8;color:#24262f}
   #sevenBeatitudesFeed .journal-shared-text p+p{margin-top:.65em}
   #sevenBeatitudesFeed .journal-card-disclosure{margin-top:6px;border-top:1px solid #e2deea}
   #sevenBeatitudesFeed .diary-feed-post .diary-comments {border-top:1px solid rgba(120,137,112,.22);padding-top:6px}
   #sevenBeatitudesFeed .diary-feed-post details summary {cursor:pointer}
   #sevenBeatitudesTopic{padding:10px 12px;margin:6px 0}
   #sevenBeatitudesTopic p,#sevenBeatitudesTopic h3{margin:3px 0}
   #sevenBeatitudes .board-actions{gap:6px;margin:4px 0}
   #sevenBeatitudes .board-actions label{margin:0}
   #sevenBeatitudes .board-actions input{padding:5px 8px}
   #sevenBeatitudes button{padding:6px 10px}
   /* One compact toolbar; don't stretch buttons to the height of a label plus input. */
   #sevenBeatitudes .beatitudes-filter-toolbar{display:flex!important;align-items:center!important;justify-content:flex-start!important;flex-wrap:wrap;gap:8px!important;margin:4px 0 8px!important;padding:8px!important;background:#f6f3fa;border:1px solid #cbbfdf;border-radius:10px}
   #sevenBeatitudes .beatitudes-filter-toolbar>label{display:flex!important;align-items:center!important;flex:0 1 auto;gap:7px!important;margin:0!important;min-width:0;white-space:nowrap;font-size:13px}
   #sevenBeatitudes .beatitudes-filter-toolbar>label>input[type=date]{box-sizing:border-box;width:150px!important;min-width:0!important;max-width:100%;height:38px!important;min-height:38px!important;margin:0!important;padding:5px 8px!important;border-radius:8px;font-size:14px}
   #sevenBeatitudes .beatitudes-filter-toolbar>button{display:inline-flex!important;align-items:center;justify-content:center;flex:0 0 auto!important;width:auto!important;min-width:0!important;height:38px!important;min-height:38px!important;max-height:38px!important;margin:0!important;padding:5px 10px!important;border-radius:8px;font-size:13px!important;line-height:1.2!important;white-space:nowrap}
   #sevenBeatitudesStatus:empty{display:none}
   @media(max-width:480px){
    #sevenBeatitudes .beatitudes-filter-toolbar{gap:6px!important;padding:7px!important}
    #sevenBeatitudes .beatitudes-filter-toolbar>label{flex:1 1 100%;gap:6px!important}
    #sevenBeatitudes .beatitudes-filter-toolbar>label>input[type=date]{flex:1 1 0;width:auto!important}
   }
   #sevenBeatitudes .diary-comments p{margin:2px 0;line-height:1.5}
   #sevenBeatitudes .diary-comments .learning-feedback{padding:5px 0;margin:0;background:transparent;border:0;box-shadow:none}
   #sevenBeatitudes .diary-comments .board-actions{margin:0}
   #sevenBeatitudes .diary-comments .board-actions button{background:none;border:0;padding:3px 6px;font-size:.85rem}
   #sevenBeatitudes .diary-comments textarea{min-height:0;line-height:1.4;padding:6px 8px}
   #sevenBeatitudes .diary-comments p:empty{display:none}
   #sevenBeatitudes img{max-height:320px!important;margin:6px auto!important}
   #sevenBeatitudesTopic img{max-height:180px!important}
   #sevenBeatitudesMore {display:block;margin:8px auto}

   #sevenBeatitudesMore[hidden] {display:none}
   @media(max-width:480px){#sevenBeatitudesFeed{gap:8px}#sevenBeatitudesFeed .diary-feed-post{padding:10px}}
  `);document.head.append(style);
  const refresh=document.getElementById('sevenBeatitudesRefresh'),filters=document.getElementById('sevenBeatitudesFilters')||refresh.parentElement,dateFilter=node('input');
  filters.classList.add('beatitudes-filter-toolbar');filters.setAttribute('role','group');filters.setAttribute('aria-label','게시판 날짜 검색 및 새로고침');
  dateFilter.type='date';dateFilter.setAttribute('aria-label','일기 날짜 검색');
  const kstParts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(p=>[p.type,p.value]));dateFilter.max=kstParts.year+'-'+kstParts.month+'-'+kstParts.day;
  const dateLabel=node('label','날짜 검색');dateLabel.append(dateFilter);
  const resetDate=b('전체 보기',()=>{dateFilter.value='';loadCommunity()});
  if(filters===refresh.parentElement)filters.replaceChildren(dateLabel,resetDate,refresh);else filters.replaceChildren(dateLabel,resetDate);
  dateFilter.addEventListener('change',()=>loadCommunity());
  const soundtrack=journalFeedMusic(feed,b,()=>currentStudioView==='sevenBeatitudes'&&!community.classList.contains('hidden'),journalSoundPreferences(qaIdentity));filters.append(soundtrack.toggle,soundtrack.volume);
  const clearFeed=()=>{if(typeof disposeInlineStudy==='function')disposeInlineStudy(feed);soundtrack.clear();communityEpoch++;loading=false;pageNumber=1;seenPosts.clear();feed.replaceChildren();topic.replaceChildren();topic.hidden=true;more.hidden=true;status.textContent=''};
  function syncCommunity(){const id=qaIdentity();if(id!==communityIdentity){clearFeed();communityIdentity=id}if(learningCommunityOwner&&(!eligible()||learningCommunityOwner!==id))setLearningContext(false)}
  function addComments(card,item){
   const section=node('div','','diary-comments'),heading=node('p','댓글','tiny'),list=node('div'),message=node('p','','tiny');message.setAttribute('role','status');
   const toggle=b('댓글 더 보기',()=>{expanded=!expanded;render()});toggle.hidden=true;toggle.setAttribute('aria-expanded','false');
   section.append(heading,list,toggle,message);card.append(section);
   let busy=false,expanded=false,comments=[];
   const owner=qaIdentity(),active=()=>card.isConnected&&currentStudioView==='sevenBeatitudes'&&owner===qaIdentity();
   const input=node('textarea');input.rows=1;input.maxLength=1000;input.placeholder='따뜻한 댓글을 남겨 주세요…';input.setAttribute('aria-label','댓글 작성');
   const send=b('댓글 등록',()=>{if(!input.value.trim()||busy)return;requestComments({action:'add',text:input.value})});
   if(canParticipate(owner)){const composer=node('div','','diary-comment-composer');composer.style.cssText='display:flex;align-items:center;gap:6px;margin-top:5px';input.style.cssText='flex:1;min-width:0;resize:vertical;margin:0';send.style.whiteSpace='nowrap';composer.append(input,send);section.append(composer)}
   function render(){
    heading.textContent='댓글'+(comments.length?' · '+comments.length:'');list.replaceChildren();
    for(const comment of (expanded?comments:comments.slice(0,3))){
     const entry=node('div','','learning-feedback diary-comment-row'),actions=node('div','','board-actions diary-comment-actions');
     const copy=node('div','','diary-comment-copy');copy.append(node('strong',comment.display_name,'diary-comment-author'),node('p',comment.text));entry.append(copy);
     if(canParticipate(owner)){
      const like=b((comment.liked?'♥':'♡')+(comment.likes?' '+comment.likes:''),()=>requestComments({action:'like',id:comment.id,liked:!comment.liked}));
      like.setAttribute('aria-label',comment.liked?'좋아요 취소':'댓글 좋아요');like.setAttribute('aria-pressed',String(comment.liked));actions.append(like);
     }else if(comment.likes)actions.append(node('span','♡ '+comment.likes,'tiny'));
     if(comment.can_delete)actions.append(b('삭제',()=>{if(confirm('댓글을 삭제할까요?'))requestComments({action:'delete',id:comment.id})}));
     if(actions.children.length)entry.append(actions);list.append(entry);
    }
    toggle.hidden=comments.length<=3;toggle.textContent=expanded?'댓글 접기':'댓글 '+(comments.length-3)+'개 더 보기';toggle.setAttribute('aria-expanded',String(expanded&&comments.length>3));
   }
   async function requestComments(data){
    if(busy||!active())return;busy=true;send.disabled=true;
    try{
     const result=await studioJsonRequest('diary/community/comments?post='+encodeURIComponent(item.post_key),data?{post:item.post_key,...data}:undefined,undefined,{noStore:true,failureMessage:'댓글을 불러오지 못했습니다.'});if(!active())return;
     comments=result.comments;render();if(data?.action==='add')input.value='';message.textContent='';
    }catch(err){if(active())message.textContent=err.message}finally{busy=false;send.disabled=false}
   }
   queueMicrotask(()=>requestComments());
  }
  function publicPostActions(card,item,feedback){
   const identity=qaIdentity(),active=()=>card.isConnected&&identity===qaIdentity()&&currentStudioView==='sevenBeatitudes';
   const actions=node('div','','diary-feed-actions');
   const edit=b('수정',()=>{if(active()&&eligible())view('studentJournalPage',false,{journalPane:'community-entry:'+item.edit_entry_id})},'secondary diary-feed-edit');
   edit.setAttribute('aria-label','게시글 수정');
   const remove=b('삭제',async()=>{
    if(!active()||remove.disabled||!confirm('게시글을 삭제할까요? 개인 일기는 나만 보기로 보관됩니다.'))return;
    remove.disabled=edit.disabled=true;feedback.textContent='';
    try{
     await studioJsonRequest('diary/community/delete',{post:item.post_key},undefined,{failureMessage:'게시글을 삭제하지 못했습니다.'});
     if(active())await loadCommunity();
    }catch(err){if(active())feedback.textContent=err.message||'게시글을 삭제하지 못했습니다.'}
    finally{remove.disabled=edit.disabled=false}
   },'secondary diary-feed-delete');
   remove.setAttribute('aria-label','게시글 삭제');
   if(item.edit_entry_id)actions.append(edit);
   actions.append(remove);return actions;
  }
  async function loadCommunity(append=false){
   syncCommunity();if(!append)clearFeed();if(loading||currentStudioView!=='sevenBeatitudes')return;
   if(!append)soundtrack.restore();
   const token=++communityEpoch,identity=qaIdentity();loading=true;more.disabled=true;status.textContent='불러오는 중…';
   try{
    const data=await studioJsonRequest('diary/community?page='+pageNumber+(dateFilter.value?'&day='+encodeURIComponent(dateFilter.value):''),undefined,undefined,{noStore:true,failureMessage:'게시판을 불러오지 못했습니다.'});
    if(token!==communityEpoch||identity!==qaIdentity()||currentStudioView!=='sevenBeatitudes')return;
    if(data.topic){topic.replaceChildren(node('p',dateFilter.value?'Blessing · '+dateFilter.value:"Today's Blessing",'tiny'),node('h3',data.topic.topic));if(data.topic.hint)topic.append(node('p',data.topic.hint,'tiny'));const example=node('div');renderIllustrated(example,data.topic.example,data.topic.image_url,data.topic.image_position,'주제 사진');topic.append(example);topic.hidden=false}
    for(const item of data.items){
     if(seenPosts.has(item.post_key))continue;seenPosts.add(item.post_key);
     const card=node('article','','card diary-feed-post'),heading=node('div','','diary-feed-heading');
     const name=item.display_name||'Student';
     const postedDate=new Date(item.day+'T00:00:00Z');
     const dateLabel=Number.isNaN(postedDate.getTime())?String(item.day||''):new Intl.DateTimeFormat('en-US',{month:'long',day:'numeric',year:'numeric',timeZone:'UTC'}).format(postedDate);
     const headingTitle=node('h3',item.topic_title||'Daily Beatitude');
     if(item.visibility!=='member_only'&&typeof item.search_path==='string'&&/^\/public\/journal\/[0-9a-f]{64}$/.test(item.search_path)){
      const link=node('a',headingTitle.textContent);link.href=item.search_path;link.style.color='inherit';headingTitle.replaceChildren(link);
     }
     const author=node('div','','diary-feed-author'),avatar=node('span',name.trim().slice(0,1).toUpperCase()||'B','diary-feed-avatar');avatar.setAttribute('aria-hidden','true');const identityLine=node('span','','diary-feed-identity');identityLine.append(node('strong',name),node('span',item.visibility==='member_only'?dateLabel+' · '+visibilityLabel(item.visibility):dateLabel,'tiny'));author.append(avatar,identityLine);heading.append(author,headingTitle);
     const body=node('div','','diary-feed-body');
     renderSharedEntry(body,item);
     if(item.can_delete){
      const top=node('div','','diary-feed-top'),feedback=node('p','','community-delete-error');feedback.setAttribute('role','alert');
      top.append(heading,publicPostActions(card,item,feedback));card.append(top,feedback,body);
     }else card.append(heading,body);
     const reading=body.querySelector('.journal-shared-text');
     let postStudy;
     const expandReading=typeof expandableStudyText==='function'?expandableStudyText(reading,body,{close:()=>postStudy?.closeReader()}):()=>{};
     if(item.visibility!=='member_only'&&reading&&typeof notebookSelectionTools==='function'&&typeof canUseVocabulary==='function'&&canUseVocabulary()){const tools=notebookSelectionTools([reading],{source_kind:'community'});const full=String(item.corrected||'').trim();if(full&&full.length<=4000)tools.prepend(b('게시글 스크랩',()=>openScrapSaveDialog(full,null,{source_kind:'community'})));card.append(tools);}
     if(reading&&String(item.corrected||'').trim()&&typeof visibleReaderToggle==='function'&&(canUseVocabulary()||qaIdentity()==='teacher')){
      postStudy=visibleReaderToggle(item.topic_title||'Reader',item.corrected,[reading],expandReading,{shadowing:true});card.append(postStudy);
     }
     addComments(card,item);feed.append(card);
     soundtrack.add(card,heading,item.music);
    }
    soundtrack.resolve(data.items);
    if(!feed.children.length)feed.append(node('p',dateFilter.value?'선택한 날짜에 공유된 일기가 없어요.':'아직 공유된 일기가 없어요.','sub'));
    more.hidden=!data.has_more;pageNumber++;status.textContent='';
   }catch(err){if(token===communityEpoch&&identity===qaIdentity())status.textContent=err.message}
   finally{if(token===communityEpoch){loading=false;more.disabled=false}}
  }
  document.getElementById('sevenBeatitudesRefresh').onclick=()=>loadCommunity();
  more.onclick=()=>loadCommunity(true);
  new MutationObserver(()=>{if(community.classList.contains('hidden'))clearFeed()}).observe(community,{attributes:true,attributeFilter:['class','hidden']});
  function openLatest(){
   dateFilter.value='';
   view('sevenBeatitudes',false,{blessingFromLearning:true});
  }
  window.studioSevenBeatitudes={load:loadCommunity,sync:syncCommunity,setLearningContext,openLatest};
 }
 sync();
})();
