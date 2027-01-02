import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../frontend/pages/student-learning.html',import.meta.url),'utf8');
const js=fs.readFileSync(new URL('../frontend/js/learning-progress.js',import.meta.url),'utf8');

test('To-do add and edit keep recurrence and date but never show a category picker',()=>{
  const section=html.slice(html.indexOf('id="learningTasks"'),html.indexOf('id="reviewPathOverview"'));
  assert.doesNotMatch(section,/학습 유형|learningTaskCategory|study-category-options/);
  assert.doesNotMatch(js,/learningTaskCategory/);
  for(const suffix of ['', 'Edit']){
    assert.match(section,new RegExp('id="learningTaskRepeat'+suffix+'"'));
    assert.match(section,new RegExp('id="learningTaskDeadline'+suffix+'"'));
  }
});

test('To-do add and edit submit without category; settings do not overwrite old categories',async()=>{
  const calls=[],ids=new Map();
  for(const id of html.matchAll(/id="(learningTask[^"]+)"/g)){
    ids.set('#'+id[1],{value:'',checked:false,disabled:false,hidden:false,open:false,
      classList:{toggle(){}},addEventListener(){},focus(){},close(){}});
  }
  const context=vm.createContext({
    $:selector=>{assert.ok(ids.has(selector),'Unexpected control: '+selector);return ids.get(selector)},
    changeLearningTask:async data=>{calls.push(JSON.parse(JSON.stringify(data)));return true},
    parkInlineForm(){},openInlineForm(){},today:()=> '2027-01-02'
  });
  vm.runInContext(js.slice(js.indexOf('function setTaskDate('),js.indexOf('function dismissTaskUndo('))+
    js.slice(js.indexOf("for(const suffix of ['', 'Edit'])"),js.indexOf('const progressPeriods=')),context);

  const get=id=>ids.get('#learningTask'+id);
  const submit={preventDefault(){}};
  get('Text').value='외부 백업';
  get('Urgent').checked=true;
  get('Deadline').value='2027-01-04';
  await get('Form').onsubmit(submit);
  assert.deepEqual(calls[0],{action:'add',text:'외부 백업',urgent:true,important:false,deadline:'2027-01-04',repeat_daily:false});
  assert.equal(get('Text').value,'');
  get('Text').value='Daily walk';
  get('Repeat').checked=true;
  vm.runInContext("syncTaskOptions('')",context);
  assert.equal(get('Deadline').disabled,true);
  await get('Form').onsubmit(submit);
  assert.deepEqual(calls[1],{action:'add',text:'Daily walk',urgent:false,important:false,deadline:null,repeat_daily:true});
  assert.equal(get('Deadline').disabled,false);

  vm.runInContext("openLearningTaskDeadline({id:'old',category:'read',deadline:'2027-01-04'}, {})",context);
  get('DeadlineEdit').value='2027-01-05';
  get('DeadlineEditForm').onsubmit(submit);
  assert.deepEqual(calls[2],{action:'settings',id:'old',deadline:'2027-01-05',repeat_daily:false});
  vm.runInContext("openLearningTaskDeadline({id:'homework',note_id:'n1',category:'read'}, {})",context);
  assert.equal(get('RepeatEdit').disabled,true);
  assert.equal(get('RepeatEdit').checked,false);
});
