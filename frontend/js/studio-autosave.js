// One timer and at most one write per editor. Domains own the payload,
// permissions, revision checks and acknowledgement of the exact saved draft.
(function(root){
 function createQueue({delay=900,pending,write,valid=()=>true,drain=false,onIdle=()=>{}}){
  let timer=null,flight=null;
  function cancel(){if(timer!==null)clearTimeout(timer);timer=null}
  function schedule(){
   cancel();
   if(valid()&&pending())timer=setTimeout(()=>{void flush().catch(()=>{})},delay);
  }
  function flush(){
   cancel();
   if(flight)return flight;
   if(!valid()||!pending())return Promise.resolve(false);
   let ok=false;
   async function run(){
    do{
     if(await write()===false)return false;
    }while(drain&&valid()&&pending());
    return true;
   }
   flight=run().then(result=>{ok=result;return result}).finally(()=>{
    flight=null;
    if(valid()){
     onIdle(ok);
     if(ok&&pending())schedule();
    }
   });
   return flight;
  }
  async function settle(){
   cancel();
   while(flight||(valid()&&pending())){
    if(!await flush())return false;
   }
   return !pending();
  }
  return {schedule,flush,settle,cancel,get flight(){return flight}};
 }

 function create({delay=900,valid=()=>true,snapshot,write,initial,onState=()=>{}}){
  let saved=initial,failed=false,disposed=false;
  const dirty=()=>snapshot()!==saved;
  const current=()=>!disposed&&valid();
  const state=()=>({dirty:dirty(),saving:!!queue.flight,failed});
  function paint(){if(current())onState(state())}
  const queue=createQueue({delay,valid:current,pending:dirty,onIdle:paint,async write(){
   const value=snapshot();failed=false;
   try{await write(value);saved=value;return true}
   catch(error){failed=true;if(current())onState({...state(),error});return false}
  }});
  function schedule(){paint();queue.schedule()}
  async function flush(){
   if(!current())return false;
   if(queue.flight&&!await queue.flight)return false;
   if(!current())return false;
   if(!dirty())return true;
   const result=queue.flush();paint();return result;
  }
  async function settle(){while(current()&&(queue.flight||dirty())){if(!await flush())return false}return !dirty()}
  return {schedule,flush,settle,dirty,state,acknowledge(value){saved=value;failed=false;paint()},cancel:queue.cancel,dispose(){disposed=true;queue.cancel()}};
 }
 root.StudioAutosave=Object.freeze({createQueue,create});
})(typeof globalThis!=='undefined'?globalThis:window);
