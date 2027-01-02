import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

// No DOM, storage, fetch or live account dependencies.
const source=readFileSync(new URL('../frontend/js/preview-learning.js',import.meta.url),'utf8');
const create=vm.runInNewContext(source+'\n;studioSampleLearning',{URLSearchParams});
function preview(){
 const dateAt=n=>new Date(Date.UTC(2026,11,2+n)).toISOString().slice(0,10);
 const state={me:{student:{name:'Sample'}},owner:'demo',today:dateAt(0),dateAt,entries:[],
   completed:{date:dateAt(-3),id:'b',duration:50},notes:[
     {kind:'note',id:'n',created:1,booking:'b',title:'Daily conversation',text:'Talk about today.',hw_today:'Write something.'},
     {kind:'vocab',id:'v',created:1,expression:'look forward to',meaning:'기대하다'}],
   review:{stage:0,review_stage:0,due:true,next_review:dateAt(0)},homework:{updated:null,accepted:false,completed:false},
   daily:[{id:'post',title:'English expression',content:'A little joy'}],board:[],
   unavailable(){throw Error('Unavailable')}};
 const handler=create(state);
 function request(path,data){
   const [key,params]=path.split('?');
   return handler(key,new URLSearchParams(params),data,!!data);
 }
 const action=(action,fields)=>request('studio/action',{action,...fields});
 const task=(action,fields)=>request('learning/tasks',{action,...fields}).items;
 return {state,request,action,task,overview:()=>state.overview({})};
}

test('learning preview is isolated and leaves other preview handlers in control',()=>{
 assert.equal(create({snapshot:{}})('studio/workspace'),undefined);
 const {request,action}=preview();
 assert.equal(request('student/passes'),undefined);
 assert.equal(action('unsupported'),undefined);
 const data=request('studio/workspace');data.items[0].text='outside';
 assert.equal(request('studio/workspace').items[0].text,'Talk about today.');
 action('vocab_add',{expression:'hello'});
 assert.equal(preview().request('studio/workspace').items.length,2);
});

test('homework completion checks an accepted task and awards only once',()=>{
 const {task,request,overview}=preview(),note_id='n';
 const [linked]=task('accept_homework',{note_id});
 assert.equal(task('accept_homework',{note_id}).length,1);
 const save=request('learning/homework',{action:'save',note_id,text:'A sentence.',expected_updated:null});
 const complete={action:'complete',note_id,text:save.text,expected_updated:save.updated};
 assert.ok(request('learning/homework',complete).awarded);
 assert.throws(()=>request('learning/homework',complete));
 assert.equal(request('learning/homework',{...complete,expected_updated:2}).awarded,false);
 assert.ok(overview().tasks[0].done);
 task('delete',{id:linked.id});
 const hw=request('learning/homework?note_id=n');
 assert.ok(hw.completed);assert.equal(hw.accepted,false);
});

test('sample dictionary marks saved words and keeps their details and folder',()=>{
 const {request,action,state}=preview();
 const lookup=text=>request('learning/dictionary',{text,sentence:'A quiet joy.',consent:true});
 const entry=lookup('Joy'),{expression,meaning,pronunciation}=entry.senses[0];
 assert.equal(entry.context_meaning,meaning);assert.equal(entry.saved.length,0);
 action('vocab_add',{expression,meaning,pronunciation,folder:'Travel'});
 assert.equal(state.notes[0].pronunciation,pronunciation);
 assert.equal(lookup('joy').saved[0].meaning,meaning);
 assert.equal(request('learning/dictionary').folders[0],'Travel');
 assert.equal(lookup('감사').senses[0].expression,'gratitude');
 assert.throws(()=>lookup('unknown'));
 assert.equal(request('learning/dictionary').mode,'ko');
 request('learning/dictionary/mode',{mode:'en'});assert.equal(request('learning/dictionary').mode,'en');
 const english=request('learning/dictionary',{text:'joy',mode:'en',consent:true}).senses[0];
 assert.equal(english.meaning,'a feeling of great happiness');assert.equal(english.example_translation,'');
});

test('priority, deadlines, reopening, recurring journal and practice tasks update independently',()=>{
 const {state,request,task,overview}=preview();
 const [{id,expired}]=task('add',{text:'Read',deadline:state.dateAt(-1)});
 assert.ok(expired);assert.ok(!task('priority',{id,urgent:true})[0].expired);
 task('priority',{id,urgent:false});assert.ok(!task('reopen',{id})[0].expired);
 assert.equal(task('edit',{id,text:'Write'})[0].text,'Write');
 const settings={id,repeat_daily:true,deadline:null};
 task('settings',{...settings,category:'write'});
 state.entries=[{day:state.today,original:'A thought.',completed:false}];
 assert.equal(overview().tasks[0].done,false);
 state.entries[0].completed=true;assert.equal(overview().tasks[0].done,false);
 task('settings',{...settings,category:'shadow'});assert.equal(overview().tasks[0].done,false);
 const activity={activity:'shadow',item_hash:'a'.repeat(64)};
 assert.ok(request('studio/garden',activity).awarded);assert.ok(!request('studio/garden',activity).awarded);
 assert.equal(overview().progress_periods.today.shadow,1);assert.equal(overview().tasks[0].done,false);
 assert.equal(task('check',{id,done:false})[0].done,false);
 assert.equal(overview().progress_periods.month.lessons,0);assert.equal(overview().progress_periods.week.lessons,1);
 state.entries.push({day:'2026-10-22',original:'Earlier entry.'});
 assert.equal(overview().progress_periods.months_1.journals,1);assert.equal(overview().progress_periods.months_3.journals,2);
});

test('notebook edits, review schedule, search and community bookmarks share one sample state',()=>{
 const {state,request,action,overview}=preview();
 const {id}=action('vocab_add',{expression:'joy',meaning:'기쁨'});
 assert.ok(action('vocab_add',{expression:'JOY'}).already_saved);
 action('vocab_update',{id,expression:'joyful',meaning:'기쁜'});
 assert.equal(request('learning/search?q=JOY').items[0].title,'joyful');
 assert.equal(request('learning/vocab-review?month=2026-12').items.length,1);
 assert.equal(overview().insights.vocab_due,2);
 const remembered={id,stage:0,remembered:true};
 assert.equal(request('learning/vocab-review',remembered).due,1);
 assert.throws(()=>request('learning/vocab-review',remembered));
 assert.equal(request('learning/vocab-review?stage=1').items[0].expression,'joyful');
 assert.equal(overview().review_cohorts.vocab.all[1],1);
 action('vocab_delete',{id});assert.equal(overview().vocabulary,1);
 const scrap=action('daily_scrap_add',{post_id:'post'});assert.ok(state.daily[0].scrapped);
 const route='studio/shared-recording/'+scrap.id,clip={action:'share',audio:'UklGRg==',reference:'A little joy'};
 assert.throws(()=>request(route,clip));
 request(route,{...clip,consent:true});
 assert.equal(request(route).recording.sample_audio,'data:audio/wav;base64,UklGRg==');
 assert.equal(request(route,{action:'delete'}).recording,null);
 action('scrap_update',{id:scrap.id,memo:'lovely'});
 action('scrap_progress',{id:scrap.id,lesson:{step:1,total:3,done:false,missed:[]}});
 assert.equal(request('learning/search?q=lovely').items[0].kind,'scrap');
 action('scrap_delete',{id:scrap.id});assert.equal(state.daily[0].scrapped,false);
});

test('writing and journal corrections use only the sample feedback and keep revisions separate',()=>{
 const {state,request,overview}=preview();
 const path='learning/vocab-practice',row={id:'v',kind:'vocab',original:'I goed home.'};
 assert.equal(request(path+'?kind=vocab&id=v').ai_enabled,false);
 const draft=request(path,{...row,action:'save',revision:0});
 assert.equal(draft.practice.original,row.original);
 state.sampleCorrection=()=>({corrected:'I went home.',feedback:'[필수 교정] I goed → I went\n[샘플] went'});
 const corrected=request(path,{...row,action:'correct',consent:true,revision:1});
 const keys=corrected.candidates.map(r=>r.key);
 assert.equal(request(path,{...row,action:'save_mistakes',revision:2,keys}).saved,1);
 state.entries=[{entry_id:'journal',day:state.today,...corrected.practice}];
 const mistakes='learning/mistakes';
 assert.ok(request(mistakes+'?entry_id=journal').candidates[0].saved);
 const id=request(mistakes).items[0].id;
 request(mistakes,{action:'review',id,remembered:true});assert.equal(overview().mistake_progress.waiting,1);
 request(mistakes,{action:'delete',id});
 assert.equal(request(mistakes,{action:'save',entry_id:'journal',keys}).saved,1);
});

test('material notes, private annotations, lesson edits and reading offsets are source scoped',()=>{
 const {request,action,overview}=preview();
 const [item]=request('studio/materials?lesson=b').items;
 const id=item.id;
 assert.equal(request('studio/materials?lesson=unknown').total,0);
 action('lesson_annotation',{note_id:id,marks:[{start:0,end:2,type:'underline'}],revision:'rev'});
 action('vocab_add',{material_id:id,expression:'Remember',meaning:'기억하다'});
 const detail=request('studio/materials?id='+id);
 assert.equal(detail.annotations[0].revision,'rev');assert.equal(detail.student_notes.length,1);
 action('student_lesson_note_edit',{note_id:'n',text:'A private edit'});
 const rows=request('studio/workspace').items;
 assert.equal(rows.find(r=>r.id==='n').text,'Talk about today.');
 assert.equal(rows.find(r=>r.kind==='student_lesson_note_edit').text,'A private edit');
 request('learning/position',{kind:'material',id,part:'text',fingerprint:'12345678:80',offset:22});
 assert.equal(request('learning/position?kind=material&id='+id).position.offset,22);
 assert.equal(overview().last_material_read,id);
 assert.throws(()=>request('studio/materials?id=unknown'));
});

test('sample tasks keep the chosen order',()=>{
 const {task}=preview();task('add',{text:'One'});
 const ids=task('add',{text:'Two'}).map(t=>t.id).reverse();
 assert.equal(task('reorder',{ids}).map(t=>t.position).join(),'1,0');
 assert.throws(()=>task('reorder',{ids:['missing']}));
});

test('sample task can move across groups while editing without losing its settings',()=>{
 const {task,request}=preview();
 const first=request('learning/tasks',{action:'group_add',name:'Website',color:'#aabbcc'}).groups[0].id;
 const second=request('learning/tasks',{action:'group_add',name:'Study',color:'#bbccdd'}).groups[1].id;
 const original=task('add',{text:'Link Kakao',deadline:'2027-01-07',urgent:true,color:'#abcdef'})[0];
 const id=original.id;
 task('reorder',{ids:[id]});
 const moved=task('move_group',{id,group_id:first})[0];
 assert.equal(moved.group_id,first);assert.equal(moved.position,null);
 const edited=task('edit',{id,text:'Connect Kakao',group_id:second})[0];
 assert.equal(edited.group_id,second);assert.equal(edited.text,'Connect Kakao');
 assert.equal(edited.color,original.color);assert.equal(edited.deadline,original.deadline);assert.equal(edited.urgent,true);
 assert.throws(()=>task('move_group',{id,group_id:'missing'}));
 assert.equal(task('move_group',{id,group_id:null})[0].group_id,null);
});

test('sample drag uses insertion anchors and returns owner-local undo information',()=>{
 const {task,request}=preview();
 const group=request('learning/tasks',{action:'group_add',name:'Website',color:'#abcdef'}).groups[0].id;
 const a=task('add',{text:'A',important:true})[0].id;
 const b=task('add',{text:'B',group_id:group})[0].id;
 const c=task('add',{text:'C',group_id:group})[0].id;
 task('reorder',{ids:[b,c]});
 const move=request('learning/tasks',{action:'move_group',id:a,group_id:group,expected_group_id:null,placement:'before',anchor_id:c});
 assert.equal(move.items.find(t=>t.id===a).position,1);
 assert.equal(move.items.find(t=>t.id===a).important,true);
 assert.equal(move.move_undo.expected_group_id,group);
 assert.throws(()=>task('move_group',{id:a,group_id:null,placement:'after',anchor_id:c}));
 assert.equal(request('learning/tasks').items.find(t=>t.id===a).group_id,group);
 const undo=request('learning/tasks',move.move_undo);
 assert.equal(undo.items.find(t=>t.id===a).group_id,null);
 assert.equal(undo.items.filter(t=>t.group_id===group).length,2);
});
