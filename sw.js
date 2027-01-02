const CACHE_NAME = 'watch-finder-v123';
const IMAGE_CACHE = 'watch-images-v1';
const MAX_IMAGE_ENTRIES = 200;

// Zasoby wersjonowane (?v=123): cache-first, nowa wersja = nowy URL.
// Podbij razem z ASSET_VERSION w app.js, CATALOG_VERSION
// w catalog-loader.js i parametrami ?v= w index.html.
const ASSETS = [
  './',
  './index.html',
  './styles.css?v=123',
  './app.js?v=123',
  './catalog-loader.js?v=123',
  './data/generated-watch-catalog/search-index.json?v=123',
  './manifest.json',
  './assets/logo.png?v=123',
  './assets/logo-dark.png?v=123',
  './quiz/quiz.css?v=123',
  './quiz/quiz.js?v=123'
];

async function trimCache(cacheName, maxEntries) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  if (keys.length <= maxEntries) return;

  const excess = keys.length - maxEntries;
  for (let i = 0; i < excess; i += 1) {
    await cache.delete(keys[i]);
  }
}

function isWatchImageRequest(request, url) {
  return (
    request.method === 'GET' &&
    url.origin === self.location.origin &&
    url.pathname.includes('/images/') &&
    url.pathname.endsWith('.webp')
  );
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(async (cache) => {
      for (const asset of ASSETS) {
        try {
          await cache.add(asset);
        } catch {
          // pomiń pojedynczy brakujący zasób zamiast blokować instalację
        }
      }
      await self.skipWaiting();
    })
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key !== CACHE_NAME && key !== IMAGE_CACHE)
            .map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (isWatchImageRequest(request, url)) {
    event.respondWith(
      (async () => {
        const cache = await caches.open(IMAGE_CACHE);
        const cached = await cache.match(request, { ignoreSearch: true });
        if (cached) return cached;

        try {
          const response = await fetch(request);
          if (response && response.ok) {
            await cache.put(request, response.clone());
            event.waitUntil(trimCache(IMAGE_CACHE, MAX_IMAGE_ENTRIES));
          }
          return response;
        } catch {
          return new Response('', { status: 504, statusText: 'Gateway Timeout' });
        }
      })()
    );
    return;
  }

  event.respondWith(
    (async () => {
      // Wersjonowane URL-e są niezmienne: najpierw cache, sieć tylko
      // przy pierwszym pobraniu. Bez tego indeks katalogu był
      // ściągany od nowa przy każdym wejściu.
      if (url.searchParams.has('v')) {
        const cached = await caches.match(request);
        if (cached) return cached;
      }
      try {
        const response = await fetch(request);
        if (response && response.ok) {
          const copy = response.clone();
          const cache = await caches.open(CACHE_NAME);
          await cache.put(request, copy);
        }
        return response;
      } catch {
        const cached = await caches.match(request, { ignoreSearch: true });
        if (cached) return cached;
        if (request.mode === 'navigate') {
          return caches.match('./index.html', { ignoreSearch: true });
        }
        return new Response('Offline', { status: 503 });
      }
    })()
  );
});