const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const loaderSource = fs.readFileSync(
  path.join(__dirname, '..', 'catalog-loader.js'),
  'utf8'
);

function createCatalog(routes) {
  const requests = [];
  const requestOptions = [];
  const window = {
    fetch: async (url, options) => {
      requests.push(url);
      requestOptions.push(options);
      if (!(url in routes)) throw new Error(`No route for ${url}`);
      const route = routes[url];
      if (route instanceof Error) throw route;
      return {
        ok: true,
        status: 200,
        json: async () => (typeof route === 'function' ? route() : route),
      };
    },
  };
  vm.runInNewContext(loaderSource, { window, encodeURIComponent });
  return { catalog: window.WatchCatalog, requests, requestOptions };
}

test('loads the lightweight index first and fetches a chunk only on detail request', async () => {
  const index = {
    schemaVersion: 1,
    items: [{ id: 'watch-1', chunkFile: 'watches-001.json', recordIndex: 0 }],
    chunks: [{ file: 'watches-001.json', count: 1 }],
  };
  const fullWatch = { id: 'watch-1', brand: 'Example', desc: 'Full record' };
  const { catalog, requests, requestOptions } = createCatalog({
    './data/generated-watch-catalog/search-index.json?v=112': index,
    './data/generated-watch-catalog/watches-001.json?v=112': [fullWatch],
  });

  const result = await catalog.loadCatalog();
  assert.equal(result.source, 'index');
  assert.equal(result.watches.length, 1);
  assert.deepEqual(requests, ['./data/generated-watch-catalog/search-index.json?v=112']);

  assert.deepEqual(await catalog.loadWatch(result.watches[0]), fullWatch);
  await catalog.loadWatch(result.watches[0]);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/search-index.json?v=112',
    './data/generated-watch-catalog/watches-001.json?v=112',
  ]);
  // Wersjonowane URL-e i normalny cache zamiast no-store.
  assert.ok(requestOptions.every((options) => options?.cache === 'default'));
  assert.equal(catalog.CATALOG_VERSION, '112');
});

test('falls back to watches.json if the generated index is unavailable', async () => {
  const fallback = [{ id: 'watch-1', brand: 'Example', model: 'Fallback' }];
  const { catalog, requests, requestOptions } = createCatalog({
    './data/generated-watch-catalog/search-index.json?v=112': new Error('offline'),
    './watches.json?v=112': fallback,
  });

  const result = await catalog.loadCatalog();

  assert.equal(result.source, 'fallback');
  assert.deepEqual(result.watches, fallback);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/search-index.json?v=112',
    './watches.json?v=112',
  ]);
});

test('falls back to watches.json for a failed detail chunk', async () => {
  const fallbackWatch = { id: 'watch-1', brand: 'Example', model: 'Fallback full' };
  const { catalog, requests, requestOptions } = createCatalog({
    './data/generated-watch-catalog/watches-001.json?v=112': new Error('chunk offline'),
    './watches.json?v=112': [fallbackWatch],
  });

  const result = await catalog.loadWatch({
    id: 'watch-1',
    chunkFile: 'watches-001.json',
    recordIndex: 0,
  });

  assert.deepEqual(result, fallbackWatch);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/watches-001.json?v=112',
    './watches.json?v=112',
  ]);
});