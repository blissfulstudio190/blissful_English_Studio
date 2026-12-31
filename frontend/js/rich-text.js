// Rich text editor: sanitized DOM reconstruction, never render arbitrary stored HTML.
const sharedTarget={page:new URLSearchParams(location.search).get('page'),post:new URLSearchParams(location.search).get('post')};
const richFonts=['Gowun Dodum','Georgia','Arial','Times New Roman','Verdana','Tahoma','Courier New','sans-serif','serif','Gaegu','Nanum Pen Script','Gamja Flower'];
// Stored text keeps the value Georgia, which the site draws with Gelasio.
const richFontLabel=name=>name==='Georgia'?'Gelasio':name;
// Handwriting for journals. Each font is fetched only when an entry or its editor uses it.
const handwritingFonts={'Gaegu':'손글씨 · 개구','Nanum Pen Script':'손글씨 · 나눔펜','Gamja Flower':'손글씨 · 감자꽃'};
function loadHandwriting(font){
 if(!Object.hasOwn(handwritingFonts,font))return;
 const id='handwriting-'+font.replaceAll(' ','-');if(document.getElementById(id))return;
 const link=document.createElement('link');link.id=id;link.rel='stylesheet';
 link.href='https://fonts.googleapis.com/css2?family='+font.replaceAll(' ','+')+'&display=swap';document.head.append(link);
}
function richFragment(html,journal=false,note=false){const input=document.createElement('template');input.innerHTML=String(html||'');const out=document.createDocumentFragment(),tags=new Set('B STRONG I EM U S STRIKE DIV P BR SPAN FONT UL OL LI IMG H1 H2 H3 H4 BLOCKQUOTE SUB SUP'.split(' '));if(note)for(const tag of ['TABLE','TBODY','TR','TD','TH'])tags.add(tag);let imgs=0;function walk(src,dst){for(const node of src.childNodes){if(node.nodeType===3){dst.append(document.createTextNode(node.data));continue}if(node.nodeType!==1)continue;const tag=node.tagName;if(['SCRIPT','STYLE','IFRAME','OBJECT','SVG','MATH','TEMPLATE'].includes(tag))continue;if(!tags.has(tag)){walk(node,dst);continue}const el=document.createElement(tag.toLowerCase());if(journal&&tag==='SPAN'&&node.hasAttribute('data-journal-sticker')){const sticker=journalSticker(node.dataset.journalSticker,node.dataset.journalPlacement,node);if(sticker)dst.append(sticker);continue}if(journal&&tag==='SPAN'&&node.hasAttribute('data-journal-photos')){const set=journalPhotoSet(node.dataset.journalPhotos);walk({childNodes:node.querySelectorAll('img')},set);if(set.children.length>1)dst.append(set);else dst.append(...set.childNodes);continue}if(tag==='IMG'){const u=node.getAttribute('src')||'',stored=journal&&/^\/api\/(?:student\/diary\/photo\?|diary\/community\/journal-photo\?post=[0-9a-f]{64}&)id=[0-9a-f]{32}$/.test(u);if(!stored&&!/^data:image\/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$/.test(u)||u.length>900000||++imgs>6)continue;if(journal){const layout=node.getAttribute('data-journal-photo');if(!/^(left|right|wide)$/.test(layout)||u.length>145000||imgs>3)continue;el.dataset.journalPhoto=layout;if(/^(polaroid|tape|rounded)$/.test(node.dataset.journalFrame||''))el.dataset.journalFrame=node.dataset.journalFrame;journalPlacement(el,node.dataset.journalPlacement);if(stored){el.loading='lazy';for(const side of ['width','height']){const n=node.getAttribute(side)||'';if(/^[1-9][0-9]{0,3}$/.test(n))el.setAttribute(side,n)}}el.draggable=false;el.contentEditable='false'}el.src=u;el.alt=journal?'일기 사진':'첨부 이미지'}if(tag==='FONT'){const face=(node.getAttribute('face')||'').replace(/["']/g,'');if(richFonts.includes(face)){el.setAttribute('face',face);loadHandwriting(face)};const size=node.getAttribute('size')||'';if(/^[1-7]$/.test(size))el.style.fontSize=[10,13,16,18,24,32,48][Number(size)-1]+'px';const c=node.getAttribute('color')||'';if(/^#[0-9a-f]{3,6}$/i.test(c))el.setAttribute('color',c)}const font=node.style.fontFamily.replace(/["']/g,'');if(richFonts.includes(font)){el.style.fontFamily=font;loadHandwriting(font)};const size=node.style.fontSize;if(/^(?:[8-9]|[1-9][0-9]|1[0-3][0-9]|14[0-4])px$|^(small|medium|large|x-large|xx-large)$/.test(size))el.style.fontSize=size;const color=node.style.color;if(/^#[0-9a-f]{3,6}$|^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$/i.test(color))el.style.color=color;const bg=node.style.backgroundColor;if(/^#[0-9a-f]{3,6}$|^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$/i.test(bg))el.style.backgroundColor=bg;if(['bold','normal','400','700'].includes(node.style.fontWeight))el.style.fontWeight=node.style.fontWeight;if(['italic','normal'].includes(node.style.fontStyle))el.style.fontStyle=node.style.fontStyle;if(tag!=='IMG'&&tag!=='BR')walk(node,el);dst.append(el)}}walk(input.content,out);return out}
// Shared by the journal, lesson-note, board and document editors: type and history
// stay on the first row, formatting on the second. Wide screens join the rows.
function richToolRows(bar){
 bar.classList.add('rich-tools');
 const rows=['rich-tools-row rich-tools-primary','rich-tools-row rich-tools-format'].map(cls=>{
  const row=document.createElement('div');row.className=cls;bar.append(row);return row;
 });
 return {primary:rows[0],format:rows[1]};
}
const richPalettes={
 foreColor:[['#332b3e','먹색'],['#6b7280','회색'],['#a13d45','빨강'],['#a65b1f','주황'],['#4f6b45','세이지'],['#2f6170','청록'],['#33559b','파랑'],['#624886','라벤더'],['#a04a78','분홍']],
 hiliteColor:[['#fff1a8','노랑'],['#ffdcc2','살구'],['#fbd5e0','분홍'],['#e6dcf7','라벤더'],['#d5e6f8','하늘'],['#dcebd2','세이지'],['transparent','없음']]
};
// One button holds the icon, the current color and its palette.
function richColorTool({label,command,initial,apply,save}){
 const el=(tag,cls='')=>{const n=document.createElement(tag);if(cls)n.className=cls;return n};
 const menu=el('details','rich-color-tool'),trigger=el('summary'),panel=el('div','rich-color-panel');
 trigger.dataset.richColor=command;trigger.setAttribute('role','button');trigger.setAttribute('aria-label',label);trigger.title=label;
 trigger.onmousedown=e=>{save();e.preventDefault()};
 menu.append(trigger,panel);
 const close=bindStudioDropdown(menu,panel,{align:'start'});
 const custom=el('input'),customLabel=el('label','rich-color-custom');
 function paint(color){
  menu.style.setProperty('--tool-color',color);if(color.startsWith('#'))custom.value=color;
  for(const swatch of panel.querySelectorAll('button'))swatch.setAttribute('aria-pressed',String(swatch.dataset.color===color));
 }
 function choose(color){close();paint(color);apply(color)}
 for(const [color,name] of richPalettes[command]){
  const swatch=el('button','rich-color-swatch');
  swatch.type='button';swatch.dataset.color=color;swatch.style.setProperty('--swatch',color);
  swatch.setAttribute('aria-label',label+' '+name);swatch.title=name;
  swatch.onmousedown=e=>e.preventDefault();swatch.onclick=()=>choose(color);panel.append(swatch);
 }
 custom.type='color';custom.defaultValue=initial;custom.setAttribute('aria-label',label+' 직접 선택');
 custom.onchange=()=>choose(custom.value);
 customLabel.append(custom,document.createTextNode('직접 선택'));panel.append(customLabel);
 paint(initial);
 return menu;
}
// The one renderer for saved rich text. Every editor writes at 16px, while reading
// surfaces use larger type, so hand-picked sizes keep their proportion to the body
// text. --rich-base follows the surface, including the reader's own Aa setting.
const richBaseSize=16,richNamedSizes={small:13,medium:16,large:18,'x-large':24,'xx-large':32};
function scaleRichSizes(root){
 for(const el of root.querySelectorAll('[style*="font-size"]')){
  const px=/px$/.test(el.style.fontSize)?parseFloat(el.style.fontSize):richNamedSizes[el.style.fontSize];
  if(px)el.style.fontSize='clamp(14px, calc(var(--rich-base, 1em) * '+px/richBaseSize+'), max(64px, 18vw))';
 }
}
function renderRich(el,text,rich){el.classList.add('rich-render');if(rich){el.replaceChildren(richFragment(rich));scaleRichSizes(el)}else el.textContent=text||'';return el}
function setRichEditor(f,text,rich){const ed=f.querySelector('.rich-editor'),ta=f.elements[f.getAttribute('id').includes('Note')||f.getAttribute('id')==='noteForm'?'text':'content'];ta.value=text||'';if(ed){if(rich)ed.replaceChildren(richFragment(rich));else ed.textContent=text||''}}
// Shared primitives for all rich editors, including the split journal editor.
const richSizes=[10,13,16,18,24,32,48];
function sanitizedRichHtml(html,allowImages=true,journal=false,note=false){const tmp=document.createElement('div');tmp.append(richFragment(html,journal,note));if(!allowImages)tmp.querySelectorAll('img').forEach(img=>img.remove());return tmp.innerHTML}
function richSelection(editors,enabled=()=>true){
 let editor=editors[0],range=null;
 function select(ed){if(editors.includes(ed)){editor=ed;if(range&&(!ed.contains(range.startContainer)||!ed.contains(range.endContainer)))range=null}}
 function save(){const sel=getSelection();if(!sel?.rangeCount)return;const r=sel.getRangeAt(0);for(const ed of editors)if(ed.contains(r.startContainer)&&ed.contains(r.endContainer)){editor=ed;range=r.cloneRange();break}}
 function restore(){
  if(!enabled())return false;
  if(!editor.isConnected||editor.hidden){editor=editors[0];range=null}
  if(!editor.isConnected)return false;
  // Focusing a contenteditable can synchronously fire its selection listeners.
  // Preserve the intended range before focus instead of restoring the new default caret.
  const target=editor;
  let next=range?.cloneRange();
  if(!next||!target.contains(next.startContainer)||!target.contains(next.endContainer)){
   next=document.createRange();next.selectNodeContents(target);next.collapse(false);
  }
  target.focus({preventScroll:true});
  const sel=getSelection();if(!sel||!target.isConnected||!target.contains(next.startContainer)||!target.contains(next.endContainer))return false;
  editor=target;range=next;sel.removeAllRanges();sel.addRange(next);return true
 }
 function bookmark(){
  save();if(!range||!editor.contains(range.startContainer)||!editor.contains(range.endContainer))return null;
  const path=node=>{const result=[];while(node!==editor){const parent=node.parentNode;if(!parent)return null;result.unshift(Array.prototype.indexOf.call(parent.childNodes,node));node=parent}return result};
  return {editor:editors.indexOf(editor),start:path(range.startContainer),end:path(range.endContainer),startOffset:range.startOffset,endOffset:range.endOffset,textLength:editor.textContent.length};
 }
 function restoreBookmark(mark){
  const ed=editors[mark?.editor];if(!ed||ed.hidden||!ed.isConnected||ed.textContent.length!==mark.textLength)return false;
  const resolve=path=>Array.isArray(path)?path.reduce((n,i)=>n?.childNodes[i],ed):null;
  const start=resolve(mark.start),end=resolve(mark.end);if(!start||!end)return false;
  try{const next=document.createRange();next.setStart(start,mark.startOffset);next.setEnd(end,mark.endOffset);editor=ed;range=next;return true}catch{return false}
 }
 return {save,restore,select,bookmark,restoreBookmark,get range(){return range},clear(){range=null;editor=editors[0]}};
}
function richValue(f){const ed=f.querySelector('.rich-editor');if(!ed)return null;const html=sanitizedRichHtml(ed.innerHTML);if(html.length>1500000)throw Error('본문 이미지 용량을 줄여 주세요 (최대 1.5 MB).');return html}
// Apply the shared focus lifecycle to every generic rich-text editor. The inline
// All Lesson Notes workspace already exposes the same control in its page header.
let richWritingFocus=null;
function exitRichWritingFullscreen(form,restore=true){
 if(richWritingFocus&&(!form||richWritingFocus.form===form))richWritingFocus.controller.set(false,restore);
}
function installRichWritingFullscreen(form,wrapper,textarea){
 const heading=make('div','rich-writing-heading');
 for(const node of [...wrapper.childNodes])if(node!==textarea)heading.append(node);
 wrapper.prepend(heading);
 const toggle=button('Full screen','secondary');toggle.dataset.richWritingFocus='';heading.append(toggle);
 const blocked=[];
 const controller=bindStudioWritingFocus(form,toggle,'studio-writing-fullscreen',{onChange:on=>{
  if(on){
   exitRichWritingFullscreen(null,false);
   richWritingFocus={form,controller};
   // Keep the actual form mounted so existing save, file and autosave controls
   // work unchanged, including keyboard focus and private-note dialogs.
   for(let node=form;node&&node!==document.body;node=node.parentElement){
    if(!node.parentElement)break;
    for(const el of node.parentElement.children){
     if(el===node||el.inert||el.matches('dialog,script,style,link,template'))continue;
     el.inert=true;blocked.push(el);
    }
   }
  }else{
   if(richWritingFocus?.form===form)richWritingFocus=null;
   for(const el of blocked.splice(0))el.inert=false;
  }
 }});
}
// Pasted HTML from office apps separates blocks with source newlines, which a
// pre-wrap editor would show as blank lines, and keeps cells only as a table.
function pastedRichHtml(html){
 const source=document.createElement('template');
 source.innerHTML=String(html||'').replace(/^[\s\S]*?<!--StartFragment-->/i,'').replace(/<!--EndFragment-->[\s\S]*$/i,'');
 const root=source.content,blocks='P,DIV,UL,OL,LI,H1,H2,H3,H4,H5,H6,TABLE,THEAD,TBODY,TFOOT,TR,TD,TH,BLOCKQUOTE,PRE,BR';
 const keepsSpace=node=>{
  for(let el=node.parentElement;el;el=el.parentElement){
   const style=el.getAttribute('style')||'';
   if(el.tagName==='PRE'||/white-space(?:-collapse)?\s*:\s*(?:pre|break-spaces|preserve)/i.test(style))return true;
   if(/white-space\s*:\s*(?:normal|nowrap)/i.test(style))return false;
  }
  return false;
 };
 const isBlock=node=>!node||(node.nodeType===1&&node.matches(blocks)),walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),texts=[];
 while(walker.nextNode())texts.push(walker.currentNode);
 for(const text of texts){
  if(keepsSpace(text))continue;
  if(!text.data.trim()&&/[\r\n]/.test(text.data)&&(isBlock(text.previousSibling)||isBlock(text.nextSibling)))text.remove();
  else text.data=text.data.replace(/[ \t\r\n]+/g,' ');
 }
 for(const row of root.querySelectorAll('tr')){
  const line=document.createElement('div');
  [...row.cells].forEach((cell,index)=>{
   if(index)line.append('\t');
   for(const block of cell.querySelectorAll('p,div'))block.replaceWith(...block.childNodes);
   line.append(...cell.childNodes);
  });
  row.replaceWith(line);
 }
 const result=make('div');result.append(richFragment(source.innerHTML));return result.innerHTML;
}
// The browser's insertText rebuilds the page once per line, so long pasted text took
// seconds. Insert the lines together, keeping the formatting at the caret.
function insertPlainText(text){
 const lines=String(text||'').replace(/\r\n?/g,'\n').split('\n'),at=()=>{const node=getSelection().anchorNode;return node?.nodeType===1?node:node?.parentElement};
 const editor=at()?.closest('[contenteditable=true]');
 if(lines.length<3||!editor||at().closest('li')){document.execCommand('insertText',false,text);return}
 // A leading line break only starts the next line.
 if(!lines[0])document.execCommand('insertText',false,lines.shift()+'\n');
 const keepSpaces=/pre|break-spaces/.test(getComputedStyle(editor).whiteSpace),chain=[];
 for(let el=at();el&&el!==editor&&!/^(DIV|P|H[1-6]|BLOCKQUOTE)$/.test(el.tagName);el=el.parentElement)chain.push(el);
 const row=line=>{
  const block=make('div');
  if(!line){block.append(make('br'));return block}
  let node=document.createTextNode(keepSpaces?line:line.replace(/^ | $/g,'\u00a0').replace(/ {2}/g,' \u00a0'));
  for(const el of chain){const copy=el.cloneNode(false);copy.append(node);node=copy}
  block.append(node);return block;
 };
 document.execCommand('insertHTML',false,lines.map(line=>row(line).outerHTML).join(''));
}
// Keep the writing line above a sticky save bar or an on-screen keyboard.
function followRichCaret(ed,form){
 const selection=getSelection();
 if(document.activeElement!==ed||!selection.rangeCount||!selection.isCollapsed)return;
 const range=selection.getRangeAt(0);
 if(!ed.contains(range.startContainer))return;
 const node=range.startContainer,child=node.nodeType===1?node.childNodes[range.startOffset]||node.lastChild:null;
 const target=child?.nodeType===1?child:node.nodeType===1?node:node.parentElement;
 const caret=range.getClientRects()[0]||(target===ed?null:target.getBoundingClientRect());
 if(!caret)return;
 const viewport=window.visualViewport,actions=form.querySelector('.lesson-note-actions');
 let bottom=(viewport?.offsetTop||0)+(viewport?.height||innerHeight),scroller=null;
 if(actions&&getComputedStyle(actions).position==='sticky')bottom=Math.min(bottom,actions.getBoundingClientRect().top);
 for(let el=ed;el&&el!==document.body;el=el.parentElement){
  if(el.scrollHeight>el.clientHeight+1&&/auto|scroll/.test(getComputedStyle(el).overflowY)){scroller=el;bottom=Math.min(bottom,el.getBoundingClientRect().bottom);break}
 }
 const hidden=caret.bottom+32-bottom;
 if(hidden>0)(scroller||window).scrollBy({top:Math.ceil(hidden),behavior:'instant'});
}
const noteRichForms=new Set(['noteForm','inlineNoteForm']);
const noteFontSizes=[12,14,16,18,20,24,28,32,40,48,60,72,96,120,144];
function installRich(id,name){
 const f=$('#'+id),ta=f.elements[name],ed=make('div','rich-editor'),bar=make('div','rich-toolbar'),lesson=noteRichForms.has(id);
 ed.contentEditable='true';ed.spellcheck=true;ed.lang='en';ed.setAttribute('role','textbox');ed.setAttribute('aria-multiline','true');ed.setAttribute('aria-label','본문 편집');
 ta.hidden=true;ta.style.display='none';ta.required=false;
 const label=ta.closest('label'),wrapper=make('div',label.className);
 while(label.firstChild)wrapper.append(label.firstChild);label.replaceWith(wrapper);
 if(id!=='inlineNoteForm')installRichWritingFullscreen(f,wrapper,ta);
 ta.before(bar,ed);
 const selection=richSelection([ed]),saveSelection=selection.save;
 for(const event of ['focus','blur','keyup','mouseup','touchend'])ed.addEventListener(event,saveSelection);
 let markerSize=16;
 // The browser's native fontSize command supports 1–7, including the typing
 // style at a collapsed caret. Convert its temporary size-7 marker to px.
 function normalizeFontSize(){
  for(const marker of ed.querySelectorAll('font[size="7"]')){
   marker.style.fontSize=markerSize+'px';marker.removeAttribute('size');
  }
 }
 function sync(){normalizeFontSize();ta.value=ed.innerText.trim()||(ed.querySelector('img')?'[이미지]':'');saveSelection()}
 // Formatting chosen before typing exists only in the browser's typing style, which
 // is lost whenever focus or the selection is restored (size menu, next button, tap).
 // Remember it for this caret and put it back until the first character is typed.
 const toggles=new Set(['bold','italic','underline']),typing=new Map();
 let typingAt=null;
 function clearTyping(){typing.clear();typingAt=null}
 function atTypingCaret(){
  const r=selection.range;
  if(!typingAt||!r?.collapsed)return false;
  if(r.startContainer===typingAt.startContainer&&r.startOffset===typingAt.startOffset)return true;
  // A tap can describe the same spot through the text node or its parent.
  const block=node=>(node.nodeType===1?node:node.parentElement).closest('div,p,li,h1,h2,h3,h4,blockquote');
  if(!ed.contains(typingAt.startContainer)||block(r.startContainer)!==block(typingAt.startContainer))return false;
  const between=document.createRange();between.setStart(typingAt.startContainer,typingAt.startOffset);between.setEnd(r.startContainer,r.startOffset);
  if(between.collapsed){between.setStart(r.startContainer,r.startOffset);between.setEnd(typingAt.startContainer,typingAt.startOffset)}
  return !between.toString()&&!between.cloneContents().querySelector('br,img');
 }
 function runFormat(cmd,val){
  if(cmd!=='fontSize'){document.execCommand(cmd,false,val);return}
  markerSize=val;
  // A presentational FONT marker is stable across browser CSS-mode settings.
  const cssMode=document.queryCommandState('styleWithCSS');
  document.execCommand('styleWithCSS',false,false);
  document.execCommand('fontSize',false,'7');normalizeFontSize();
  if(cssMode)document.execCommand('styleWithCSS',false,true);
 }
 function applyTyping(){
  for(const [cmd,val] of typing)if(!toggles.has(cmd)||document.queryCommandState(cmd)!==val)runFormat(cmd,val);
 }
 function command(cmd,val){if(!selection.restore())return;clearTyping();document.execCommand(cmd,false,val);sync()}
 function format(cmd,val){
  if(!selection.restore())return;
  const caret=selection.range.collapsed;
  if(!caret||!atTypingCaret())clearTyping();
  applyTyping();runFormat(cmd,val);
  if(caret){typing.set(cmd,toggles.has(cmd)?document.queryCommandState(cmd):val);typingAt=selection.range.cloneRange()}
  sync();
 }
 function keepTyping(){
  if(!typing.size)return;
  saveSelection();
  if(atTypingCaret())applyTyping();else clearTyping();
 }
 ed.addEventListener('input',e=>{
  if(!typing.size)return;
  if(/^insert(Paragraph|LineBreak)$/.test(e.inputType||'')){saveSelection();typingAt=selection.range?.cloneRange()||null;applyTyping()}
  else if(e.inputType&&!/^format/.test(e.inputType))clearTyping();
 });
 const rows=richToolRows(bar);
 function tool(label,cmd,aria,value,row=rows.format){
  const b=button(label,'secondary',()=>(toggles.has(cmd)?format:command)(cmd,value));
  b.onmousedown=e=>{saveSelection();e.preventDefault()};b.setAttribute('aria-label',aria);
  row.append(b);return b;
 }
 for(const [label,cmd,aria] of [['B','bold','굵게'],['I','italic','기울임'],['U','underline','밑줄']]){
  const b=tool(label,cmd,aria);b.dataset.richMark=cmd;
 }
 const fonts=make('select');fonts.setAttribute('aria-label','글꼴');
 const defaultFont=new Option('기본 글꼴 · 고운돋움','',true,true);defaultFont.disabled=true;fonts.add(defaultFont);
 for(const font of richFonts.slice(0,7))fonts.add(new Option(richFontLabel(font),font));
 fonts.onmousedown=saveSelection;fonts.onchange=()=>format('fontName',fonts.value);rows.primary.append(fonts);
 const presets=lesson?noteFontSizes:richSizes,sizes=make('select');
 sizes.setAttribute('aria-label','글씨 크기');sizes.classList.add('note-font-preset');
 for(const n of presets)sizes.add(new Option(n+' px',String(n)));
 sizes.value='16';sizes.selectedOptions[0].defaultSelected=true;
 function showSize(size){
  sizes.querySelector('[data-custom-size]')?.remove();
  if(!presets.includes(size)){const option=new Option(size+' px',String(size));option.dataset.customSize='';sizes.add(option)}
  sizes.value=String(size);
 }
 function applySize(value){
  showSize(Number(value));format('fontSize',Number(value));
 }
 // Show the size at the caret, so an earlier choice is not mistaken for this word's.
 function readSize(){
  if(typing.has('fontSize'))return;
  let node=selection.range?.startContainer;
  if(!node||!ed.contains(node))return;
  for(;node&&node!==ed;node=node.parentNode){
   const size=node.nodeType===1&&/px$/.test(node.style.fontSize)?Math.round(parseFloat(node.style.fontSize)):0;
   if(size){showSize(size);return}
  }
  showSize(richBaseSize);
 }
 sizes.onmousedown=saveSelection;sizes.onchange=()=>applySize(sizes.value);rows.primary.append(sizes);
 if(lesson){
  for(const [label,cmd,aria,icon] of [['•','insertUnorderedList','Bulleted list','list'],['1.','insertOrderedList','Numbered list','list-ordered']]){
   const b=tool(label,cmd,aria);studyIcon(b,icon);
  }
 }
 for(const [label,cmd,aria] of [['↶','undo','Undo'],['↷','redo','Redo']])studyIcon(tool(label,cmd,aria,undefined,rows.primary),cmd);
 const color=(label,cmd,initial)=>richColorTool({label,command:cmd,initial,save:saveSelection,apply:value=>format(cmd,value)});
 const marks=[color('글자 색상','foreColor','#332b3e')];
 if(lesson||['materialNoteForm','studentNoteForm'].includes(id))marks.push(color('형광펜 색상','hiliteColor','#fff1a8'));
 rows.format.querySelector('[data-rich-mark=underline]').after(...marks);
 const file=StudioPhoto.createInput(),imgBtn=button('이미지 삽입','secondary',()=>{saveSelection();file.click()});
 rows.format.append(imgBtn,file);
 let photoVersion=0;
 async function insertImage(blob){
  const version=++photoVersion;
  try{
   // Phone photos exceed the inline budget, so notes compress them on the device.
   const url=id==='studentNoteForm'?await StudioPhoto.journalImage(blob):await StudioPhoto.read(blob,'rich');
   if(version===photoVersion&&ed.isConnected)command('insertImage',url);
  }catch(err){if(version===photoVersion&&ed.isConnected)studioProblem(err.message)}
 }
 file.onchange=()=>{const [photo]=StudioPhoto.takeFiles(file);if(photo)void insertImage(photo)};
 // Office apps also put a picture of copied text on the clipboard; prefer the text.
 function insertClipboard({html='',text='',image=null}){
  if(image&&!text.trim()){void insertImage(image);return}
  const rich=!html?'':id==='studentNoteForm'&&/<table/i.test(html)?sanitizedRichHtml(html,true,false,true):pastedRichHtml(html);
  if(rich)command('insertHTML',rich);else if(text&&selection.restore()){clearTyping();insertPlainText(text);sync()}
  requestAnimationFrame(()=>followRichCaret(ed,f));
 }
 ed.addEventListener('paste',e=>{
  e.preventDefault();saveSelection();
  const image=[...e.clipboardData.items].find(i=>i.kind==='file'&&i.type.startsWith('image/'));
  insertClipboard({html:e.clipboardData.getData('text/html'),text:e.clipboardData.getData('text/plain'),image:image?.getAsFile()});
 });
 ed.addEventListener('input',e=>{if(/^insert/.test(e.inputType||''))requestAnimationFrame(()=>followRichCaret(ed,f))});
 window.visualViewport?.addEventListener('resize',()=>followRichCaret(ed,f));
 if(lesson){
  const zoom=make('select','note-editor-zoom');zoom.setAttribute('aria-label','화면 확대');zoom.title='화면만 확대해요. 글씨 크기는 바뀌지 않아요.';
  for(const n of [75,100,125,150,175,200])zoom.add(new Option('화면 '+n+'%',String(n)));
  zoom.value='100';zoom.selectedOptions[0].defaultSelected=true;zoom.onchange=()=>{for(const opt of zoom.options)opt.defaultSelected=opt.value===zoom.value;ed.style.setProperty('--note-editor-zoom',String(Number(zoom.value)/100));};
  rows.format.append(zoom);
  // Phones keep one row of everyday tools; this button opens the rest.
  const allTools=make('button','note-more-tools','Aa');allTools.type='button';allTools.title='글자 도구 더보기';allTools.setAttribute('aria-label',allTools.title);
  allTools.setAttribute('aria-expanded','false');allTools.onmousedown=e=>e.preventDefault();
  allTools.onclick=()=>allTools.setAttribute('aria-expanded',String(bar.toggleAttribute('data-all-tools')));
  rows.format.append(allTools);
  bar.classList.add('note-writing-toolbar');bar.setAttribute('role','group');bar.setAttribute('aria-label','Text formatting');
 }
 for(const event of ['input','keyup','mouseup','touchend'])ed.addEventListener(event,sync);
 for(const event of ['keyup','mouseup','touchend'])ed.addEventListener(event,()=>{keepTyping();readSize()});
 f.addEventListener('reset',()=>{photoVersion++;clearTyping();showSize(richBaseSize);ed.replaceChildren();selection.clear()});
 f.addEventListener('submit',sync,true);studyIcon(imgBtn,'image',imgBtn.textContent);
 if(id!=='inlineNoteForm')wrapStudyEditingToolbar(bar);
}
// Static teacher forms are mounted by initializeTeacherEditors after session verification.
function studioCopyright(){return '© '+new Date().getFullYear()+' Blissful English Studio. All rights reserved. (Original studio materials only.) 원문 링크 공유 허용 · 무단 복제 및 재배포 금지.'}
function studioCopyrightLine(){return make('p','tiny studio-rights-notice',studioCopyright())}
function socialURL(p,page,source){const u=new URL(config.shareOrigin||'https://blissful-english-studio.com');if(!config.shareOrigin&&!local&&location.protocol==='https:'&&!location.pathname.startsWith('/review'))u.host=location.host;u.pathname='/public/'+(page==='board'?'student-board':'beatitudes')+'/'+encodeURIComponent(p.id);if(source){u.searchParams.set('utm_source',source);u.searchParams.set('utm_medium','social')}return u.href}
function socialShareable(p,page){return !config.review&&!location.pathname.startsWith('/review')&&p.shareable!==false&&p.shareable!==0&&(page==='board'?p.visibility==='public':p.published===true)}
async function socialCopy(text){try{await copyStudioText(text);return true}catch{prompt('복사해 주세요',text);return false}}
function socialOpen(url){window.open(url,'_blank','noopener,noreferrer')}
let socialKakaoPromise;
async function socialKakao(p,page){const url=socialURL(p,page,'kakao');try{if(!socialKakaoPromise)socialKakaoPromise=(async()=>{const cfg=await fetch('/api/social-share/config').then(r=>r.json());if(!cfg.kakao_key)return false;if(!window.Kakao){await new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='https://t1.kakaocdn.net/kakao_js_sdk/2.8.5/kakao.min.js';s.integrity='sha384-v6JKY3z4FUkWq21oZDHZe74YvuPk/WUrVLrDHTBojHXClOSa3iXy7sCXPY1jkFbj';s.crossOrigin='anonymous';s.onload=resolve;s.onerror=reject;document.head.append(s)})}if(!Kakao.isInitialized())Kakao.init(cfg.kakao_key);return true})();if(await socialKakaoPromise){Kakao.Share.sendScrap({requestUrl:url});return}}catch{socialKakaoPromise=null}try{if(navigator.share){await navigator.share({title:p.title,url});return}}catch(e){if(e.name==='AbortError')return}await socialCopy(url);studioToast('카카오톡 채팅창에 복사한 링크를 붙여넣어 주세요.');}
function socialDialog(title){
 document.getElementById('socialStudioDialog')?.remove();
 const d=make('dialog'),top=make('div','month'),heading=make('h2','',title);
 d.id='socialStudioDialog';
 heading.id='socialStudioTitle';
 d.setAttribute('aria-labelledby',heading.id);
 d.style.width='min(780px,calc(100% - 28px))';
 top.append(heading,button('닫기','secondary',()=>d.close()));
 d.append(top);
 showTemporaryDialog(d);
 return d;
}
// White glyphs on each service's own color, 24 × 24.
const socialGlyphs={
 instagram:'M8 3h8a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5V8a5 5 0 0 1 5-5ZM12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8ZM17.2 6.7v.1',
 kakao:'M12 4C6.900 4 2.800 7.200 2.800 11.200c0 2.600 1.700 4.800 4.300 6.100l-.9 3.300c-.1.3.2.5.5.3l3.900-2.600c.5.1.9.1 1.400.1 5.100 0 9.200-3.200 9.200-7.200S17.100 4 12 4Z',
 naver:'M14.850 12.560 8.920 4H4v16h5.150v-8.560L15.080 20H20V4h-5.150Z',
 threads:'M18.263 11.097c-.03-3.486-1.920-5.586-5.111-5.586-2.130 0-3.922.963-4.863 2.499l2.062 1.438c.535-.843 1.272-1.543 2.628-1.543 1.528 0 2.318.85 2.544 2.431a15 15 0 0 0-2.236-.173c-4.125 0-6.068 1.867-6.068 4.336s1.943 3.990 4.804 3.990c3.139 0 5.013-2.115 5.781-4.735.798.361 1.348 1.204 1.348 2.470 0 3.387-3.907 5.232-7.220 5.232-4.885 0-8.077-3.207-8.077-8.424 0-6.392 4.223-10.487 9.900-10.487 3.808 0 5.690 1.671 6.970 3.914l2.108-1.475C21.440 2.078 18.331 0 13.663 0 6.227 0 1.168 5.277 1.168 12.934c0 7 4.953 11.066 10.856 11.066 4.878 0 9.809-2.846 9.809-7.716 0-2.545-1.460-4.231-3.569-5.187m-6.330 4.855c-1.077 0-2.026-.512-2.026-1.453 0-1.483 1.822-1.934 3.606-1.934.678 0 1.340.045 1.927.173-.422 1.927-1.671 3.215-3.508 3.214Z',
 facebook:'M13.500 22v-8h3l.6-3.800h-3.600V8c0-1.100.5-2 2-2h1.700V2.700C16.500 2.600 15.600 2.500 14.700 2.500c-3 0-4.900 1.800-4.900 5.100v2.600H6.500V14h3.300v8Z',
 x:'M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 13.343L.258 24H2.330l8.016-9.318L16.749 24h6.993Zm-2.837 3.299-.929-1.329L3.076 1.560h3.182l5.965 8.532.929 1.329 7.754 11.090h-3.182Z',
 save:'M12 3v12M7 10.500l5 5l5-5M4 20h16',
 more:'M12 15V3M7.500 7L12 2.500L16.500 7M6 11H5v10h14V11h-1',
 copy:'M9 8h11v13H9ZM15 8V3H4v13h5'
};
function socialIconButton(kind,name,label,fn){
 const control=button('','secondary social-share-icon',fn),tile=make('span','social-share-tile');
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');path.setAttribute('d',socialGlyphs[kind]);icon.append(path);
 tile.dataset.service=kind;tile.append(icon);control.append(tile,make('span','',name));
 control.setAttribute('aria-label',label);control.title=label;return control;
}
function openShareDialog(p,page){
 const d=socialDialog('공유하기'),actions=make('div','social-share-grid'),status=make('p','tiny social-share-status');
 status.setAttribute('role','status');d.append(make('p','sub',p.title),actions,status);
 const add=(kind,name,fn,label=name)=>actions.append(socialIconButton(kind,name,label,fn)),url=source=>socialURL(p,page,source);
 const copy=async text=>{if(await socialCopy(text))status.textContent='복사했어요.'};
 const photos=photoShare(p,status),pictures=photos.total>0&&photos.supported();
 // Instagram takes the pictures as a post. Without pictures, or where files cannot be shared, it gets the link.
 add('instagram','Instagram',pictures?()=>void photos.share():async()=>{
  if(await socialCopy(url('instagram')))status.textContent='링크를 복사했어요. 인스타그램 스토리 링크 스티커 또는 메시지에 붙여넣어 주세요.';
 },pictures?'Instagram · 사진으로 공유':'Instagram · 링크 복사');
 if(photos.total)add('save','사진 저장',()=>void photos.save());
 add('kakao','카카오톡',()=>socialKakao(p,page));
 add('naver','네이버 블로그',()=>socialOpen('https://share.naver.com/web/shareView?url='+encodeURIComponent(url('naver'))+'&title='+encodeURIComponent(p.title)));
 add('threads','Threads',()=>socialOpen('https://www.threads.com/intent/post?text='+encodeURIComponent(p.title+'\n'+url('threads'))));
 add('facebook','Facebook',()=>socialOpen('https://www.facebook.com/sharer/sharer.php?u='+encodeURIComponent(url('facebook'))));
 add('x','X',()=>socialOpen('https://twitter.com/intent/tweet?text='+encodeURIComponent(p.title)+'&url='+encodeURIComponent(url('x'))));
 add('more','기타 앱',async()=>{try{if(navigator.share){await navigator.share({title:p.title,url:url()});return}}catch(e){if(e.name==='AbortError')return}await copy(url())},'기타 앱 · 더보기');
 add('copy','링크 복사',()=>copy(p.title+'\n'+url()),'제목 + 링크 복사');
 if(actions.childElementCount%4)actions.classList.add('three');
 status.textContent=!pictures?'공개 게시글의 제목과 원문 링크만 공유합니다.':photos.total>photos.limit
  ?'Instagram을 누르면 사진이 '+photos.limit+'장씩 전달돼요. '+photos.total+'장을 한 게시물로 올리려면 사진 저장 후 인스타그램에서 골라 주세요.'
  :'Instagram을 누르고 공유 창에서 Instagram을 고르면 사진이 게시물로 올라가요.';
 if(pictures)photos.prepare();
}
// The share window copies the link too, so a row short of room leaves that button out.
function shareControls(p,page,{copy=true}={}){
 if(!socialShareable(p,page))return [];
 if(window.studioSampleSession)return [button('SNS 공유','secondary',()=>studioToast('샘플 공유를 완료했어요. 외부로 전송되지 않아요.'))];
 return [...copy?[button('링크 복사','secondary',()=>socialCopy(socialURL(p,page)))]:[],button('공유','secondary',()=>openShareDialog(p,page))];
}
function socialB64(blob){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(blob)})}
function previewImages(p){const images=[];if(p.rich){const fragment=richFragment(p.rich);for(const img of fragment.querySelectorAll('img'))images.push(img.src)}const a=p.attachment,ext=a?.name?.match(/\.(png|jpe?g)$/i)?.[1]?.toLowerCase();if(ext&&typeof a.data==='string'&&a.data.length<=STUDIO_UPLOAD_ENCODED&&/^[A-Za-z0-9+/=]+$/.test(a.data))images.push('data:image/'+(ext==='png'?'png':'jpeg')+';base64,'+a.data);return [...new Set(images)]}
function mediaPreviewFrame(media,p,source,playNow=false){const iframe=make('iframe',media.vertical?'daily-vertical':'');const url=new URL(media.embed);if(source==='TikTok')url.searchParams.set('autoplay','0');if(source==='YouTube')url.searchParams.set('autoplay',playNow?'1':'0');iframe.src=url.href;iframe.title=(p.title||source)+' · '+source+' 미리보기';iframe.loading='lazy';iframe.referrerPolicy='strict-origin-when-cross-origin';iframe.allow=(playNow?'autoplay; ':'')+'encrypted-media; fullscreen; picture-in-picture; clipboard-write';iframe.allowFullscreen=true;if(media.vertical){const frame=make('div','media-frame-compact');frame.append(iframe);return frame}return iframe}
function postContentLayout(body,media,headings=[]){const layout=make('div','post-content-layout'),left=make('div','post-text-column'),images=make('div','post-media-preview post-inline-previews');left.append(...headings,body);for(const img of Array.from(media.children)){if(img.tagName==='IMG')images.append(img)}if(images.childElementCount)left.append(images);layout.append(left);if(media.childElementCount){layout.classList.add('has-link-preview');media.classList.add('post-link-column');layout.append(media)}return layout}
function postMedia(p,includeLinks=true){const wrap=make('div','post-media-preview');for(const src of previewImages(p)){const img=make('img');img.src=src;img.alt='게시글 이미지 미리보기';img.loading='lazy';img.decoding='async';if(p.rich&&p.rich.includes(src))img.classList.add('inline-image-preview');wrap.append(img)}let media=null,source='';if(p.source&&p.url){try{media=dailyMediaInfo(p.source,p.url);source=p.source}catch{}}else if(includeLinks){for(const url of String(p.content||'').match(/https:\/\/[^\s<>"']+/g)||[]){for(const candidate of ['YouTube','Instagram','TikTok']){try{media=dailyMediaInfo(candidate,url.replace(/[.,)]+$/,''));source=candidate;break}catch{}}if(media?.embed)break}}if(media?.embed){const m=make('div','media-thumb');const link=newTabLink(media.url,source+'에서 원본 보기 ↗','');if(source==='YouTube'){const id=media.embed.split('/').pop();const cover=button('','media-cover',()=>cover.replaceWith(mediaPreviewFrame(media,p,source,true)));cover.setAttribute('aria-label',source+' 영상 재생: '+(p.title||''));const img=make('img');img.src='https://i.ytimg.com/vi/'+id+'/hqdefault.jpg';img.alt='YouTube 영상 미리보기';img.loading='lazy';img.decoding='async';const icon=make('span','media-play-icon','▶');icon.setAttribute('aria-hidden','true');cover.append(img,icon);img.onerror=()=>{if(cover.parentNode)cover.replaceWith(mediaPreviewFrame(media,p,source))};m.append(cover)}else{m.append(mediaPreviewFrame(media,p,source))}m.append(link);wrap.append(m)}return wrap}
function canManagePosts(){return !!admin&&!student&&!config.review}
function syncInlineEditors(){for(const shortcut of [$('#dailyTopActions')])if(shortcut)shortcut.hidden=!canManagePosts();for(const id of ['inlineBoardEditor','inlineDailyEditor']){const el=$('#'+id);if(!el)continue;if(!canManagePosts()&&(postEditorActive(id)||postEditorDirty(id)||el.open)){if(id==='inlineBoardEditor')resetBoardEditor();else dailyAdminReset();}el.hidden=!canManagePosts()||postEditorActive(id);if(!canManagePosts())el.open=false;}for(const id of ['boardError','boardStatus','dailyAdminStatus']){const el=$('#'+id);if(el)el.hidden=!canManagePosts();}}
const postEditors={};
// Reuse the existing post-editor registry to protect drafts during list rendering and navigation.
function postEditorSnapshot(e){return JSON.stringify([Array.from(e.form.elements).filter(x=>x.name&&!['submit','button','reset'].includes(x.type)).map(x=>[x.name,x.type==='file'?attachmentFields.get(x)?.snapshot()??Array.from(x.files||[],f=>[f.name,f.size,f.lastModified]):['checkbox','radio'].includes(x.type)?x.checked:x.value]),e.form.querySelector('.rich-editor')?.innerHTML||''])}
function markPostEditorClean(id){const e=postEditors[id];if(e)e.baseline=postEditorSnapshot(e)}
function postEditorDirty(id){const e=postEditors[id];return !!e&&e.baseline!==postEditorSnapshot(e)}
function canReplacePostEditor(id){const e=postEditors[id];if(!e||!canManagePosts())return true;if(e.saving)return false;return !postEditorDirty(id)||confirm('저장하지 않은 게시글 변경사항을 버릴까요?')}
function preservePostEditor(id){const e=postEditors[id];if(!e)return;if(!canManagePosts()){if(e.card||e.el.open||postEditorDirty(id)){if(id==='inlineBoardEditor')resetBoardEditor();else dailyAdminReset()}return}if(e.card){restorePostEditor(id);e.el.open=true}}
function allowCommunityNavigation(){for(const id of Object.keys(postEditors))if(!canReplacePostEditor(id))return false;for(const id of Object.keys(postEditors)){if(postEditorDirty(id)||postEditors[id].card||postEditors[id].el.open){if(id==='inlineBoardEditor')resetBoardEditor();else dailyAdminReset()}}return true}
window.addEventListener('beforeunload',event=>{if(canManagePosts()&&Object.keys(postEditors).some(id=>postEditors[id].saving||postEditorDirty(id))){event.preventDefault();event.returnValue=''}});

function installInlineEditor(formId,hostId,editorId,statusIds){const form=$('#'+formId),host=$('#'+hostId),el=make('details','inline-board-editor');el.id=editorId;el.hidden=true;el.append(make('summary','','＋ 새 게시글 작성'),form);host.before(el);const statuses=statusIds.map(id=>$('#'+id)).filter(Boolean);for(const status of statuses)host.before(status);postEditors[editorId]={form,host,el,statuses,card:null,saving:false};markPostEditorClean(editorId);if(editorId==='inlineDailyEditor'){const top=make('div','daily-studio-shortcut');top.id='dailyTopActions';top.hidden=true;top.append(button('＋ 새 게시글 작성','secondary',()=>{if(!canManagePosts())return;if(!canReplacePostEditor(editorId))return;dailyAdminReset();el.open=true;el.scrollIntoView({block:'start',behavior:'smooth'});}));$('#dailyFeed > .month').append(top);}return el}
function postEditorActive(id){return !!postEditors[id]?.card}
function restorePostEditor(id){const e=postEditors[id];if(!e||!e.card)return;e.el.append(e.form);for(const status of e.statuses)e.host.before(status);e.card.classList.remove('post-editing');e.card.querySelector('.post-edit-heading')?.remove();e.card=null;e.el.hidden=!canManagePosts();e.el.open=false;}
function placePostEditor(id,card){const e=postEditors[id];if(!card){e.el.open=true;return;}e.card=card;e.el.open=false;e.el.hidden=true;card.classList.add('post-editing');const title=make('h3','post-edit-heading','게시글 수정');card.append(title,e.form,...e.statuses);}

let manualSeq=0,manualYear,manualMonth,manualOrderRows=[];
function renderManualCalendar(){
 const f=$('#manualForm'),min=today(),chosen=f.elements.date.value||min;
 if(manualYear==null){[manualYear,manualMonth]=chosen.split('-').map(Number);manualMonth--}
 renderBookingMonth({
  grid:$('#manualCalendar'),heading:$('#manualMonth'),prev:$('#manualPrev'),next:$('#manualNext'),
  year:manualYear,month:manualMonth,chosen,min,max:homeLimit(),
  select(date){f.elements.date.value=date;renderManualCalendar();refreshManualSlots()}
 });
}
// A student with no usable pass at all is booked without one; otherwise the pass is used.
// A returned half counts only for the lesson length it fits.
function manualWithoutPass(target,lesson=0,orders=manualOrderRows){
 return !!target&&!target.invited_pending&&![25,50,100].some(n=>manualPassCount(target,n,0,orders)>=1)&&
  !(lesson&&manualLeftover(target,lesson,0,orders));
}
function manualLeftover(target,lesson,until=0,orders=manualOrderRows){
 return orders.find(o=>o.student_id===target.id&&activePass(o)&&expiryMillis(o)>=until&&leftoverShare(o,lesson));
}
function manualPassLabel(target,n,orders=manualOrderRows){
 const {orders:[part],units}=lessonOrders(orders.filter(o=>o.student_id===target.id&&activePass(o)),n);
 return units&&units<1?part.duration+'분권 '+units+'회':manualPassCount(target,n,0,orders)+'회';
}
function renderManualDurations(){
 const f=$('#manualForm'),el=$('#manualDurations'),target=currentManagedStudent();
 el.replaceChildren();
 if(!target||f.dataset.owner!==target.id)return;
 const invited=!!target.invited_pending,reserve=f.querySelector('button[type=submit]');
 const counts=[25,50,100].map(n=>({n,count:manualPassBalance(target,n)})).filter(r=>r.count>0);
 const availableCounts=counts.filter(r=>r.count>=1);
 if(!availableCounts.some(r=>r.n===Number(f.elements.duration.value)))f.elements.duration.value=availableCounts.length?String(availableCounts[0].n):'';
 const passless=manualWithoutPass(target,Number(f.elements.duration.value));
 reserve.textContent=invited?'Reserve for invitee':passless?'Reserve without pass':'Reserve with pass';
 reserve.title=invited?'Reserve for invited student':passless?'Reserve without using a pass':'Reserve using student’s pass';
 for(const {n,count} of counts){
  const b=button('','choice duration-'+n+(Number(f.elements.duration.value)===n?' active':''),()=>{
   if(!isManagedStudent(target.id))return;
   f.elements.duration.value=String(n);renderManualDurations();refreshManualSlots();
  });
  b.append(make('b','',n+' min'),make('small','',invited?'임시 예약':manualWithoutPass(target,n)?'수강권 없이':manualPassLabel(target,n)));
  b.disabled=count<1;
  b.setAttribute('aria-pressed',String(Number(f.elements.duration.value)===n));
  el.append(b);
 }
}

function manualPassBalance(target,duration,until=0){
 if(target.invited_pending||manualWithoutPass(target,duration))return 1;
 const count=manualPassCount(target,duration,until);
 return count<1&&manualLeftover(target,duration,until)?1:count;
}
function manualPassCount(target,duration,until=0,orders=manualOrderRows){
 return orders.filter(o=>o.student_id===target.id&&Number(o.duration)===duration&&activePass(o)&&expiryMillis(o)>=until)
  .reduce((sum,o)=>sum+Number(o.remaining),0);
}

async function refreshManualSlots(){
 const f=$('#manualForm'),el=$('#manualSlots'),hint=$('#manualSlotHint'),seq=++manualSeq,submit=f.querySelector('button[type=submit]');
 f.elements.start.value='';el.replaceChildren();submit.disabled=true;
 const d=f.elements.date.value,n=Number(f.elements.duration.value),target=currentManagedStudent();
 $('#manualSlotTitle').textContent=d?pretty(d)+' · '+dateAvailability(d):'날짜 선택';
 showModeLocation(f,d);
 if(!d||!target||target.id!==f.dataset.owner){hint.textContent='날짜와 학생을 선택해 주세요.';return}
 if(![25,50,100].includes(n)||manualPassBalance(target,n)<1){hint.textContent='예약 가능한 잔여 수강권이 없습니다.';return}
 const current=()=>seq===manualSeq&&isManagedStudent(target.id)&&target.id===f.dataset.owner;
 hint.textContent='가능한 시간을 불러오는 중…';
 try{
  const times=local?available(d,n,load(),0).filter(t=>manualPassBalance(target,n,seoulLessonMillis(d,t)+n*60000)>=1)
   :(await api('admin/manual-slots?'+new URLSearchParams({date:d,duration:n,owner:target.id}))).slots;
  if(!current())return;
  el.className='slots slot-duration-'+n;
  const starts=new Set(times),cells=new Set(times);
  for(const t of times)for(let m=mins(t)+30;m<mins(t)+n;m+=30)cells.add(hm(m));
  function paint(t){
   const from=t?mins(t):-1,end=from+n;
   paintBookingSlotRange(el,starts,t,n);
   hint.textContent=t?'선택한 수업 시간: '+labelTime(t)+' – '+labelTime(hm(end))+' ('+n+'분)':times.length?'시작 시간을 선택해 주세요.':'예약 가능한 시간이 없거나 사용 가능한 수강권이 없습니다.';
   submit.disabled=!t;
  }
  for(const t of [...cells].sort()){
   const isStart=starts.has(t),b=button(labelTime(t),'slot'+(!isStart?' continuation-slot':''),()=>{
    if(!isStart||!current())return;
    f.elements.start.value=t;paint(t);
   });
   b.dataset.time=t;b.disabled=!isStart;
   b.setAttribute('aria-label',labelTime(t)+(isStart?' 시작 · '+labelTime(hm(mins(t)+n))+' 종료':' · 수업 구간'));el.append(b);
  }
  paint('');
 }catch(e){if(current())hint.textContent=e.message}
}
{const f=$('#manualForm'),date=f.elements.date,start=f.elements.start,duration=f.elements.duration;start.type='hidden';start.required=false;start.closest('label').hidden=true;date.type='hidden';date.closest('label').hidden=true;duration.closest('label').hidden=true;const submit=f.querySelector('button[type=submit]');submit.classList.add('manual-submit');const owner=make('p','manual-owner');owner.id='manualOwner';const dur=make('div','manual-duration-choices');dur.id='manualDurations';const grid=make('div','manual-picker-grid'),left=make('div'),right=make('div'),month=make('div','month'),prev=button('‹','arrow',()=>move(-1)),next=button('›','arrow',()=>move(1)),title=make('b');prev.id='manualPrev';next.id='manualNext';prev.setAttribute('aria-label','Previous month');next.setAttribute('aria-label','Next month');title.id='manualMonth';month.append(prev,title,next);const cal=make('div','calendar');cal.id='manualCalendar';left.append(month,cal);const st=make('b','manual-date-label');st.id='manualSlotTitle';const hint=make('p','tiny manual-slot-info');hint.id='manualSlotHint';hint.setAttribute('aria-live','polite');const slots=make('div','slots');slots.id='manualSlots';right.append(st,hint,slots);grid.append(left,right);const passToolbar=make('div','manual-pass-toolbar');const adjustButton=button('수강권 조정','secondary',openPassAdjustment);adjustButton.id='adminPassAdjustOpen';passToolbar.append(make('span','','학생 잔여 수강권'),dur,adjustButton);submit.before(owner,passToolbar,grid);date.value=today();function move(delta){const d=new Date(manualYear,manualMonth+delta,1);manualYear=d.getFullYear();manualMonth=d.getMonth();renderManualCalendar()}date.onchange=()=>{[manualYear,manualMonth]=date.value.split('-').map(Number);manualMonth--;renderManualCalendar();refreshManualSlots()};duration.onchange=()=>{renderManualDurations();refreshManualSlots()};f.addEventListener('reset',()=>setTimeout(()=>{date.value=today();manualYear=null;renderManualCalendar();renderManualDurations();refreshManualSlots()},0));const details=f.closest('details'),tools=$('#extraTeacherForms');details.open=true;tools.prepend(details);const note=$('#noteForm').closest('details');note.open=false;note.classList.add('legacy-note-editor');const toolsCard=tools.closest('.card');toolsCard.id='adminStudentToolsCard';$('#adminStudentDetails').after(toolsCard);const below=make('div');below.id='adminScheduleBelow';$('#adminSelectedStudent').append(below);const adjust=$('#adjustForm'),oldAdjust=adjust.closest('details'),dialog=studioFormDialog('adminPassAdjustDialog','adminPassAdjustHeading');const head=make('div','month'),heading=make('h2','','수강권 조정');heading.id='adminPassAdjustHeading';head.append(heading,button('닫기','secondary',()=>dialog.close()));const target=make('p','sub');target.id='adminPassAdjustOwner';const msg=make('p','message');msg.id='adminPassAdjustStatus';msg.setAttribute('role','status');adjust.elements.duration.closest('label').firstChild.textContent='수강권 종류';dialog.append(head,target,adjust,make('p','tiny','수강권 조정은 결제 환불과 별도로 처리됩니다.'),msg);oldAdjust.remove();}



