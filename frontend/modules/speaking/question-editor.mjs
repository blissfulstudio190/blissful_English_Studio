// Teacher's question bank page. It edits the same catalog that the exams read.
import {createSpeakingExam} from './exam-data.mjs';

const $=id=>document.getElementById(id),exam=createSpeakingExam();
let settings,rows=[],visible=[],selected=null,dirty=false;
const say=text=>{$('status').textContent=text;};
const reasons={wording:'표현',facts:'정보',duplicate:'유사 문항',image:'사진',level:'난이도'};
const available=q=>exam.available(q.bankKey||'opic:intro');
const discard=()=>!dirty||confirm('저장하지 않은 내용을 버릴까요?');
async function request(body,draft=false){
 const response=await fetch('/api/admin/question-bank'+(draft?'/draft':''),{
  method:body?'POST':'GET',credentials:'same-origin',cache:'no-store',
  headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(body)});
 const result=await response.json();
 if(!response.ok)throw Error(result.error||'요청 실패');
 return result;
}
function edit(q){
 selected=q;dirty=false;
 const id=q?.itemId,entry=settings.changes.find(x=>x.id===id),stat=settings.stats[id];
 $('editor').reset();$('editor').hidden=false;$('create').hidden=!!q;
 $('generator').hidden=!settings.ai;
 $('title').textContent=q?id+' · '+q.type:'새 문항';
 $('list').value=id||'';
 const reports=Object.entries(settings.reports[id]||{}).map(([k,n])=>reasons[k]+' '+n+'건');
 $('facts').textContent=[...(stat?['실전 분석 '+stat.count+'명 중 과제 수행 개선 필요 '+stat.needs+'명','자동 난이도 '+(stat.level||'산정 중')]:[]),...reports].join(' · ');
 $('resolve').parentElement.hidden=!reports.length;
 $('context').textContent=q?exam.taskContext(q):'';
 const pic=q&&exam.pictureDetails(q);
 $('photo').hidden=$('sample').hidden=!pic;
 if(pic)$('photo').src=pic.src;
 $('example').value=pic?.example||'';
 $('prompt').readOnly=id==='opic:intro#0';
 $('prompt').value=q?.prompt||'';$('hint').value=q?.hint||'';
 $('difficulty').value=entry?.difficulty||0;
 $('disabled').checked=!!entry?.disabled;$('equivalent').value=entry?.equivalent||'';
 $('disabled').disabled=$('equivalent').disabled=!q||id==='opic:intro#0';
 say('');
}
function filter(prefer){
 const key=$('search').value.trim().toLowerCase(),mode=$('filter').value.toLowerCase();
 visible=rows.filter(q=>(mode==='flag'?settings.reports[q.itemId]:mode==='off'?!available(q):q.itemId.startsWith(mode))&&
  [q.itemId,q.type,q.prompt,q.itemId.startsWith('toss')?'TOEIC Speaking':'OPIc'].join(' ').toLowerCase().includes(key));
 $('list').replaceChildren(...visible.map(q=>new Option((available(q)?'':'중지 · ')+q.itemId+' · '+q.prompt.slice(0,50),q.itemId)));
 $('count').textContent=visible.length+' / '+rows.length;
 if(!dirty&&visible.length)edit(visible.find(q=>q.itemId===prefer)||visible[0]);
 else if(!dirty)$('editor').hidden=true;
 else $('list').value=selected?.itemId||'';
}
function load(value){
 settings=value;exam.configure(settings);rows=exam.catalog();dirty=false;
 if(value.id){$('search').value='';$('filter').value='';}
 filter(value.id);
}
function move(i){
 if(visible[i]&&discard())edit(visible[i]);else $('list').value=selected?.itemId||'';
}
$('search').oninput=$('filter').onchange=()=>filter();
$('prev').onclick=()=>move($('list').selectedIndex-1);
$('next').onclick=()=>move($('list').selectedIndex+1);
$('list').onchange=()=>move($('list').selectedIndex);
$('add').onclick=()=>{if(settings&&discard())edit(null);};
$('editor').oninput=e=>{dirty=true;if(e.target.id!=='reviewed')$('reviewed').checked=false;};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
async function run(fn){
 for(const node of document.querySelectorAll('section button,section input,section select,fieldset'))node.disabled=true;
 try{await fn();}catch(error){say(error.message);}
 finally{for(const node of document.querySelectorAll('section button,section input,section select,fieldset'))node.disabled=false;}
}
$('generate').onclick=()=>run(async()=>{
 if($('prompt').value&&!confirm('작성한 문제를 새 초안으로 바꿀까요?'))return;
 say('초안 작성 중…');
 const draft=await request({new:$('kind').value,topic:$('topic').value,consent:true},true);
 $('prompt').value=draft.prompt;$('reviewed').checked=false;dirty=true;say('검수 후 저장하세요.');
});
function validate(change){
 const group=change.id?.split('#')[0];
 if(change.equivalent&&!rows.some(q=>q.itemId===change.equivalent&&available(q)))throw Error('사용 가능한 문항 번호를 입력하세요.');
 if(change.prompt&&!selected?.picture&&!change.disabled&&!change.equivalent){
  const found=rows.find(q=>q.itemId!==change.id&&available(q)&&exam.similar(q.prompt,change.prompt));
  if(found)throw Error('유사 문항을 확인하세요 · '+found.itemId);
 }
 if(!change.disabled&&!change.equivalent)return;
 const pool=group.replace(/:[^:]+$/,'');
 const others=new Set(rows.filter(q=>q.bankKey!==group&&q.bankKey?.startsWith(pool+':')&&available(q)).map(q=>q.bankKey));
 if(others.size<(['toss:read','toss:picture'].includes(pool)?2:1))throw Error('출제에 필요한 최소 문항을 유지하세요.');
}
$('editor').onsubmit=e=>{
 e.preventDefault();
 void run(async()=>{
  const id=selected?.itemId,entry=settings.changes.find(row=>row.id===id);
  const change=id?{id,version:entry?.version||0}:{new:$('kind').value};
  for(const key of ['prompt','hint','example','equivalent'])change[key]=$(key).value.trim();
  for(const key of ['disabled','resolve','reviewed'])change[key]=$(key).checked;
  change.difficulty=Number($('difficulty').value);
  if(!change.prompt)throw Error('문제를 입력하세요.');
  if(selected)for(const key of ['prompt','hint','example'])if($(key).value===(key==='example'?exam.pictureDetails(selected)?.example:selected[key]))change[key]=entry?.[key]||'';
  if(id==='opic:intro#0')change.prompt='';
  validate(change);load(await request(change));say('저장했습니다.');
 });
};
void run(async()=>load(await request()));
