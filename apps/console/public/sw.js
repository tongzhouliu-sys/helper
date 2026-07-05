/* PWA service worker shell (V1.1 §6, E8-T01). Offline app-shell caching +
 * a Web Push handler stub (subscription/authorization is E8-T08). Push
 * types are the closed SSE enum = the G6 whitelist; nothing operational. */
const SHELL_CACHE = "shell-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) => cache.addAll(["/"])));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== SHELL_CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  const title = "家庭协作";
  event.waitUntil(
    self.registration.showNotification(title, { body: data.type || "", data })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow("/"));
});
