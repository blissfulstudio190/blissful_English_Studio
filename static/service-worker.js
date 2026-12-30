/* Network-only studio PWA. Never cache account pages, API responses, or payment information. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
// The page shown in place of one that cannot load. Nothing is cached, so it carries its own text and styles.
const SERIF=`Georgia,'Times New Roman','Liberation Serif','Noto Serif','Gowun Dodum','Noto Sans KR',serif`;
function noticePage(content, head='') {
  return new Response(`<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Blissful Studio</title>${head}</head><body style="font:16px ${SERIF};background:#f6f0fc;color:#352b48;padding:32px;line-height:1.6;word-break:keep-all"><h1 style="font:32px ${SERIF}">Blissful English Studio</h1>${content}</body></html>`, {status:503, headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
}
const offlinePage = () => noticePage('<p>인터넷 연결을 확인해 주세요.</p><p>수업 예약과 개인 학습 기록은 온라인에서 안전하게 이용할 수 있습니다.</p><a href="/" style="color:#795ca7">다시 연결하기</a>', '<link rel="stylesheet" href="/static/fonts/gowun-dodum.css">');
// Fonts would come from the server that is down. The page asks for its health and returns by itself; the random part spreads visitors out.
const maintenancePage = () => noticePage(`<main role="status"><h2 style="font:24px ${SERIF}">잠시 점검 중이에요</h2><p>곧 다시 열려요. 준비되면 이 화면이 자동으로 바뀌어요.</p><p lang="en">We'll be back shortly. This page will refresh by itself.</p></main><script>(function wait(){setTimeout(async()=>{try{if((await fetch('/healthz',{cache:'no-store'})).ok){location.reload();return}}catch{}wait()},8000+Math.random()*4000)})()</script>`);
async function serverIsUp() {
  try { return (await fetch('/healthz', {cache:'no-store', signal:AbortSignal.timeout(4000)})).ok; } catch { return false; }
}
async function openPage(request) {
  let response;
  try { response = await fetch(request); } catch { return offlinePage(); }
  // A working studio also answers 503 for a single feature; that answer is kept.
  if (![502,503,504].includes(response.status) || await serverIsUp()) return response;
  return maintenancePage();
}
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || request.mode !== 'navigate' || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(openPage(request));
});
// Web Push requires HTTPS, user permission and a server-side subscription.
self.addEventListener('push', event => {
  let data={};try{data=event.data?.json()||{}}catch{}
  const title=typeof data.title==='string'?data.title.slice(0,100):'Blissful English Studio';
  event.waitUntil(self.registration.showNotification(title,{body:'Blissful English Studio에서 자세한 내용을 확인해 주세요.',icon:'/blissful-studio-icon-192.png?v=4',badge:'/blissful-push-badge.png?v=1',data:{url:data.url==='/?page=admin&messages=1'?data.url:'/'}}));
});
self.addEventListener('notificationclick',event=>{event.notification.close();event.waitUntil((async()=>{const target=event.notification.data?.url==='/?page=admin&messages=1'?'/?page=admin&messages=1':'/';if(target!=='/'){await self.clients.openWindow(target);return}const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true});for(const client of windows){if(new URL(client.url).origin===self.location.origin&&!new URL(client.url).pathname.startsWith('/review')){await client.focus();return}}await self.clients.openWindow('/')})())});
