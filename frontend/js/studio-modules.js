// The one door from this page's shared scripts to the ES modules in frontend/modules.
// A module sees only the services handed to it; this page sees only what its factory returns.
const studioModules=(()=>{
 const loading=new Map(),failures=new Map();let manifest;
 function files(name){
  manifest??=JSON.parse(document.getElementById('studioModules')?.textContent||'{}');
  return manifest[name];
 }
 function load(name){
  if(loading.has(name))return loading.get(name);
  const urls=files(name);
  if(!urls)return Promise.reject(Error('화면을 불러오지 못했습니다. 페이지를 새로고침해 주세요.'));
  // A browser may keep a failed address, so another attempt uses fresh ones.
  const failed=failures.get(name)||0,address=url=>failed?url+'?retry='+failed:url;
  // Ask for every file at once instead of one import after another.
  for(const url of urls.slice(1)){
   const link=document.createElement('link');
   link.rel='modulepreload';link.href=address(url);document.head.append(link);
  }
  const ready=import(address(urls[0])).catch(error=>{
   loading.delete(name);failures.set(name,failed+1);console.error('Module '+name+' failed',error);
   throw Error('화면을 불러오지 못했습니다. 페이지를 새로고침해 주세요.');
  });
  loading.set(name,ready);
  return ready;
 }
 return Object.freeze({load,has:name=>!!files(name)});
})();
