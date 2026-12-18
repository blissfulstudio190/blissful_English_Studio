// Persist only an owner-scoped source ID, text fingerprint and UTF-16 boundary.
// A changed passage deliberately starts at the beginning, never a wrong offset.
(function(root){
 function fingerprint(text){let hash=2166136261;for(let i=0;i<text.length;i++){hash^=text.charCodeAt(i);hash=Math.imul(hash,16777619)}return (hash>>>0).toString(16).padStart(8,'0')+':'+text.length}
 function create({text,source,read,write,valid,onRestore=()=>{},now=Date.now}){
  const mark=fingerprint(text);
  let last=0,ack=-1,requested=false,started=false,lastWrite=0,flight=Promise.resolve();
  if(source)Promise.resolve(read(source)).then(result=>{
   if(!valid()||started||!result||result.fingerprint!==mark)return;
   last=ack=Math.max(0,Math.min(text.length-1,result.offset||0));onRestore(last);
  }).catch(()=>{});
  function flush(){
   if(!source||!requested||!valid()||last===ack)return flight;
   const value=last;ack=value;lastWrite=now();
   flight=flight.catch(()=>{}).then(()=>valid()?write({...source,offset:value,fingerprint:mark}):null).catch(()=>{if(ack===value)ack=-1});
   return flight;
  }
  return {start(){started=true;return last},update(pos){if(!source||!Number.isInteger(pos)||pos<0||pos>=text.length)return;started=requested=true;last=pos;if(now()-lastWrite>=3000)void flush()},flush,get offset(){return last}};
 }
 root.StudioReadingPosition=Object.freeze({create,fingerprint});
})(globalThis);
