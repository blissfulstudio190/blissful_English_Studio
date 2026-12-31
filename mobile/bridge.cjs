'use strict';
const { classifyNavigation } = require('./navigation.cjs');
const tabs = [
  { id: 'home', label: '홈', icon: '⌂' },
  { id: 'learning', label: '학습', icon: '▤' },
  { id: 'booking', label: '예약', icon: '▣' },
  { id: 'favbread', label: 'Favbread', icon: '♡' },
  { id: 'profile', label: '프로필', icon: '○' },
];
const tabIds = new Set(tabs.map(t => t.id));
const idValid = s => typeof s === 'string' && /^[a-zA-Z0-9_-]{1,80}$/.test(s);
const documentValid = s => typeof s === 'string' && /^[a-f0-9]{32}$/.test(s);
const number = (n,min,max) => typeof n === 'number' && Number.isFinite(n) && n >= min && n <= max;
const ownerValid = s => typeof s === 'string' && (s === 'teacher' || /^student:[A-Za-z0-9_-]{1,100}$/.test(s));
const MAX_PAYLOAD = 5500000; // Bound a single base64 audio segment or image batch.
const MAX_TEXT = 100000;
function validOfflineDocument(d) {
  return !!d && documentValid(d.id) && typeof d.title==='string' && d.title.length>0 && d.title.length<=255 && (d.expires==null||number(d.expires,1,Number.MAX_SAFE_INTEGER)) &&
    Array.isArray(d.pages) && d.pages.length>=1 && d.pages.length<=500 &&
    d.pages.every(p=>p && typeof p.text==='string'&&p.text.length<=6000 && typeof p.label==='string'&&p.label.length<=100) &&
    d.pages.reduce((n,p)=>n+p.text.length,0)<=MAX_TEXT &&
    Number.isInteger(d.page)&&d.page>=0&&d.page<d.pages.length &&
    Number.isInteger(d.offset)&&d.offset>=0&&d.offset<=d.pages[d.page].text.length;
}
function postShareAllowed(state,x){
  return state?.tab==='favbread'&&!state.hideTabs&&state.owner===x.owner&&
    ['guest','member','teacher','trial'].includes(state.role);
}
const MAX_PHOTO = 20971520; // 15 MB of picture, the journal's own limit, as base64.
function photoPickAllowed(state,x){return postShareAllowed(state,x)&&['member','teacher','trial'].includes(state.role)}
// What the phone's picker returned, as messages of one photo each. Formats the journal cannot read are left out.
function pickedPhotoMessages(id,assets,limit){
  const photos=(assets||[]).slice(0,limit).filter(a=>a&&['image/jpeg','image/png','image/webp'].includes(a.mimeType)&&
    typeof a.base64==='string'&&a.base64.length>0&&a.base64.length<=MAX_PHOTO);
  return photos.map(a=>({type:'picked-photo',id,mime:a.mimeType,data:a.base64}));
}
function readBridgeMessage(raw, url, origin, capability) {
  if (classifyNavigation(url,origin)!=='studio' || typeof raw!=='string' || raw.length>MAX_PAYLOAD+10000) return null;
  let x; try{x=JSON.parse(raw)}catch{return null}
  if(!x||x.v!==1||typeof x.type!=='string'||!capability||x.capability!==capability)return null;
  switch(x.type){
    case 'state':
      return ['member','teacher','guest','trial','review'].includes(x.role) &&
        (x.role==='member'?ownerValid(x.owner)&&x.owner.startsWith('student:'):x.role==='teacher'?x.owner==='teacher':x.owner==='') &&
        (x.tab===null||tabIds.has(x.tab)) && typeof x.hideTabs==='boolean' && typeof x.reader==='boolean' && typeof x.pushEnabled==='boolean' ? x:null;
    case 'share-post':
      return idValid(x.id)&&(x.owner===''||ownerValid(x.owner))&&
        Array.isArray(x.images)&&x.images.length>0&&x.images.length<=10&&
        x.images.every(s=>typeof s==='string'&&s.startsWith('/9j/')&&s.length%4===0&&/^[A-Za-z0-9+/]+={0,2}$/.test(s))&&
        x.images.reduce((n,s)=>n+s.length,0)<=MAX_PAYLOAD?x:null;
    case 'pick-photos':
      return idValid(x.id)&&(x.owner===''||ownerValid(x.owner))&&Number.isInteger(x.limit)&&x.limit>=1&&x.limit<=3?x:null;
    case 'audio-load':
      return idValid(x.id)&&ownerValid(x.owner)&&['audio/mpeg','audio/wav'].includes(x.mime)&&
        typeof x.data==='string'&&x.data.length>0&&x.data.length<=MAX_PAYLOAD&&x.data.length%4===0&&/^[A-Za-z0-9+/]+={0,2}$/.test(x.data)&&
        number(x.rate,.5,2)&&number(x.volume,0,1)&&number(x.deadline,0,Number.MAX_SAFE_INTEGER)?x:null;
    case 'audio-command':
      return idValid(x.id)&&['play','pause','dispose','status','seek','rate','volume','deadline'].includes(x.command)&&
        (x.command==='seek'?number(x.value,0,86400):x.command==='rate'?number(x.value,.5,2):x.command==='volume'?number(x.value,0,1):x.command==='deadline'?number(x.value,0,Number.MAX_SAFE_INTEGER):true)?x:null;
    case 'offline-remove': return ownerValid(x.owner)&&documentValid(x.id)?x:null;
    case 'offline-save': return ownerValid(x.owner)&&validOfflineDocument(x.document)?x:null;
    case 'push-result': return typeof x.ok==='boolean'&&idValid(x.id)?x:null;
    default:return null;
  }
}
function routeMessage(tab){return tabIds.has(tab)||['reader','notifications'].includes(tab)?{type:'route',tab}:null}
module.exports={postShareAllowed,photoPickAllowed,pickedPhotoMessages,tabs,readBridgeMessage,routeMessage,validOfflineDocument,MAX_TEXT,ownerValid,documentValid};
