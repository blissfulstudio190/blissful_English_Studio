/* Network-only studio PWA. Never cache account pages, API responses, or payment information. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || request.mode !== 'navigate' || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(request).catch(() => new Response(`<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Blissful English Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&amp;display=swap"><body style="font:16px Georgia,'Times New Roman','Liberation Serif','Noto Serif','Gowun Dodum','Noto Sans KR',serif;background:#f6f0fc;color:#352b48;padding:32px;line-height:1.6"><h1 style="font:32px Georgia,'Times New Roman','Liberation Serif','Noto Serif','Gowun Dodum','Noto Sans KR',serif">Blissful English Studio</h1><p>인터넷 연결을 확인해 주세요.</p><p>수업 예약과 개인 학습 기록은 온라인에서 안전하게 이용할 수 있습니다.</p><a href="/" style="color:#795ca7">다시 연결하기</a></body></html>`, {status:503, headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}})));
});
// Web Push requires HTTPS, user permission and a server-side subscription.
self.addEventListener('push', event => {
  let data={};try{data=event.data?.json()||{}}catch{}
  const title=typeof data.title==='string'?data.title.slice(0,100):'Blissful English Studio';
  event.waitUntil(self.registration.showNotification(title,{body:'Blissful English Studio에서 자세한 내용을 확인해 주세요.',icon:'/static/blissful-icon-192.png',badge:'/static/blissful-icon-192.png',data:{url:data.url==='/?page=admin&messages=1'?data.url:'/'}}));
});
self.addEventListener('notificationclick',event=>{event.notification.close();event.waitUntil((async()=>{const target=event.notification.data?.url==='/?page=admin&messages=1'?'/?page=admin&messages=1':'/';if(target!=='/'){await self.clients.openWindow(target);return}const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true});for(const client of windows){if(new URL(client.url).origin===self.location.origin&&!new URL(client.url).pathname.startsWith('/review')){await client.focus();return}}await self.clients.openWindow('/')})())});
