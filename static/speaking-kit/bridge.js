// Network contract and host callbacks live here. Widgets depend only on the injected ports.
import {planner,archiveList,el,action,plot,pending,pair} from './ui.js';
export {pair};
export {reviewCard} from './ui.js';
export {examReport,previousExam,pickChecks,combineChecks} from './exam-report.js';
for(const path of ['speaking-review.css','speaking-kit/style.css']){
 const href='/static/'+path;
 if(!document.querySelector('link[href="'+href+'"]')){
  const link=document.createElement('link');link.rel='stylesheet';link.href=href;document.head.append(link);
 }
}
export function bridge(owner,valid,options={}){
 let cache;
 const check=()=>{if(!valid())throw Error('계정을 다시 확인하세요.');};
 async function request(path,data){
  check();
  if(options.request){
   const value=await options.request(path,data);check();return value;
  }
  const response=await fetch('/api/studio/speaking-'+path,{method:data?'POST':'GET',cache:'no-store',credentials:'same-origin',
   headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:data?JSON.stringify(data):undefined});
  const value=await response.json();check();
  if(!response.ok)throw Error(value.error||'저장할 수 없습니다.');
  return value;
 }
 const endpoint='plan?'+new URLSearchParams({owner});
 return {...options,valid,
  state:()=>cache??=request(endpoint).catch(e=>{cache=null;throw e;}),
  async update(data){
   const value=await request('plan',{...data,owner});
   cache=Promise.resolve(value);return value;
  },
  // Sample sessions keep text only and never expose an audio address.
  audio(r,i){
   if(options.request||!r.archived||!r.tasks[i]?.recorded)return '';
   return '/api/studio/speaking-answers?'+new URLSearchParams({owner,attempt:r.attempt,audio:i});
  },
  async detail(r){
   const url='answers?'+new URLSearchParams({owner,attempt:r.attempt});
   const data=await request(url);
   if(data.textOnly)return data;
   return {...data,answers:data.answers.map((a,i)=>{
    const src='/api/studio/speaking-'+url+'&audio='+i;
    return {...a,url:src,before:a.before?{...a.before,url:src+'&before=1'}:null};
   })};
  },
  async answers(r){return (await this.detail(r)).answers;},
  async comment(r,data){return (await request('comment',{...data,owner,attempt:r.attempt})).comment;},
  async results(){
   const value=await request('results');
   if(value.account!==String(owner))throw Error('계정을 확인하세요.');
   return value.rows;
  }
 };
}
export function hub(host,exam,ports){
 const nav=el('div','','sk-bar sk-nav'),panel=el('div');
 let version=0;
 async function toggle(b,key){
  const close=b.getAttribute('aria-expanded')==='true',token=++version;
  ports.stop?.();
  for(const other of nav.children)other.setAttribute('aria-expanded','false');
  panel.replaceChildren();
  if(close)return;
  b.setAttribute('aria-expanded','true');
  panel.append(el('p','불러오는 중…'));
  try{
   const [rows,state]=await Promise.all([ports.results(),ports.state()]);
   if(token!==version||!ports.valid()||!panel.isConnected)return;
   panel.replaceChildren();
   const history=rows.filter(r=>r.exam===exam);
   if(key==='plan')planner(panel,exam,history,ports,state);
   else if(key==='best'){
    const favorites={...ports,onStar:renderFavorites};
    function renderFavorites(current){
     if(token===version&&ports.valid()&&panel.isConnected)archiveList(panel,history,favorites,current.stars);
    }
    renderFavorites(state);
   }else archiveList(panel,history,ports);
  }catch{if(token===version)panel.textContent='불러올 수 없습니다. 다시 열어 주세요.';}
 }
 for(const [key,text,short] of [['plan','My Study Plan','Plan'],['history','Previous Results','Results'],['best','My Best Answers','Best Answers']]){
  const b=action('',control=>toggle(control,key));
  b.setAttribute('aria-label',text);b.setAttribute('aria-expanded','false');
  b.append(el('span',text,'sk-full-label'),el('span',short,'sk-short-label'));nav.append(b);
 }
 host.replaceChildren(nav,panel);
}
export async function overview(host,exam,history,ports,open){
 host.append(plot(exam,history,open));
 const detail=el('details','','sk-box');detail.append(el('summary',ports.teacher?'Next Lesson':'My Study Plan'));host.append(detail);
 try{
  const state=await ports.state();
  if(ports.valid()&&detail.isConnected)planner(detail,exam,history,ports,state);
 }catch{detail.append(el('p','학습 계획을 불러올 수 없습니다.'));}
}
export async function inbox(host,ports){
 const data=await ports.state();
 if(ports.valid())pending(host,data,ports);
}
