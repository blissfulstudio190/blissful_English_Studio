// Private student annotations on the teacher's published text (never edit the teacher's note).
const lessonSelections=new WeakMap();
function lessonSelection(root){const sel=window.getSelection();if(!sel||sel.isCollapsed||!sel.rangeCount)return null;const range=sel.getRangeAt(0);if(!root.contains(range.startContainer)||!root.contains(range.endContainer))return null;const prefix=range.cloneRange();prefix.selectNodeContents(root);prefix.setEnd(range.startContainer,range.startOffset);const start=prefix.toString().length,end=start+range.toString().length;return end>start?{start,end,text:range.toString()}:null}
document.addEventListener('selectionchange',()=>{const sel=window.getSelection();const root=sel?.anchorNode?.parentElement?.closest('.student-annotatable');if(root){const r=lessonSelection(root);if(r)lessonSelections.set(root,r)}});
function lessonTextRevision(text){let h=2166136261;for(let i=0;i<text.length;i++)h=Math.imul(h^text.charCodeAt(i),16777619);return text.length+':'+(h>>>0).toString(16)}
function paintLessonAnnotations(root,original,marks){root.replaceChildren(...Array.from(original.childNodes).map(n=>n.cloneNode(true)));const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let offset=0;const nodes=[];while(walker.nextNode()){const node=walker.currentNode;nodes.push({node,start:offset,end:offset+node.length});offset+=node.length}for(const {node,start,end} of nodes){const overlaps=marks.filter(m=>m.start<end&&m.end>start);if(!overlaps.length)continue;const cuts=[...new Set([start,end,...overlaps.flatMap(m=>[Math.max(start,m.start),Math.min(end,m.end)])])].sort((a,b)=>a-b),frag=document.createDocumentFragment();for(let i=0;i<cuts.length-1;i++){const l=cuts[i],r=cuts[i+1],text=node.data.slice(l-start,r-start),active=overlaps.filter(m=>m.start<=l&&m.end>=r);if(!active.length){frag.append(document.createTextNode(text));continue}const span=make('span','student-mark'+(active.some(m=>m.type==='highlight')?' student-highlight':'')+(active.some(m=>m.type==='underline')?' student-underline':''),text);frag.append(span)}node.replaceWith(frag)}}
function mountLessonAnnotation(card,root,n,saved){if(!root||!n.id)return;const owner=student.id,original=root.cloneNode(true),text=root.textContent,revision=lessonTextRevision(text);let marks=saved?.revision===revision&&Array.isArray(saved.marks)?saved.marks.filter(m=>m.start>=0&&m.end<=text.length):[];root.classList.add('student-annotatable');const toolbar=make('div','lesson-annotation-toolbar'),status=make('p','tiny lesson-annotation-status');status.setAttribute('role','status');let busy=false;
 const select=()=>lessonSelection(root)||lessonSelections.get(root);const clear=()=>{lessonSelections.delete(root);window.getSelection()?.removeAllRanges()};
 async function change(type){if(busy||student?.id!==owner||!canUseVocabulary())return;const r=select();if(!r){setStudioNotice(status,'먼저 문구를 선택해 주세요.','error');return}let next;if(type==='remove'){next=marks.flatMap(m=>m.end<=r.start||m.start>=r.end?[m]:[...(m.start<r.start?[{...m,end:r.start}]:[]),...(m.end>r.end?[{...m,start:r.end}]:[])])}else{next=[...marks.filter(m=>!(m.type===type&&m.start===r.start&&m.end===r.end)),{start:r.start,end:r.end,type}]};if(next.length>200){setStudioNotice(status,'표시는 최대 200개까지 저장할 수 있어요.','error');return}busy=true;try{if(local){const rows=extraRows(),old=rows.find(x=>x.kind==='lesson_annotation'&&x.owner===owner&&x.note_id===n.id);extraPut(rows,'lesson_annotation',owner,{note_id:n.id,revision,marks:next},old?.id)}else await api('studio/action',{action:'lesson_annotation',note_id:n.id,revision,marks:next});if(student?.id!==owner)return;marks=next;clear();paintLessonAnnotations(root,original,marks);setStudioNotice(status)}catch(e){setStudioNotice(status,e.message,'error')}finally{busy=false}}
 for(const [label,action,icon] of [['형광펜',()=>change('highlight'),'highlight'],['밑줄',()=>change('underline'),'type'],['표시 지우기',()=>change('remove'),'eraser']]){const b=studyIcon(button(label,'secondary',action),icon);b.addEventListener('pointerdown',e=>{const r=lessonSelection(root);if(r)lessonSelections.set(root,r);if(e.pointerType==='mouse')e.preventDefault()});toolbar.append(b)}root.before(toolbar);wrapStudyEditingToolbar(toolbar);root.after(status);paintLessonAnnotations(root,original,marks)
}

function mountLessonNoteSpeech(parent,n,label,body){
 const roots=[...body.querySelectorAll('[data-lesson-speech]')];
 const text=roots.map(root=>root.innerText||root.textContent).join('\n\n').trim();
 if(!text)return;
 const english=scrapEnglish(text);
 const tools=passagePractice(label,roots,{
  reader:{seek:true,externalReadingSize:true,settings:n.text?.trim()?()=>[studyTextReaderButton(n.title,n.text,notebookOrigin('lesson_note',n.id))]:null},
  shadowing:!!english,shadowText:english,seek:true,externalReadingSize:true
 });
 tools.classList.add('lesson-note-speech');
 parent.append(notebookSelectionTools(roots,notebookOrigin('lesson_note',n.id),{title:n.title}),tools);
}
// The student's version is stored apart from the original. Marks are drawn from
// both texts and never saved: kept + added = after, kept + removed = before.
function lessonTextChanges(before,after){
    const tokens=text=>text.match(/\s+|[\p{L}\p{M}\p{N}'’]+|[^\s]/gu)||[],a=tokens(before),b=tokens(after),changes=[];
    const add=(type,text)=>{if(!text)return;const last=changes.at(-1);if(last?.type===type)last.text+=text;else changes.push({type,text})};
    let start=0,left=a.length,right=b.length;
    while(start<left&&start<right&&a[start]===b[start])start++;
    while(left>start&&right>start&&a[left-1]===b[right-1]){left--;right--}
    add('same',a.slice(0,start).join(''));
    const old=a.slice(start,left),next=b.slice(start,right);
    // Mark a very large rewrite as one passage instead of blocking the page.
    if(old.length*next.length>6000000){add('del',old.join(''));add('ins',next.join(''))}
    else{
        const rows=Array.from({length:old.length+1},()=>new Uint16Array(next.length+1));
        for(let i=old.length-1;i>=0;i--)for(let j=next.length-1;j>=0;j--)rows[i][j]=old[i]===next[j]?rows[i+1][j+1]+1:Math.max(rows[i+1][j],rows[i][j+1]);
        let i=0,j=0;
        while(i<old.length||j<next.length){
            if(i<old.length&&j<next.length&&old[i]===next[j]){add('same',old[i]);i++;j++}
            else if(j===next.length||(i<old.length&&rows[i+1][j]>=rows[i][j+1]))add('del',old[i++]);
            else add('ins',next[j++]);
        }
    }
    add('same',a.slice(left).join(''));
    return changes;
}
function lessonChangeBody(base,current){
    const body=make('div','lesson-change-body');
    for(const [key,label] of [['hw_previous','HW from previous class:'],['text',''],['hw_today',"HW from today's class:"]]){
        const before=(base[key]||'').replace(/\r\n?/g,'\n').trim(),after=(current[key]||'').replace(/\r\n?/g,'\n').trim();
        if(!before&&!after)continue;
        if(label)body.append(make('div','lesson-hw-label',label));
        const text=make('div','lesson-change-text');
        for(const change of lessonTextChanges(before,after))text.append(change.type==='same'?document.createTextNode(change.text):make(change.type,'',change.text));
        body.append(text);
    }
    return body;
}
function renderStudentLessonEdit(parent,n,saved,view='changes'){
    const section=make('section','card student-lesson-edit'),content=make('div'),status=make('p','message');
    status.setAttribute('role','status');
    section.append(make('h3','','내 수정본'),content,status);parent.append(section);
    let current=saved;
    const paint=()=>{
        disposeInlineStudy(content);content.replaceChildren();setStudioNotice(status);
        if(current){
            const base=current.base||n,bar=make('div','lesson-edit-views'),key=make('p','lesson-change-key');
            bar.setAttribute('role','group');bar.setAttribute('aria-label','수정본 보기');
            for(const [id,label] of [['changes','바꾼 부분'],['final','수정본만']]){
                const tab=button(label,'secondary',()=>{view=id;paint();content.querySelector('[data-edit-view="'+id+'"]').focus({preventScroll:true})});
                tab.dataset.editView=id;tab.setAttribute('aria-pressed',String(view===id));bar.append(tab);
            }
            if(current.updated)bar.append(make('span','lesson-edit-time','저장 · '+qaTimestamp(current.updated)));
            content.append(bar);
            if(current.base&&['text','hw_previous','hw_today'].some(field=>(current.base[field]||'').trim()!==(n[field]||'').trim()))
                content.append(make('p','lesson-edit-notice','이 수정본을 만든 뒤 원본이 바뀌었어요. 원본도 확인해 주세요.'));
            if(view==='changes'){
                const body=lessonChangeBody(base,current);
                key.append(make('ins','','추가한 부분'),make('del','','뺀 부분'));
                content.append(body.querySelector('ins,del')?key:make('p','tiny','원본과 다른 부분이 없어요.'),body);
            }else{
                const body=make('div','extra-text');renderLessonBody(body,current);content.append(body);
                mountLessonNoteSpeech(content,{...current,id:n.id},'My Edits',body);
            }
        }else content.append(make('p','tiny','일지를 내 방식대로 고쳐 보세요. 원본은 그대로 남고, 내 수정본은 따로 저장돼요.'));
        content.append(button(current?'이어서 수정하기':'일지 수정하기','secondary lesson-edit-open',edit));
    };
    function edit(){
        if(!canUseVocabulary())return;const owner=student.id;disposeInlineStudy(content);content.replaceChildren();
        const f=make('form','learning-form lesson-edit-form'),source=current||n;const fields={};
        for(const [key,label,max,rows] of [['hw_previous','HW from previous class:',4000,2],['text','Notes & feedback',8000,10],['hw_today',"HW from today's class:",4000,2]]){
            if(key!=='text'&&!source[key]&&!n[key])continue;
            const l=make('label','',label),t=make('textarea');t.name=key;t.maxLength=max;t.rows=rows;t.value=source[key]||'';l.append(t);f.append(l);fields[key]=t;
        }
        const save=submitButton('내 수정본 저장'),actions=make('div','board-actions');actions.append(save,button('취소','secondary',paint));
        f.append(make('p','tiny','원본은 바뀌지 않아요.'),actions);content.append(f);fields.text.focus();
        f.onsubmit=async e=>{e.preventDefault();if(!canUseVocabulary()||student.id!==owner)return;const values=Object.fromEntries(Object.entries(fields).map(([k,t])=>[k,t.value.trim()]));save.disabled=true;
            try{
                await api('studio/action',{action:'student_lesson_note_edit',note_id:n.id,...values});
                if(!section.isConnected||student?.id!==owner||!canUseVocabulary())return;
                const base=current?.base||(current?null:{text:n.text||'',hw_previous:n.hw_previous||'',hw_today:n.hw_today||''});
                current={...values,...(base?{base}:{}),updated:Date.now()/1000};view='changes';paint();setStudioNotice(status,'내 수정본을 따로 저장했어요.','success');
            }catch(err){if(section.isConnected)setStudioNotice(status,err.message,'error')}finally{save.disabled=false}};
    }
    paint();
}
// The shared account preference sizes the note, both versions and the homework together.
function lessonTextSize(workspace){
    const size=studyReadingSizeControl(()=>[],{label:'수업 일지 글자 크기'}),select=size.element.querySelector('select');
    // Without a chosen size the page's own default applies.
    const apply=()=>workspace.style.setProperty('--study-reading-size',(select.value||18)+'px');
    select.addEventListener('change',apply);size.refresh();apply();
    return size.element;
}
function noteWithQuestions(n,fallback,annotation,studentEdit,options={}){const card=make('div','card extra-item'),learner=canUseVocabulary();card.append(make('div','lesson-auto-heading',n.student_name&&n.lesson_date?defaultNoteTitle(n.student_name,n.lesson_date):fallback));if(n.title&&n.title!==card.firstChild.textContent)card.append(make('div','lesson-topic',n.title));const original=make('div','lesson-original-heading');original.append(make('h3','','원본'));const homework=homeworkAvailable(n)?()=>homeworkOpenButton(n):null;if(homework)original.append(homework());if(learner)original.append(lessonTextSize(card));card.append(original);const body=make('div','extra-text');card.append(body);renderLessonBody(body,n);if(homework){const end=make('div','lesson-homework-next');end.append(homework());card.append(end)}if(learner){mountLessonAnnotation(card,body.querySelector('.lesson-note-main'),n,annotation);mountLessonNoteSpeech(card,n,'Lesson Note',body);renderStudentLessonEdit(card,n,studentEdit,options.studentEdit&&studentEdit?'final':'changes')}if(n.attachment){
 const source={reference:{note_id:n.id},title:n.title,origin:notebookOrigin('lesson_note',n.id),targetPage:options.targetPage};
 card.append(lessonAttachmentActions(n.attachment,'lesson_note',source));
 if(Number.isInteger(options.targetPage)&&isReaderAttachment(n.attachment)&&canUseVocabulary())void openLessonAttachment(n.attachment,null,source);
}if(canUseVocabulary()){if(n.booking)card.append(button('수업 자료 보기','secondary',async()=>{if(!canUseVocabulary())return;await openMaterials('', '',null,n.booking)}))}if(qaAllowed())card.append(questionButton(n));return card}
$('#teacherMessagesNav').onclick=openQuestionInbox;$('#qaBack').onclick=openQuestionInbox;$('#qaClose').onclick=()=>$('#noteQuestionDialog').close();$('#qaRefresh').onclick=()=>qaMode==='inbox'?openQuestionInbox():qaNoteId&&openQuestionConversation(qaNoteId,true);$('#noteQuestionDialog').addEventListener('close',()=>{qaEpoch++;qaMode='';qaNoteId=null;$('#qaForm').reset();$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();$('#qaInboxList').replaceChildren();refreshQuestionBadge()});
$('#qaForm').onsubmit=async e=>{e.preventDefault();const id=qaNoteId,identity=qaIdentity(),epoch=qaEpoch,text=e.target.elements.text.value.trim();if(!id||!identity||!text)return;$('#qaSend').disabled=true;try{await qaRequest('note-conversation',{action:'send',note_id:id,text});notifyTeacherAttentionChanged();if(epoch!==qaEpoch||identity!==qaIdentity())return;e.target.reset();await openQuestionConversation(id);setStudioNotice($('#qaStatus'),identity==='teacher'?'답변을 보냈습니다.':'질문을 보냈습니다.','success')}catch(err){if(epoch===qaEpoch){setStudioNotice($('#qaStatus'),err.message,'error');$('#qaSend').disabled=false}}};

