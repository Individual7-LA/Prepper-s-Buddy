// Prepper's Buddy phone app: keeps the app on the phone so it opens with no signal.
// (The AI model itself is saved separately by wllama, in the browser's file storage.)
//
// It also adds two headers to the app's own files. They let the AI use all of the
// phone's CPU cores instead of one ("cross-origin isolation").

const VERSION = "a28837bc9e";
const CACHE = "preppers-buddy-" + VERSION;
const FILES = [
  "./",
  "index.html",
  "engine.js",
  "manifest.webmanifest",
  "icon.svg",
  "icon-192.png",
  "icon-512.png",
  "pack.json.gz",
  "wllama/index.js",
  "wllama/wllama.wasm",
];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(names => Promise.all(names.filter(n => n.startsWith("preppers-buddy-") && n !== CACHE).map(n => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

function withIsolationHeaders(response) {
  if (!response || response.status === 0) return response;
  const headers = new Headers(response.headers);
  headers.set("Cross-Origin-Embedder-Policy", "credentialless");
  headers.set("Cross-Origin-Opener-Policy", "same-origin");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  // Model downloads from Hugging Face go straight through.
  if (url.origin !== location.origin || event.request.method !== "GET") return;

  event.respondWith(
    caches.match(event.request, { ignoreSearch: true })
      .then(cached => cached || fetch(event.request))
      .then(withIsolationHeaders)
      .catch(() => caches.match("index.html").then(withIsolationHeaders))
  );
});
