// Domain-specific stores retain their own validation, versions and permissions.
// One debounced, serial save runner prevents racing writes and stale timers.
(function(root){
 function createTimer(delay=900){
  let timer=null;
  const cancel=()=>{if(timer!==null)clearTimeout(timer);timer=null};
  return {cancel,schedule(fn){cancel();timer=setTimeout(()=>{timer=null;fn()},delay)}};
 }
 function create({delay=900,valid=()=>true,snapshot,write,initial,onState=()=>{}}){
  const timer=createTimer(delay);
  let saved=initial,flight=null,failed=false,disposed=false;
  const dirty=()=>snapshot()!==saved;
  const state=()=>({dirty:dirty(),saving:!!flight,failed});
  function paint(){if(!disposed&&valid())onState(state())}
  function schedule(){if(disposed||!valid())return;paint();if(dirty())timer.schedule(()=>void flush());else timer.cancel()}
  async function flush(){
   timer.cancel();
   if(disposed||!valid())return false;
   if(flight){await flight;if(failed)return false;return dirty()?flush():true}
   if(!dirty())return true;
   const value=snapshot();failed=false;
   flight=(async()=>{try{await write(value);saved=value;return true}catch(e){failed=true;if(valid())onState({...state(),error:e});return false}})();
   paint();let ok;try{ok=await flight;return ok}finally{flight=null;paint();if(ok&&dirty()&&valid()&&!disposed)schedule()}
  }
  async function settle(){while(dirty()&&valid()&&!disposed){if(!await flush())return false}return !dirty()}
  return {schedule,flush,settle,dirty,state,acknowledge(value){saved=value;failed=false;paint()},cancel:timer.cancel,dispose(){disposed=true;timer.cancel()}};
 }
 root.StudioAutosave=Object.freeze({createTimer,create});
})(typeof globalThis!=='undefined'?globalThis:window);
