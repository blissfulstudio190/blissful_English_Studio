/* Synthetic student only. All state belongs to one preview frame. */
function studioSampleLearning(state){
 if(state.snapshot)return ()=>undefined;
 const {owner,today,dateAt,completed,notes,homework,unavailable}=state;
 const note=notes.find(r=>r.kind==='note'),sample=notes.find(r=>r.kind==='vocab');
 const copy=value=>JSON.parse(JSON.stringify(value)),now=()=>Date.now()/1000;
 const byKind=kind=>notes.filter(r=>r.kind===kind);
 const required=item=>item||unavailable();
 const text=value=>String(value||'').trim();
 const fields=(data,keys)=>Object.fromEntries(keys.filter(k=>Object.hasOwn(data,k)).map(k=>[k,data[k]]));
 let serial=0,taskVersion=0;
 const nextId=()=> 'sample-learning-'+(++serial);
 const material={id:'sample-material',owner,kind:'lesson_material',title:'A little kindness',lesson_id:completed.id,
   lesson_date:completed.date,lesson_start:completed.start,created:note.created,
   text:'On the bus, a stranger made room for me. Now I look forward to my morning ride. What small kindness do you remember?'};
 const tasks=[],taskGroups=[],positions=[],practice=new Map(),recordings=new Map(),credits=new Set();
 const counts={read:1,listen:1,shadow:0,homework:0};
 const mistakes=[{id:'sample-mistake',kind:'mistake',source_kind:'vocab',source_vocab_id:sample.id,source_day:completed.date,
   before:'I look forward to see you.',after:'I look forward to seeing you.',explanation:'look forward to 뒤에는 명사나 동명사를 써요.',
   created:sample.created,next_review:today,review_stage:0,mastered:false,archived:false}];
 const schedule=new Map([[sample.id,state.review]]);
 const journals=()=>state.entries.filter(e=>text(e.original));
 const monthOf=row=>row.id===sample.id||row.id==='sample-mistake'?completed.date.slice(0,7):today.slice(0,7);
 function award(activity,key){
   const token=activity+':'+key;
   if(credits.size>=10||credits.has(token))return false;
   credits.add(token);counts[activity]++;return true;
 }
 state.garden=()=>({level:'unassessed',points:24+credits.size,growth_points:24+credits.size,master_count:0,
   today:2+credits.size,limit:12,counts:{...counts}});
 function taskList(){
   return tasks.filter(t=>!t.delete_until).map(t=>{
     const done=t.done;
     const expired=!!(t.deadline&&t.deadline<today&&!done&&!t.reopened&&!t.urgent&&!t.important);
     return {...t,done:!!done,expired};
   });
 }
 function taskSnapshot(q=new URLSearchParams()){
   const items=taskList(),groups=copy(taskGroups);
   if(q.get('compact')!=='1'&&!q.has('history_group'))return {items,groups};
   const buckets=Object.fromEntries([...groups.map(g=>g.id),''].map(id=>[id,[]]));
   for(const t of items)if(t.done&&!t.expired)(buckets[t.group_id]||buckets['']).push(t);
   const version=String(taskVersion),history={};
   for(const [id,rows] of Object.entries(buckets)){
     rows.sort((a,b)=>(Date.parse(b.completed_at)||0)-(Date.parse(a.completed_at)||0));history[id]={count:rows.length,version};
   }
   if(q.has('history_group')){
     const group=q.get('history_group'),rows=required(buckets[group]),index=rows.findIndex(t=>t.id===q.get('after'));
     const reset=q.get('version')!==version||index<0,start=reset?0:index+1;
     return {items:rows.slice(start,start+5),history:history[group],reset};
   }
   const limits=JSON.parse(q.get('history_limits')||'{}');
   return {items:[...items.filter(t=>!t.done||t.expired),...Object.entries(buckets).flatMap(([id,rows])=>rows.slice(0,limits[id]||5))],groups,history};
 }
 function orderedTasks(group){
   return tasks.filter(t=>!t.delete_until&&(t.group_id||null)===group).sort((a,b)=>(a.position??-1)-(b.position??-1)||Number(!!b.urgent)-Number(!!a.urgent)||Number(!!b.important)-Number(!!a.important)||(a.deadline||'9999-12-31').localeCompare(b.deadline||'9999-12-31'));
 }
 function previewMoveUndo(t,destination){
   const group=t.group_id||null,rows=orderedTasks(group),index=rows.indexOf(t),after=rows[index+1],before=rows[index-1];
   return {action:'move_group',id:t.id,group_id:group,expected_group_id:destination,...(after?{placement:'before',anchor_id:after.id}:before?{placement:'after',anchor_id:before.id}:{placement:'start'})};
 }
 function changeTask(data){
   const {action,id}=data;taskVersion++;
   if(action==='group_add'){taskGroups.push({id:nextId(),name:required(text(data.name)),color:data.color,position:taskGroups.length});return}
   if(action.startsWith('group_')){
     const group=required(taskGroups.find(g=>g.id===id)),index=taskGroups.indexOf(group);
     if(action==='group_delete'){taskGroups.splice(index,1);for(const t of tasks)if(t.group_id===id)t.group_id=null}
     else if(action==='group_edit'){group.name=required(text(data.name));group.color=data.color}
     else if(action==='group_move'&&taskGroups[index+data.step]){[taskGroups[index],taskGroups[index+data.step]]=[taskGroups[index+data.step],taskGroups[index]]}
     taskGroups.forEach((g,i)=>g.position=i);return;
   }
   if(action==='move_group'){
     const t=required(tasks.find(t=>t.id===id&&!t.delete_until)),group=data.group_id||null,source=t.group_id||null;
     if(group)required(taskGroups.find(g=>g.id===group));
     if('expected_group_id' in data&&source!==(data.expected_group_id||null)||'expected_position' in data&&(t.position??null)!==data.expected_position)return unavailable();
     const undo=source!==group||data.placement?previewMoveUndo(t,group):null;
     let rows,index;
     if('placement' in data||'anchor_id' in data){
       rows=orderedTasks(group).filter(r=>r!==t);
       if(['before','after'].includes(data.placement)){
         index=rows.findIndex(r=>r.id===data.anchor_id);if(index<0)return unavailable();if(data.placement==='after')index++;
       }else if(!data.anchor_id&&['start','end'].includes(data.placement))index=data.placement==='start'?0:rows.length;
       else return unavailable();
     }
     if(source!==group){t.group_id=group;t.position=null}
     if(rows){rows.splice(index,0,t);rows.forEach((r,i)=>r.position=i)}
     if(undo)return {...undo,expected_position:t.position??null};
     return;
   }
   if(action==='accept_homework'){
     if(data.note_id!==note.id)return unavailable();
     if(!homework.accepted)tasks.unshift({id:nextId(),text:note.hw_today,note_id:note.id,done:homework.completed,deadline:state.upcoming?.date||null});
     homework.accepted=true;return;
   }
   if(action==='reorder'){
     data.ids.map(key=>required(tasks.find(r=>r.id===key))).forEach((task,position)=>{task.position=position});return;
   }
   const t=action==='add'?{id:nextId()}:required(tasks.find(r=>r.id===id));
   if(action==='delete'){
     if(t.note_id)homework.accepted=false;
     if(data.undoable)t.delete_until=now()+15;else tasks.splice(tasks.indexOf(t),1);return;
   }
   if(action==='restore'){if(!t.delete_until||t.delete_until<=now())return unavailable();delete t.delete_until;if(t.note_id)homework.accepted=true;return}
   if(['check','reopen'].includes(action)){
     t.done=action==='check'&&!!data.done;t.completed_at=t.done?new Date().toISOString():null;t.reopened=!t.done;return;
   }
   if(!['add','edit','priority','deadline','settings'].includes(action))return unavailable();
   const next={...t,...fields(data,['category','deadline','repeat_daily','repeat_days','urgent','important','group_id','color'])};
   let undo=null;
   if('group_id' in data){if('expected_group_id' in data&&(t.group_id||null)!==(data.expected_group_id||null))return unavailable();if(next.group_id)required(taskGroups.find(g=>g.id===next.group_id));if((next.group_id||null)!==(t.group_id||null)){next.position=null;if(action!=='add')undo=previewMoveUndo(t,next.group_id||null)}}
   if(action==='add'||action==='edit')next.text=required(text(data.text));
   if(next.repeat_daily&&(next.note_id||next.deadline))return unavailable();
   if(next.deadline!==t.deadline)next.reopened=false;
   if(next.repeat_daily!==t.repeat_daily||(next.repeat_daily&&next.category!==t.category)){
     next.done=undefined;next.completed_at=null;
   }
   Object.assign(t,next);if(action==='add')tasks.unshift(t);
   if(undo)return {...undo,expected_position:t.position??null};
 }
 function homeworkRequest(data,write){
   if(data.note_id!==note.id)return unavailable();
   let awarded=false;
   if(write){
     if(!['save','complete'].includes(data.action)||typeof data.text!=='string')return unavailable();
     if(data.expected_updated!==undefined&&data.expected_updated!==homework.updated)throw Error('숙제를 다시 열어 확인해 주세요.');
     if(data.action==='complete'){
       homework.submitted_text=required(text(data.text));homework.completed=true;
       const linked=tasks.find(t=>t.note_id===note.id);if(linked)changeTask({action:'check',id:linked.id,done:true});
       awarded=award('homework',note.id);
     }
     homework.text=data.text;homework.updated=(homework.updated||0)+1;
   }
   return {...homework,awarded};
 }
 function addItem(kind,values){
   const item={...values,id:nextId(),owner,kind,created:now()};
   notes.unshift(item);return item;
 }
 const postFor=(daily,id)=>(daily?state.daily:state.board)?.find(p=>p.id===id);
 const folders=()=>[...new Set(byKind('vocab').map(r=>r.folder).filter(Boolean))].sort();
 let dictionaryMode='ko';
 // A small fixed dictionary. The sample screen never contacts a provider.
 function lookup(data){
   const samples={
     joy:['joy','/dʒɔɪ/','명사','기쁨, 즐거움','The children jumped for joy.','아이들은 기뻐서 뛰었다.'],
     letter:['letter','/ˈlɛtər/','명사','편지','She wrote a letter to her friend.','그녀는 친구에게 편지를 썼다.'],
     'look forward to':['look forward to','/lʊk ˈfɔrwərd tu/','구동사','~을 기대하다','I look forward to our next lesson.','다음 수업이 기대돼요.'],
     kindness:['kindness','/ˈkaɪndnəs/','명사','친절, 다정한 행동','Thank you for your kindness.','친절에 감사드려요.'],
     walk:['walk','/wɔk/','동사','걷다, 산책하다','We walk in the park every day.','우리는 매일 공원에서 걷는다.'],
     감사:['gratitude','/ˈɡrætɪtud/','명사','감사, 고마움','He expressed his gratitude.','그는 감사를 표했다.']
   };
   const english={
     joy:['noun','a feeling of great happiness'],letter:['noun','a written message that you send to someone'],
     'look forward to':['phrasal verb','to feel happy about something that is going to happen'],
     kindness:['noun','behavior that is friendly, caring and helpful'],walk:['verb','to move forward on foot at a normal speed'],
     감사:['noun','the feeling of wanting to thank someone']
   };
   const word=text(data.text),row=samples[word.toLowerCase()];
   if(!row)throw Error('샘플 사전에서 joy, letter, kindness, look forward to 등을 찾아볼 수 있어요.');
   let [expression,pronunciation,part_of_speech,meaning,example,example_translation]=row;const has=!!text(data.sentence);
   if(data.mode==='en'){[part_of_speech,meaning]=english[word.toLowerCase()];example_translation=''}
   return {text:word,context_meaning:has?meaning:'',context_note:'',
     senses:[{expression,pronunciation,part_of_speech,meaning,example,example_translation,fits_context:has}],
     saved:byKind('vocab').filter(r=>r.expression.toLowerCase()===expression.toLowerCase()).map(r=>fields(r,['expression','meaning']))};
 }
 function notebook(data){
   const {action,id,note_id}=data;
   const origin=fields(data,['source_kind','source_id','source_page','material_id']);
   if(action==='vocab_add'){
     const expression=required(text(data.expression)),meaning=text(data.meaning);
     if(byKind('vocab').some(r=>r.expression.toLowerCase()===expression.toLowerCase()&&(!meaning||r.meaning===meaning)))return {already_saved:true};
     const details=fields(data,['pronunciation','part_of_speech','context_meaning','example','example_translation','source_sentence','folder']);
     const item=addItem('vocab',{expression,meaning,...details,...origin});
     schedule.set(item.id,{stage:0,review_stage:0,next_review:today,due:true});
     return {ok:true,id:item.id};
   }
   if(action==='scrap_excerpt'){
     const value=required(text(data.text));
     if(byKind('scrap').some(r=>r.text===value&&r.source_kind===origin.source_kind&&r.source_id===origin.source_id&&r.source_page===origin.source_page))return {already_saved:true};
     const item=addItem('scrap',{...origin,text:value,title:'Saved excerpt',source_type:'excerpt',memo:text(data.memo)});
     return {ok:true,id:item.id};
   }
   if(action==='slide_scrap_add'){
     const p=required(postFor(true,data.post_id)),slide=required((p.slides||[]).find(s=>s.id===data.slide_id));
     if(byKind('scrap').some(r=>r.slide?.id===slide.id))return {already_saved:true};
     const item=addItem('scrap',{source_type:'slide',source_kind:'community',post_created:p.created,title:p.title,text:[slide.text,slide.meaning].filter(Boolean).join('\n')||p.title,slide,...(p.slides.some(s=>s.words?.length)?{whole_post:p.id}:{})});
     return {ok:true,id:item.id};
   }
   if(action==='scrap_add'||action==='daily_scrap_add'){
     const daily=action==='daily_scrap_add',p=required(postFor(daily,data.post_id)),post_id=(daily?'daily:':'')+p.id;
     if(byKind('scrap').some(r=>r.post_id===post_id))return {already_saved:true};
     const item=addItem('scrap',{post_id,source_type:daily?'daily':'board',post_created:p.created,text:p.content,title:p.title,expression:p.expression,...(p.slides?.length?{slides:p.slides}:{})});
     p.scrapped=true;return {ok:true,id:item.id};
   }
   if(['vocab_update','scrap_update','scrap_progress','vocab_delete','scrap_delete'].includes(action)){
     const item=required(byKind(action.split('_')[0]).find(r=>r.id===id));
     if(action==='vocab_update'){
       const expression=required(text(data.expression));
       if(expression!==item.expression)practice.delete(id);
       item.expression=expression;item.meaning=text(data.meaning);if(data.folder!==undefined)item.folder=text(data.folder);
     }else if(action==='scrap_update')item.memo=text(data.memo);
     else if(action==='scrap_progress')item.lesson={...data.lesson};
     else{
       if(item.post_id){const p=postFor(item.source_type==='daily',item.post_id.replace(/^daily:/,''));if(p)p.scrapped=false}
       notes.splice(notes.indexOf(item),1);schedule.delete(id);practice.delete(id);recordings.delete(id);
     }
     return {ok:true};
   }
   if(action==='lesson_annotation'||action==='student_lesson_note_edit'){
     const annotation=action==='lesson_annotation';
     if(note_id!==note.id&&!(annotation&&note_id===material.id))return unavailable();
     const item=byKind(action).find(r=>r.note_id===note_id)||addItem(action,{note_id});
     Object.assign(item,copy(fields(data,annotation?['revision','marks']:['text','hw_today','hw_previous'])),{updated:now()});
     return {ok:true};
   }
 }
 // Monday to Sunday, matching studio_review_periods.py.
 const weekday=new Date(today+'T00:00:00Z').getUTCDay();
 const starts={today,this_week:dateAt(-(weekday+6)%7),month:today.slice(0,7)+'-01'};
 const savedDay=row=>row.id===sample.id||row.id==='sample-mistake'?completed.date:today;
 const inPeriod=(row,key)=>key==='all'||(starts[key]?[savedDay(row),row.last_review||''].sort()[1]>=starts[key]:monthOf(row)===key);
 const vocabRows=()=>byKind('vocab').map(r=>({...schedule.get(r.id),...fields(r,['id','expression','meaning','created'])}));
 function cohorts(rows){
   const group=Object.fromEntries(['all',...Object.keys(starts)].map(key=>[key,[0,0,0,0,0]]));
   for(const row of rows){
     group[monthOf(row)]??=[0,0,0,0,0];
     for(const key of Object.keys(group))if(inPeriod(row,key))group[key][row.review_stage]++;
   }
   return group;
 }
 function reviewItems(kind,q,data,write){
   const vocab=kind==='vocab';
   if(write&&!vocab&&['add','update'].includes(data.action)){
     const before=required(text(data.before)),values={before,after:text(data.after),explanation:text(data.explanation)};
     const old=data.action==='update'?required(mistakes.find(r=>r.id===data.id)):mistakes.find(r=>r.manual&&r.before===before&&r.source_id===data.source_id&&r.source_question===data.source_question);
     if(old){if(data.action==='add')return {saved:0,id:old.id};Object.assign(old,values);return {saved:1,id:old.id}}
     const item={id:nextId(),kind:'mistake',manual:true,source_kind:'manual',...fields(data,['source_kind','source_id','source_page','source_exam','source_mode','source_question','source_prompt']),
       ...values,source_day:today,created:now(),next_review:dateAt(1),review_stage:0,mastered:false,archived:false};
     mistakes.unshift(item);return {saved:1,id:item.id};
   }
   if(write){
     const row=required(vocab?schedule.get(data.id):mistakes.find(r=>r.id===data.id));
     if(!vocab&&data.action==='delete'){
       mistakes.splice(mistakes.indexOf(row),1);practice.delete(row.id);return {ok:true};
     }
     if(typeof data.remembered!=='boolean'||row.mastered||row.next_review>today||
        (vocab?data.stage!==row.stage:data.action!=='review'))return unavailable();
     const stage=data.remembered?row.review_stage+1:0;
     row.review_stage=stage;row.last_review=today;row.next_review=stage===4?'':dateAt((vocab?[1,1,3,7]:[1,7,21,30])[stage]);
     if(vocab){row.stage=stage;row.due=false}
     else{row.mastered=stage===4;row.archived||=data.remembered;return {ok:true}}
   }
   const rows=vocab?vocabRows():mistakes,groups=cohorts(rows),month=q.get('month')||'all';
   const months=Object.keys(groups).filter(k=>/^\d{4}-/.test(k)).sort().reverse(),stages=groups[month]||[0,0,0,0,0];
   const selected=rows.filter(r=>inPeriod(r,month));
   const due=selected.filter(r=>r.review_stage<4&&r.next_review<=today);
   if(vocab){
     const pool=q.has('stage')?selected.filter(r=>r.review_stage===Number(q.get('stage'))):due;
     const offset=Number(q.get('offset'))||0;
     return {items:pool.slice(offset,offset+20),due:due.length,total:pool.length,months,stages};
   }
   return {today,items:selected,months,progress:{stages,due:due.length,completed:stages[4],waiting:selected.length-stages[4]-due.length}};
 }
 function writing(data,write){
   const {id,kind}=data;
   const item=required((kind==='vocab'?byKind(kind):mistakes).find(r=>r.id===id&&r.kind===kind));
   const draft=practice.get(id)||{revision:0,original:'',corrected:'',feedback:''};
   let saved=0;
   if(write){
     if(data.revision!==draft.revision)return unavailable();
     if(data.action==='save_mistakes'){
       const link=kind==='vocab'?{source_vocab_id:id}:{source_mistake_id:id};
       saved=saveCorrections(corrections(draft),data.keys,{source_day:today,source_kind:kind,...link}).saved;
     }else{
       const original=text(data.original),correct=data.action==='correct';
       if(correct?(!original||!data.consent||!state.sampleCorrection):data.action!=='save')return unavailable();
       const result=correct?state.sampleCorrection(original):{corrected:'',feedback:''};
       Object.assign(draft,{original,revision:draft.revision+1},result);practice.set(id,draft);
     }
   }
   const linked=mistakes.filter(r=>r.source_vocab_id===id||r.source_mistake_id===id||r.after===item.expression);
   return {ai_enabled:!!state.sampleCorrection,practice:draft,candidates:corrections(draft),mistakes:linked,saved};
 }
 function corrections(row){
   const candidates=[];
   for(const block of text(row?.feedback).split(/\n\s*\n/)){
     const [heading,...notes]=block.split('\n');
     const [before,after]=heading.replace(/^\[(필수 교정|표현 제안)\]\s*/,'').split('→').map(text);
     if(!before||!after||before===after||!row.original.includes(before)||!row.corrected.includes(after))continue;
     const key=JSON.stringify([before,after]);
     candidates.push({key,before,after,explanation:notes.join('\n'),saved:mistakes.some(r=>r.key===key)});
   }
   return candidates;
 }
 function saveCorrections(candidates,keys,source){
   let saved=0;
   for(const item of candidates){
     if(!keys.includes(item.key)||mistakes.some(r=>r.key===item.key))continue;
     mistakes.unshift({...item,...source,id:nextId(),kind:'mistake',created:now(),next_review:today,
       review_stage:0,mastered:false,archived:false});saved++;
   }
   return {saved};
 }
 function search(term){
   const phrase=text(term).toLowerCase(),items=[],totals=new Map();
   const add=(kind,id,title,detail,extra={})=>{
     if((totals.get(kind)||0)>=8||![title,detail].join(' ').toLowerCase().includes(phrase))return;
     items.push({kind,id,title,detail:text(detail).slice(0,200),...extra});totals.set(kind,(totals.get(kind)||0)+1);
   };
   for(const r of journals())add('journal',r.entry_id,r.topic_title||r.day,r.original);
   for(const r of notes){
     if(r.kind==='vocab')add(r.kind,r.id,r.expression,r.meaning);
     if(r.kind==='note')add(r.kind,r.id,r.title,r.text,{booking:r.booking,date:completed.date});
     if(r.kind==='scrap')add(r.kind,r.id,r.title,[r.expression,r.text,r.memo].join(' '));
   }
   for(const r of mistakes)add('mistake',r.id,r.after,r.before);
   add(material.kind,material.id,material.title,material.text);
   return {items:items.concat(state.readerSearch?.(phrase)||[])};
 }
 function progress(start,end=today){
   const dates=journals().map(r=>r.day).filter(d=>d>=start&&d<=end),current=end===today;
   const lessons=Number(completed.date>=start&&completed.date<=end);
   // Example minutes for the sample screen; nothing is timed in the preview.
   const areas={journal:18,community:9,reader:24,speaking:22,notebook:12,materials:6,notes:7};
   return {...(current?counts:{read:3,listen:2,shadow:1}),study_areas:areas,study_minutes:98,lessons,minutes:lessons*completed.duration,journals:dates.length,
     days:new Set([current?today:end,...dates,...(lessons?[completed.date]:[])]).size};
 }
 function rollingPeriod(months){
   const [year,month,day]=today.split('-').map(Number);
   const last=new Date(Date.UTC(year,month-months,0)).getUTCDate();
   const from=new Date(Date.UTC(year,month-1-months,Math.min(day,last)+1));
   return progress(from.toISOString().slice(0,10));
 }
 const visible=p=>p.kind==='material'?p.id===material.id:state.entries.some(e=>e.entry_id===p.id);
 state.overview=(info,q)=>{
   const vocab=vocabRows(),mistake=reviewItems('mistake',new URLSearchParams(),null,false).progress;
   const all=progress(''),week=progress(dateAt(-6)),month=progress(today.slice(0,7)+'-01');
   const days=Array.from({length:7},(_,i)=>{
     const date=dateAt(i-6),lessons=Number(date===completed.date);
     return {date,lessons,minutes:lessons*completed.duration,read:0,listen:0,shadow:0,...(date===today?counts:{}),
       write:journals().filter(r=>r.day===date).length};
   });
   info.insights={...info.insights,vocab_due:vocab.filter(r=>r.due).length,week:{days,total:{...week,active_days:week.days}}};
   const snapshot=taskSnapshot(q);
   return Object.assign(info,{tasks:snapshot.items,task_groups:snapshot.groups,task_history:snapshot.history||null,vocabulary:vocab.length,mistake_progress:mistake,mistakes_due:mistake.due,
     has_speaking_results:true,
     reviewed_today:[...vocab,...mistakes].some(r=>r.last_review===today)||!!homework.completed,
     review_cohorts:{vocab:cohorts(vocab),mistake:cohorts(mistakes)},progress:month,
     progress_starts:starts,progress_default:dateAt(1).endsWith('-01')?'month':weekday===0?'this_week':'today',encouragements:state.encouragements||{},
     progress_periods:{today:progress(today),this_week:progress(starts.this_week),week,month,all,months_1:rollingPeriod(1),months_3:rollingPeriod(3),
       months_6:rollingPeriod(6),months_12:rollingPeriod(12),
       ...Object.fromEntries([1,2].map(back=>{
         const [year,number]=today.split('-').map(Number),first=new Date(Date.UTC(year,number-1-back,1)),last=new Date(Date.UTC(year,number-back,0));
         return [first.toISOString().slice(0,7),progress(first.toISOString().slice(0,10),last.toISOString().slice(0,10))];
       }))},
     recent_material:{id:material.id,title:material.title},last_material_read:positions.find(p=>p.kind==='material')?.id,
     last_journal_read:positions.find(p=>p.kind==='journal'&&visible(p))?.id});
 };
 function handle(key,q,data,write){
   const input=write?data:Object.fromEntries(q);
   if(key.startsWith('studio/shared-recording/')){
     const id=key.slice('studio/shared-recording/'.length);
     if(!notes.some(r=>r.id===id&&['vocab','scrap'].includes(r.kind)))return unavailable();
     if(write){
       if(data.action==='delete')recordings.delete(id);
       else if(data.action==='share'&&data.consent===true&&typeof data.audio==='string'&&data.audio.length<=1300000&&/^[a-zA-Z0-9+/]+=*$/.test(data.audio)){
         recordings.set(id,{reference:required(text(data.reference)),created:now(),sample_audio:'data:audio/wav;base64,'+data.audio});
       }else return unavailable();
     }
     return {recording:recordings.get(id)||null};
   }
   switch(key){
    case 'studio/workspace':if(!write)return {items:notes,students:[],adjustments:[],code:'SAMPLE'};break;
    case 'studio/action':if(write)return notebook(data);break;
    case 'studio/garden':{
      if(write&&data.look){state.gardenPreferences.look={...state.gardenPreferences.look,...data.look};return {...state.garden(),...state.gardenPreferences,awarded:false}}
      if(write&&(!['read','listen','shadow'].includes(data.activity)||!data.item_hash))return unavailable();
      const awarded=write&&award(data.activity,data.item_hash);
      return {...state.garden(),...state.gardenPreferences,awarded};
    }
    case 'studio/materials':{
      if(write)return unavailable();
      if(input.id){
        if(input.id!==material.id)return unavailable();
        return {item:material,annotations:byKind('lesson_annotation').filter(r=>r.note_id===material.id),
          student_notes:byKind('vocab').filter(r=>r.material_id===material.id)};
      }
      const matches=(!input.lesson||input.lesson===material.lesson_id)&&
        [material.title,material.text,material.lesson_date].join(' ').toLowerCase().includes(text(input.q).toLowerCase());
      return {items:matches?[material]:[],page:1,pages:1,total:Number(matches)};
    }
    case 'learning/tasks':{const move_undo=write?changeTask(data):null;return {...taskSnapshot(q),...(move_undo?{move_undo}:{})}}
    case 'learning/homework':return homeworkRequest(input,write);
    case 'learning/search':if(!write)return search(input.q);break;
    case 'learning/dictionary':return write?lookup(data):{enabled:true,mode:dictionaryMode,folders:folders()};
    case 'learning/dictionary/mode':if(write&&['ko','en'].includes(data.mode))return {mode:dictionaryMode=data.mode};break;
    case 'learning/vocab-practice':return writing(input,write);
    case 'learning/vocab-review':return reviewItems('vocab',q,data,write);
    case 'learning/mistakes':{
      if(write?data.action==='save':input.day||input.entry_id){
        const row=state.entries.find(e=>e.entry_id===(input.entry_id||input.day));
        const candidates=corrections(write?required(row):row);
        return write?saveCorrections(candidates,data.keys,{source_day:row.day,source_kind:'journal'}):{candidates};
      }
      return reviewItems('mistake',q,data,write);
    }
    case 'learning/position':{
      const {kind,id,part,offset,fingerprint}=input;
      if(!['journal','material'].includes(kind))return;
      if(!visible(input))return unavailable();
      const i=positions.findIndex(p=>p.id===id&&p.kind===kind&&(!part||part===p.part));
      if(!write)return {position:i<0?null:fields(positions[i],['part','offset','fingerprint'])};
      if(!part||!Number.isInteger(offset)||offset<0||!fingerprint)return unavailable();
      if(i>=0)positions.splice(i,1);
      positions.unshift({kind,id,part,offset,fingerprint});return {position:{part,offset,fingerprint}};
    }
   }
 }
 return (key,q,data,write)=>{
   const response=handle(key,q,data,write);
   return response===undefined?undefined:copy(response);
 };
}
