// Service worker: lets the demo be installed as an app (Windows, Android) and open without internet.
// Served as /sw.js (a rewrite in next.config.ts) so one worker covers /demo/ and /shelf/; on a plain static
// server it is registered as ./sw.js and covers /demo/ only. Everything else on the site is left alone.
/// <reference lib="webworker" />
const sw = /** @type {ServiceWorkerGlobalScope} */ (/** @type {unknown} */ (self));
const CACHE = 'smartcam-v1';
const APP_PATHS = ['/demo/', '/shelf/'];
// Versioned files that never change: the pose / object / face models and their runtime.
const PINNED = [
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/',
  'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/',
  'https://storage.googleapis.com/mediapipe-models/',
];

sw.addEventListener('install', () => sw.skipWaiting());

sw.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => sw.clients.claim()),
  );
});

/** @param {Request} request @param {Response} response */
async function keep(request, response) {
  if (response.ok || response.type === 'opaque') {
    const cache = await caches.open(CACHE);
    await cache.put(request, response.clone());
  }
  return response;
}

/** Pinned files: the cached copy is as good as a fresh one. @param {Request} request */
async function cacheFirst(request) {
  return (await caches.match(request)) ?? keep(request, await fetch(request));
}

/** The app's own files: always the newest when online, the last seen copy when offline. @param {Request} request */
async function networkFirst(request) {
  try {
    return await keep(request, await fetch(request));
  } catch (err) {
    const cached = await caches.match(request, { ignoreSearch: true });
    if (cached) return cached;
    throw err;
  }
}

sw.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (PINNED.some((prefix) => request.url.startsWith(prefix))) event.respondWith(cacheFirst(request));
  else if (url.origin === sw.location.origin && APP_PATHS.some((path) => url.pathname.startsWith(path))) event.respondWith(networkFirst(request));
});
