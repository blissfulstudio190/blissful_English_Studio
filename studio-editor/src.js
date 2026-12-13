import { Edit, Canvas, Controls, Timeline, UIController, VideoExporter } from '@shotstack/shotstack-studio';
import { createProject } from './project.mjs';
const channel='blissful-shotstack-v1';
const origin=location.origin;
const $=id=>document.getElementById(id);
const message=t=>{$('message').textContent=t;};
let token=null,edit,canvas,timeline,ui,controls,aborter=null,loading=false;
const buttons=['play','pause','undo','redo','export'];
const enable=on=>buttons.forEach(id=>$(id).disabled=!on);
function post(type,data={}){parent.postMessage({channel,type,token,...data},origin)}
async function mount(snapshot){
  const project=createProject(snapshot);
  edit=new Edit(project);canvas=new Canvas(edit);ui=UIController.create(edit,canvas);
  await canvas.load();await edit.load();
  timeline=new Timeline(edit,$('timeline'),{resizable:true});await timeline.load();
  controls=new Controls(edit);await controls.load();
  canvas.zoomToFit();
  enable(true);message('Ready · slides, narration, music and captions are separate tracks.');
  post('loaded');
}
window.addEventListener('message',async e=>{
  if(e.source!==parent||e.origin!==origin||e.data?.channel!==channel||e.data.type!=='init'||loading||token)return;
  token=e.data.token;loading=true;
  try{await mount(e.data.snapshot)}catch(err){message('Editor initialization failed: '+(err?.message||'Unsupported browser'));post('failed',{message:err?.message||'Editor initialization failed.'});}
});
$('play').onclick=()=>edit?.play();
$('pause').onclick=()=>edit?.pause();
$('undo').onclick=()=>edit?.undo();
$('redo').onclick=()=>edit?.redo();
$('export').onclick=async()=>{
  if(!edit||aborter)return;
  if(edit.totalDuration>180.001){message('Please keep the video under 180 seconds.');return;}
  enable(false);edit.pause();aborter=new AbortController();$('cancel').hidden=false;
  try{
    const exporter=new VideoExporter(edit,canvas);
    const blob=await exporter.exportBlob({signal:aborter.signal,onProgress:(fraction,stage)=>message('Export '+Math.round(fraction*100)+'% · '+stage)});
    if(!(blob instanceof Blob)||!blob.size)throw Error('Empty export.');
    // Always send the result back to the parent, which enforces the website's media cap.
    post('exported',{blob});message('MP4 exported to Content Studio.');
  }catch(err){message(aborter.signal.aborted?'Export cancelled.':'Export failed: '+(err?.message||'Unsupported format'));}
  finally{aborter=null;$('cancel').hidden=true;enable(true);}
};
$('cancel').onclick=()=>aborter?.abort();
window.addEventListener('pagehide',()=>{aborter?.abort();try{edit?.pause();controls?.dispose?.();timeline?.dispose?.();ui?.dispose?.();canvas?.dispose?.();edit?.dispose?.()}catch{}});
post('ready');
