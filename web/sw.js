/* 인터넷이 되면 새것을, 안 되면 마지막으로 받은 것을 보여 준다.
   같은 주소(github.io)를 다른 앱과 나눠 쓰므로 내 캐시만 지운다 */
const CACHE = "dg-web-v1";
const SHELL = ["./", "app.css", "app.js", "manifest.webmanifest", "icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("dg-web-") && k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
async function fresh(req) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req);
    if (res.ok) await cache.put(req, res.clone());
    return res;
  } catch (err) {
    const old = await cache.match(req, { ignoreSearch: true });
    if (!old) throw err;
    const h = new Headers(old.headers);
    h.set("X-Saved-Copy", "1");
    return new Response(await old.blob(), { status: 200, headers: h });
  }
}
self.addEventListener("fetch", (e) => {
  if (e.request.method === "GET" && new URL(e.request.url).origin === location.origin) e.respondWith(fresh(e.request));
});
