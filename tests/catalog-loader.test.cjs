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
  const window = {
    fetch: async (url) => {
      requests.push(url);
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
  return { catalog: window.WatchCatalog, requests };
}

test('loads the lightweight index first and fetches a chunk only on detail request', async () => {
  const index = {
    schemaVersion: 1,
    items: [{ id: 'watch-1', chunkFile: 'watches-001.json', recordIndex: 0 }],
    chunks: [{ file: 'watches-001.json', count: 1 }],
  };
  const fullWatch = { id: 'watch-1', brand: 'Example', desc: 'Full record' };
  const { catalog, requests } = createCatalog({
    './data/generated-watch-catalog/search-index.json': index,
    './data/generated-watch-catalog/watches-001.json': [fullWatch],
  });

  const result = await catalog.loadCatalog();
  assert.equal(result.source, 'index');
  assert.equal(result.watches.length, 1);
  assert.deepEqual(requests, ['./data/generated-watch-catalog/search-index.json']);

  assert.deepEqual(await catalog.loadWatch(result.watches[0]), fullWatch);
  await catalog.loadWatch(result.watches[0]);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/search-index.json',
    './data/generated-watch-catalog/watches-001.json',
  ]);
});

test('falls back to watches.json if the generated index is unavailable', async () => {
  const fallback = [{ id: 'watch-1', brand: 'Example', model: 'Fallback' }];
  const { catalog, requests } = createCatalog({
    './data/generated-watch-catalog/search-index.json': new Error('offline'),
    './watches.json': fallback,
  });

  const result = await catalog.loadCatalog();

  assert.equal(result.source, 'fallback');
  assert.deepEqual(result.watches, fallback);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/search-index.json',
    './watches.json',
  ]);
});

test('falls back to watches.json for a failed detail chunk', async () => {
  const fallbackWatch = { id: 'watch-1', brand: 'Example', model: 'Fallback full' };
  const { catalog, requests } = createCatalog({
    './data/generated-watch-catalog/watches-001.json': new Error('chunk offline'),
    './watches.json': [fallbackWatch],
  });

  const result = await catalog.loadWatch({
    id: 'watch-1',
    chunkFile: 'watches-001.json',
    recordIndex: 0,
  });

  assert.deepEqual(result, fallbackWatch);
  assert.deepEqual(requests, [
    './data/generated-watch-catalog/watches-001.json',
    './watches.json',
  ]);
});