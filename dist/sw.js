"use strict";
// Only cache a generic offline screen and public branding. No personal, payment,
// authentication, API, recruitment or external data is persisted by this worker.
const CACHE = "phci-offline-v1";
const ROOT = new URL("./", self.location.href);
const OFFLINE = new URL("offline.html", ROOT).href;
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll([OFFLINE])));
});
self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith("phci-offline-") && name !== CACHE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});
self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || request.mode !== "navigate" ||
      url.origin !== ROOT.origin || !url.pathname.startsWith(ROOT.pathname)) return;
  event.respondWith(fetch(request).catch(async () =>
    (await caches.match(OFFLINE)) || new Response("You are offline. Reconnect to continue.", {
      headers: {"Content-Type": "text/plain; charset=utf-8"}, status: 503
    })
  ));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const target = new URL("./#jobs", ROOT).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    for (const client of windows) {
      if (client.url === target && "focus" in client) return client.focus();
    }
    if (self.clients.openWindow) return self.clients.openWindow(target);
  })());
});
