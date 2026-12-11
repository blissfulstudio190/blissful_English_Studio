/* Network-only studio PWA. Never cache account pages, API responses, or payment information. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || request.mode !== 'navigate' || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(request).catch(() => new Response(`<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Blissful English Studio</title><body style="font:16px system-ui;background:#f6f0fc;color:#352b48;padding:32px;line-height:1.6"><h1 style="font:32px Georgia,serif">Blissful English Studio</h1><p>인터넷 연결을 확인해 주세요.</p><p>수업 예약과 개인 학습 기록은 온라인에서 안전하게 이용할 수 있습니다.</p><a href="/" style="color:#795ca7">다시 연결하기</a></body></html>`, {status:503, headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}})));
});
