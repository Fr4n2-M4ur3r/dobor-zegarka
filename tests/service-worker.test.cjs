const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const workerSource = fs.readFileSync(
  path.join(__dirname, '..', 'sw.js'),
  'utf8'
);

function createServiceWorker() {
  const handlers = {};
  const addedAssets = [];
  const cachedRequests = [];
  const networkRequests = [];
  const entries = new Map();
  const cache = {
    add: async (asset) => {
      addedAssets.push(asset);
      entries.set(asset, { ok: true, clone() { return this; } });
    },
    put: async (request, response) => {
      cachedRequests.push(request.url || request);
      entries.set(request.url || request, response);
    },
    match: async (request) => entries.get(request.url || request),
    keys: async () => [...entries.keys()],
    delete: async (request) => entries.delete(request),
  };
  const caches = {
    open: async () => cache,
    keys: async () => ['watch-finder-v29'],
    match: async (request) => cache.match(request),
    delete: async () => true,
  };
  const self = {
    location: { origin: 'https://watch.example' },
    clients: { claim: async () => {} },
    addEventListener: (name, handler) => { handlers[name] = handler; },
    skipWaiting: async () => {},
  };
  const fetch = async (request) => {
    networkRequests.push(request.url || request);
    return { ok: true, clone() { return this; } };
  };
  vm.runInNewContext(workerSource, { self, caches, fetch, URL });
  return { handlers, addedAssets, cachedRequests, networkRequests };
}

test('install precaches app and index, not fallback or full-data chunks', async () => {
  const worker = createServiceWorker();
  let installPromise;

  worker.handlers.install({ waitUntil: (promise) => { installPromise = promise; } });
  await installPromise;

  assert.ok(worker.addedAssets.includes('./styles.css?v=109'));
  assert.ok(worker.addedAssets.includes('./app.js?v=109'));
  assert.ok(worker.addedAssets.includes('./catalog-loader.js?v=109'));
  assert.ok(worker.addedAssets.includes('./data/generated-watch-catalog/search-index.json?v=109'));
  assert.equal(worker.addedAssets.includes('./watches.json'), false);
  assert.equal(
    worker.addedAssets.some((asset) => /watches-\d+\.json(\?|$)/.test(asset)),
    false
  );
});

test('a later request fetches and caches only the requested watch chunk', async () => {
  const worker = createServiceWorker();
  const request = {
    method: 'GET',
    url: 'https://watch.example/data/generated-watch-catalog/watches-002.json',
    mode: 'cors',
  };
  let responsePromise;

  worker.handlers.fetch({
    request,
    respondWith: (promise) => { responsePromise = promise; },
    waitUntil: () => {},
  });
  await responsePromise;

  assert.deepEqual(worker.networkRequests, [request.url]);
  assert.deepEqual(worker.cachedRequests, [request.url]);
});
test('versioned assets are cache-first after the first fetch', async () => {
  const worker = createServiceWorker();
  const request = {
    method: 'GET',
    url: 'https://watch.example/data/generated-watch-catalog/search-index.json?v=109',
    mode: 'cors',
  };
  let first;
  worker.handlers.fetch({
    request,
    respondWith: (promise) => { first = promise; },
    waitUntil: () => {},
  });
  await first;
  assert.deepEqual(worker.networkRequests, [request.url]);

  let second;
  worker.handlers.fetch({
    request,
    respondWith: (promise) => { second = promise; },
    waitUntil: () => {},
  });
  await second;
  // Drugie pobranie z cache, bez sieci.
  assert.deepEqual(worker.networkRequests, [request.url]);
});
