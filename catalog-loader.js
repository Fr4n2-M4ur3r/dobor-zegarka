(function exposeWatchCatalog(global) {
  const DEFAULT_INDEX_URL = './data/generated-watch-catalog/search-index.json';
  const DEFAULT_CHUNK_BASE_URL = './data/generated-watch-catalog/';
  const DEFAULT_FALLBACK_URL = './watches.json';
  const chunkRequests = new Map();
  let fallbackRequest = null;

  async function fetchJson(url) {
    const response = await global.fetch(url, { cache: 'no-store' });
    if (!response || !response.ok) {
      throw new Error(`HTTP ${response?.status || 'błąd'} (${url})`);
    }
    return response.json();
  }

  function extractWatches(document) {
    if (Array.isArray(document)) return document;
    if (Array.isArray(document?.watches)) return document.watches;
    throw new Error('Plik z zegarkami nie zawiera tablicy rekordów.');
  }

  function loadFallback(fallbackUrl) {
    if (!fallbackRequest) {
      fallbackRequest = fetchJson(fallbackUrl)
        .then(extractWatches)
        .catch((error) => {
          fallbackRequest = null;
          throw error;
        });
    }
    return fallbackRequest;
  }

  async function loadCatalog(options = {}) {
    const indexUrl = options.indexUrl || DEFAULT_INDEX_URL;
    const fallbackUrl = options.fallbackUrl || DEFAULT_FALLBACK_URL;
    try {
      const index = await fetchJson(indexUrl);
      if (
        index?.schemaVersion !== 1 ||
        !Array.isArray(index.items) ||
        !Array.isArray(index.chunks)
      ) {
        throw new Error('Indeks zegarków ma nieobsługiwany format.');
      }
      return {
        watches: index.items,
        brands: Array.isArray(index.brands) ? index.brands : [],
        source: 'index',
      };
    } catch (indexError) {
      try {
        return {
          watches: await loadFallback(fallbackUrl),
          brands: [],
          source: 'fallback',
          indexError,
        };
      } catch (fallbackError) {
        throw new Error(
          `Nie udało się pobrać indeksu (${indexError.message}) ani watches.json (${fallbackError.message}).`
        );
      }
    }
  }

  async function loadWatch(indexEntry, options = {}) {
    if (!indexEntry || !indexEntry.chunkFile) return indexEntry || null;

    const fallbackUrl = options.fallbackUrl || DEFAULT_FALLBACK_URL;
    const chunkBaseUrl = options.chunkBaseUrl || DEFAULT_CHUNK_BASE_URL;
    const chunkUrl = `${chunkBaseUrl}${encodeURIComponent(indexEntry.chunkFile)}`;
    try {
      if (!chunkRequests.has(chunkUrl)) {
        chunkRequests.set(chunkUrl, fetchJson(chunkUrl));
      }
      const chunk = await chunkRequests.get(chunkUrl);
      const watch = Array.isArray(chunk) ? chunk[indexEntry.recordIndex] : null;
      if (!watch || watch.id !== indexEntry.id) {
        throw new Error(`Nie znaleziono ${indexEntry.id} we właściwej paczce.`);
      }
      return watch;
    } catch (chunkError) {
      const fallbackWatches = await loadFallback(fallbackUrl);
      const fallbackWatch = fallbackWatches.find((watch) => watch?.id === indexEntry.id);
      if (fallbackWatch) return fallbackWatch;
      throw new Error(
        `Nie udało się pobrać szczegółów ${indexEntry.id}: ${chunkError.message}`
      );
    }
  }

  function clearCache() {
    chunkRequests.clear();
    fallbackRequest = null;
  }

  global.WatchCatalog = { loadCatalog, loadWatch, clearCache };
})(window);