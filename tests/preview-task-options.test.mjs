import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync(new URL('../frontend/pages/student-learning.html',import.meta.url),'utf8');
const js=fs.readFileSync(new URL('../frontend/js/learning-progress.js',import.meta.url),'utf8');
test('To-do settings omit category and include date shortcuts and weekly options',()=>{
 const section=html.slice(html.indexOf('id="learningTasks"'),html.indexOf('id="reviewPathOverview"'));
 assert.doesNotMatch(section,/학습 유형|learningTaskCategory|study-category-options/);
 assert.doesNotMatch(js,/learningTaskCategory/);
 for(const suffix of ['', 'Edit'])for(const key of ['Repeat','Days','Today','Tomorrow','Deadline'])assert.match(section,new RegExp('id="learningTask'+key+suffix+'"'));
 assert.equal((section.match(/STUDIO_INCLUDE:frontend\/shared\/task-repeat-options.html/g)||[]).length,2);
});
test('To-do settings, retries and legacy homework remain compatible',async()=>{
 const calls=[],ids=new Map(),events=new Map();
 for(const m of html.matchAll(/id="(learningTask[^"]+)"/g)){
  ids.set('#'+m[1],{value:'',checked:false,disabled:false,hidden:false,open:false,textContent:'',
   classList:{toggle(){}},addEventListener(name,fn){events.set(m[1]+':'+name,fn)},focus(){},close(){}});
 }
 let success=true;
 const ctx=vm.createContext({
  $:selector=>ids.get(selector)||null,changeLearningTask:async data=>{calls.push(JSON.parse(JSON.stringify(data)));return success},
  parkInlineForm(){},openInlineForm(){},fillTaskGroups(select,groups,value){select.value=value},today:()=> '2027-01-02',learningTaskBusy:false,taskRequestDraft:null,
  document:{addEventListener(){}},window:{addEventListener(){}},localStorage:{getItem(){},setItem(){}},
 });
 vm.runInContext(js.slice(js.indexOf('function setTaskDate('),js.indexOf('function dismissTaskUndo('))+
 js.slice(js.indexOf('function taskSortKey('),js.indexOf('async function refreshTaskSnapshot(')),ctx);
 const get=id=>ids.get('#learningTask'+id),submit={preventDefault(){}};
 get('Text').value='외부 백업';get('Urgent').checked=true;
 events.get('learningTaskTomorrow:click')();
 success=false;await get('Form').onsubmit(submit);const first=calls[0];
 assert.equal(first.deadline,'2027-01-03');assert.equal(first.category,undefined);
 assert.equal(get('Text').value,'외부 백업');success=true;
 await get('Form').onsubmit(submit);assert.equal(calls[1].request_id,first.request_id);assert.equal(get('Text').value,'');
 get('Text').value='Daily walk';get('Repeat').value='daily';events.get('learningTaskRepeat:change')();
 assert.equal(get('Deadline').disabled,true);await get('Form').onsubmit(submit);
 assert.deepEqual(calls[2].repeat_days,[]);assert.equal(calls[2].repeat_daily,true);assert.equal(calls[2].deadline,null);
 get('Text').value='Weekly exercise';get('Repeat').value='weekly';events.get('learningTaskRepeat:change')();
 assert.equal(get('Day5').checked,true);get('Day0').checked=true;await get('Form').onsubmit(submit);
 assert.deepEqual(calls[3].repeat_days,[0,5]);assert.equal(calls[3].repeat_daily,false);
 vm.runInContext("openLearningTaskDeadline({id:'old',category:'read',repeat_days:[2]}, {})",ctx);
 assert.equal(get('RepeatEdit').value,'weekly');assert.equal(get('DayEdit2').checked,true);
 get('DeadlineEditForm').onsubmit(submit);assert.deepEqual(calls[4],{action:'settings',id:'old',deadline:null,repeat_daily:false,repeat_days:[2]});
 vm.runInContext("openLearningTaskDeadline({id:'hw',note_id:'n1',category:'read',deadline:'2027-01-04'}, {})",ctx);
 assert.equal(get('RepeatEdit').disabled,true);assert.equal(get('RepeatEdit').value,'');assert.equal(get('DeadlineEdit').value,'2027-01-04');
});

test('Independent Today, Important and Urgent stripes survive a custom task color',()=>{
 const ctx=vm.createContext({});
 vm.runInContext(js.slice(js.indexOf('function paintTaskRowColor('),js.indexOf('// Update only the date lines')),ctx);
 const row={dataset:{taskTone:'urgent',important:'true',urgent:'true'},classList:{contains:key=>key==='task-today'},style:{}};
 ctx.paintTaskRowColor(row);
 assert.equal(row.style.boxShadow,'inset 3px 0 #ad4450, inset 6px 0 #b18432, inset 9px 0 #66a36b');
 row.dataset.customColor='#998877';ctx.paintTaskRowColor(row);
 assert.match(row.style.backgroundColor,/#998877/);
 assert.match(row.style.boxShadow,/inset 3px 0 #ad4450, inset 6px 0 #998877, inset 9px 0 #b18432, inset 12px 0 #66a36b/);
 row.dataset.customColor='#0000ff';ctx.paintTaskRowColor(row);
 assert.equal(row.style.boxShadow,'inset 3px 0 #ad4450, inset 6px 0 #b18432, inset 9px 0 #66a36b, inset 12px 0 #0000ff');
 delete row.dataset.customColor;row.dataset.taskTone='complete';ctx.paintTaskRowColor(row);
 assert.equal(row.style.backgroundColor,'');assert.equal(row.style.boxShadow,'');
});


test('Expired rows hide custom color without discarding it; reopening restores it',()=>{
 const ctx=vm.createContext({});
 vm.runInContext(js.slice(js.indexOf('function paintTaskRowColor('),js.indexOf('// Update only the date lines')),ctx);
 const row={dataset:{taskTone:'expired',customColor:'#d35f94'},classList:{contains:()=>false},style:{}};
 ctx.paintTaskRowColor(row);
 assert.equal(row.style.backgroundColor,'');assert.equal(row.style.boxShadow,'');
 assert.equal(row.dataset.customColor,'#d35f94');
 row.dataset.taskTone='normal';ctx.paintTaskRowColor(row);
 assert.match(row.style.backgroundColor,/#d35f94/);assert.match(row.style.boxShadow,/#d35f94/);
});

test('Add toolbar keeps priority controls inside the single options disclosure',()=>{
 const form=html.slice(html.indexOf('<form id="learningTaskForm"'),html.indexOf('</form>',html.indexOf('<form id="learningTaskForm"')));
 const disclosure=form.slice(form.indexOf('<details id="learningTaskDeadlineControl"'),form.indexOf('</details>'));
 for(const id of ['learningTaskUrgent','learningTaskImportant','learningTaskRepeat','learningTaskDeadline'])assert.match(disclosure,new RegExp('id="'+id+'"'));
 assert.doesNotMatch(form.slice(0,form.indexOf('<details')), /learningTaskUrgent|learningTaskImportant/);
});

test('group drop targets distinguish before, after, header, archived and auto-sort',()=>{
 const ctx=vm.createContext({});
 vm.runInContext(js.slice(js.indexOf('function taskDragTarget('),js.indexOf('function endTaskDrag(')),ctx);
 const section={dataset:{groupId:'web'}},source={dataset:{groupId:''}};
 const row=(taskId,taskTone='normal')=>({dataset:{taskId,taskTone},getBoundingClientRect:()=>({top:100,height:80})});
 const element=(group,item=null)=>({closest:s=>s==='.task-group'?group:item});
 const list={contains:s=>s===section||s===source},session={id:'a',group:'',auto:false};
 const target=row('b');
 assert.equal(ctx.taskDragTarget(list,session,element(section,target),101).placement,'before');
 assert.equal(ctx.taskDragTarget(list,session,element(section,target),178).placement,'after');
 assert.equal(ctx.taskDragTarget(list,session,element(section,target),178).anchor_id,'b');
 assert.equal(ctx.taskDragTarget(list,session,element(section),100).placement,'end');
 assert.equal(ctx.taskDragTarget(list,session,element(source,row('a')),100),null);
 assert.equal(ctx.taskDragTarget(list,session,element(section,row('done','complete')),100),null);
 session.auto=true;
 assert.equal(ctx.taskDragTarget(list,session,element(section,target),178).group,'web');
 assert.equal(ctx.taskDragTarget(list,session,element(section,target),178).placement,undefined);
 assert.equal(ctx.taskDragTarget(list,session,element(source,target),178),null);
});

test('real task mutation uses server-provided move undo and suppresses a new undo on reversal',async()=>{
 const items=[{id:'a',group_id:'web',position:2,done:false}];
 const moveUndo={action:'move_group',id:'a',group_id:null,expected_group_id:'web',placement:'start',expected_position:2};
 const calls=[],offered=[],status={textContent:''},root={getClientRects:()=>[{}]};
 const ctx=vm.createContext({
  $:s=>s==='#learningTaskStatus'?status:s==='#learningTasks'?root:null,
  learningTaskBusy:false,local:false,learningOverviewSequence:1,taskReadVersion:0,
  currentStudioView:'myLessons',qaIdentity:()=> 'fixture',canUseVocabulary:()=>true,studioLearningInteractive:()=>true,
  taskSnapshotPath:p=>p,api:async(path,data)=>{calls.push(data);return {items,groups:[],move_undo:moveUndo}},
  paintLearningTasks(){},dismissTaskUndo(){},offerTaskUndo:(...params)=>offered.push(params)
 });
 vm.runInContext(js.slice(js.indexOf('async function changeLearningTask('),js.indexOf("$('#learningTaskNewGroup').onclick")),ctx);
 assert.equal(await ctx.changeLearningTask({action:'move_group',id:'a',group_id:'web'}),true);
 assert.deepEqual(offered,[['a',false,moveUndo]]);
 assert.equal(await ctx.changeLearningTask(moveUndo,{offerMoveUndo:false}),true);
 assert.equal(offered.length,1);assert.equal(calls.length,2);
});
