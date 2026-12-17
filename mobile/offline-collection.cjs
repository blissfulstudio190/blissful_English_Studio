// Pure, version-compatible collection rules for the encrypted native vault.
const {validOfflineDocument}=require('./bridge.cjs');
const LIMIT=5,WEEK=7*86400*1000;
function normalizeVault(raw,now){
 if(!raw||typeof raw.owner!=='string'||!raw.owner)return null;
 const items=Array.isArray(raw.items)?raw.items:[{expires:raw.expires,document:raw.document}];
 if(items.length>LIMIT||items.some(x=>!x||!Number.isFinite(x.expires)||!validOfflineDocument(x.document)))return null;
 if(new Set(items.map(x=>x.document.id)).size!==items.length)return null;
 const fresh=items.filter(x=>Math.min(x.expires,x.document.expires??Number.MAX_SAFE_INTEGER)>now);
 return fresh.length?{owner:raw.owner,items:fresh}:null;
}
function addDocument(vault,owner,document,now){
 if(!validOfflineDocument(document))throw Error('지원되는 텍스트 문서를 선택해 주세요.');
 const expires=Math.min(now+WEEK,document.expires??Number.MAX_SAFE_INTEGER);
 if(expires<=now)throw Error('문서의 저장 기간이 지났습니다.');
 const items=vault?.owner===owner?vault.items.filter(x=>x.document.id!==document.id):[];
 if(items.length>=LIMIT)throw Error('오프라인 문서는 최대 5개입니다. 기존 사본을 먼저 삭제해 주세요.');
 return {owner,items:[{expires,document},...items]};
}
function updatePage(vault,id,page){
 if(!vault||!Number.isInteger(page))return null;
 const item=vault.items.find(x=>x.document.id===id);
 if(!item||page<0||page>=item.document.pages.length)return null;
 return {...vault,items:vault.items.map(x=>x===item?{...x,document:{...x.document,page,offset:x.document.page===page?x.document.offset:0}}:x)};
}
function removeDocument(vault,id){
 if(!vault)return null;
 const items=vault.items.filter(x=>x.document.id!==id);
 return items.length?{...vault,items}:null;
}
module.exports={LIMIT,WEEK,normalizeVault,addDocument,updatePage,removeDocument};
