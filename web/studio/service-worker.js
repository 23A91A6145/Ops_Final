/*
 * Ops Studio service worker: cache the static shell only.
 * API responses, uploads, and events are always fetched live because they may
 * contain session data or secrets.
 */
const CACHE = "ops-studio-shell-v3";
const SHELL = [
  "/app/",
  "/app/index.html",
  "/app/styles.css",
  "/app/theme-boot.js",
  "/app/app.js",
  "/app/api.js",
  "/app/state.js",
  "/app/lib.js",
  "/app/icons.js",
  "/app/ui.js",
  "/app/views.js",
  "/app/manifest.webmanifest",
  "/app/icon-192.png",
  "/app/icon-512.png",
];

function isPrivatePath(url) {
  return (
    url.pathname.startsWith("/v1/") ||
    url.pathname === "/healthz" ||
    url.pathname.startsWith("/docs") ||
    url.pathname.startsWith("/openapi")
  );
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || isPrivatePath(url)) return;
  if (!url.pathname.startsWith("/app/")) return;

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() => caches.match("/app/index.html").then((hit) => hit || Response.error())),
    );
    return;
  }

  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() => caches.match(request).then((hit) => hit || Response.error())),
  );
});
