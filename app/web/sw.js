// Lets the app open even if the little server isn't answering for a moment.
// It always tries the real page first and only falls back to the saved copy.

const CACHE_NAME = "buddy-v1";
const APP_FILES = ["./", "index.html", "icon.svg", "manifest.webmanifest"];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(APP_FILES))
  );
});

self.addEventListener("fetch", event => {
  // Never cache questions or setup calls.
  if (event.request.method !== "GET" || event.request.url.includes("/api/")) return;

  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
