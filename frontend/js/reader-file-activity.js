// One Reader instance owns its upload notice; late completions cannot clear newer work.
function createReaderFileActivity({paint,hide,prepareDisplayedSheet}){
 let version=0;
 function reset(){version++;hide()}
 function show(message,name){paint(message,name||'');return ++version}
 async function finish(token,opened=false){
  if(token!==version)return;
  try{if(opened)await prepareDisplayedSheet()}finally{if(token===version)reset()}
 }
 return Object.freeze({reset,show,finish});
}
