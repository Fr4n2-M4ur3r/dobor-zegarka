const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = path.join(__dirname, '..');

class FakeClassList {
  constructor() {
    this.values = new Set();
  }

  add(value) {
    this.values.add(value);
  }

  remove(value) {
    this.values.delete(value);
  }

  contains(value) {
    return this.values.has(value);
  }

  toggle(value, force) {
    const shouldAdd = force === undefined ? !this.values.has(value) : force;
    if (shouldAdd) this.add(value);
    else this.remove(value);
    return shouldAdd;
  }
}

class FakeElement {
  constructor(id, register) {
    this._id = id;
    this.register = register;
    this.value = id === 'sortBy' ? 'default' : 'any';
    this.checked = false;
    this.hidden = true;
    this.textContent = '';
    this.innerHTML = '';
    this.style = {};
    this.classList = new FakeClassList();
    this.listeners = {};
    this.children = [];
    this.dataset = {};
    this.attributes = {};
    this.parentElement = null;
    this.disabled = false;
  }

  get id() {
    return this._id;
  }

  set id(value) {
    this._id = value;
    this.register(value, this);
  }

  addEventListener(type, listener) {
    (this.listeners[type] ||= []).push(listener);
  }

  dispatch(type, event = {}) {
    for (const listener of this.listeners[type] || []) {
      listener({ target: this, ...event });
    }
  }

  setAttribute(name, value) { this.attributes[name] = value; }
  insertAdjacentElement() {}
  insertAdjacentHTML(_position, html) {
    this.innerHTML += html;
  }
  appendChild(child) {
    this.children.push(child);
  }
  querySelectorAll() {
    return [];
  }
  scrollIntoView() {}
}

function createPageContext() {
  const elements = new Map();
  const documentListeners = {};
  const requests = [];
  const localStorageValues = new Map();
  const timers = [];
  const document = {
    documentElement: { classList: new FakeClassList() },
    getElementById(id) {
      if (!elements.has(id)) {
        elements.set(id, new FakeElement(id, (newId, element) => elements.set(newId, element)));
      }
      return elements.get(id);
    },
    createElement() {
      return new FakeElement('', (id, element) => elements.set(id, element));
    },
    addEventListener(type, listener) {
      (documentListeners[type] ||= []).push(listener);
    },
  };
  const fetch = async (url) => {
    requests.push(url);
    const filePath = path.resolve(root, url.replace(/^\.\//, '').split('?')[0]);
    if (!fs.existsSync(filePath)) {
      return { ok: false, status: 404, url, json: async () => null };
    }
    return {
      ok: true,
      status: 200,
      url,
      json: async () => JSON.parse(fs.readFileSync(filePath, 'utf8')),
    };
  };
  const window = {
    fetch,
    scrollTo() {},
    dispatchEvent() {},
  };
  const context = {
    window,
    document,
    navigator: {},
    fetch,
    console,
    localStorage: {
      getItem: (key) => localStorageValues.get(key) || null,
      setItem: (key, value) => localStorageValues.set(key, value),
      removeItem: (key) => localStorageValues.delete(key),
    },
    requestAnimationFrame: (callback) => callback(),
    setTimeout: (callback, delay) => {
      const id = timers.length + 1;
      timers.push({ id, callback, delay, cleared: false });
      return id;
    },
    clearTimeout: (id) => {
      const timer = timers.find((t) => t.id === id);
      if (timer) timer.cleared = true;
    },
    CustomEvent: class CustomEvent {},
    encodeURIComponent,
  };

  for (const id of [
    'budget', 'condition', 'brand', 'purpose', 'movement', 'size', 'lugToLug',
    'l2lMeasuredOnly', 'color', 'strap', 'cuff', 'wr', 'microOnly', 'sortBy',
    'watchSearch', 'results', 'resultsCount', 'dbStats', 'brandHint', 'quizModal',
    'quizProgress', 'quizTitle', 'quizSubtitle', 'quizOptions', 'quizBack',
    'quizNext', 'quizSkip', 'quizClose', 'quizEditNotice', 'openQuizBtn', 'editQuizBtn', 'themeToggleBtn',
    'restoreQuizBtn', 'clearSavedQuizBtn', 'resetBtn', 'closeModal', 'similarModal',
    'closeDetailModal', 'detailModal', 'detailBrand', 'detailModel', 'detailPrice',
    'detailDesc', 'detailBadges', 'detailOfficialLink', 'detailOfferLinks',
    'detailSimilarBtn', 'detailPriceMeta', 'similarList',
    'detailConditionSlider', 'detailCondNowy', 'detailCondUzywany', 'detailConditionNote',
    'baseWatchTitle', 'baseWatchMeta',
  ]) {
    document.getElementById(id);
  }

  const flushTimers = (delay) => {
    timers
      .filter((t) => !t.cleared && (delay === undefined || t.delay === delay))
      .forEach((t) => { t.cleared = true; t.callback(); });
  };
  return { context, document, documentListeners, elements, requests, window, timers, flushTimers };
}

test('page uses the generated index for search, filters and quiz; details load on click', async () => {
  const page = createPageContext();
  const index = JSON.parse(
    fs.readFileSync(path.join(root, 'data/generated-watch-catalog/search-index.json'), 'utf8')
  );
  const expectedCount = index.watchCount;
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }
  for (const listener of page.documentListeners.DOMContentLoaded) {
    await listener();
  }

  assert.match(
    page.elements.get('dbStats').textContent,
    new RegExp(`${expectedCount} model(?:e|i)?\\b`),
    JSON.stringify({ listeners: Object.keys(page.documentListeners), requests: page.requests })
  );
  assert.equal(
    page.requests.some((url) => /generated-watch-catalog\/watches-\d+\.json/.test(url)),
    false
  );

  const search = page.elements.get('watchSearch');
  search.value = 'casio f-91w';
  search.dispatch('input');
  page.flushTimers(200);
  assert.match(page.elements.get('resultsCount').textContent, /: 2 modele$/);
  assert.match(page.elements.get('results').innerHTML, /openDetails\('casio-f91w'\)/);
  assert.match(page.elements.get('results').innerHTML, /openDetails\('casio-f91w-1'\)/);

  search.value = '';
  search.dispatch('input');
  page.flushTimers(200);
  const movement = page.elements.get('movement');
  movement.value = 'kwarc';
  movement.dispatch('change');
  assert.match(page.elements.get('results').innerHTML, /Casio/);
  assert.doesNotMatch(page.elements.get('resultsCount').textContent, /918$/);

  const quizNext = page.elements.get('quizNext');
  for (let step = 0; step < 5; step += 1) {
    await quizNext.onclick();
  }
  assert.match(page.elements.get('resultsCount').textContent, new RegExp(`\\b${expectedCount}\\b`));
  assert.equal(
    page.requests.some((url) => /generated-watch-catalog\/watches-\d+\.json/.test(url)),
    false
  );

  const requestsBeforeDetails = page.requests.length;
  await page.window.openDetails('casio-f91w');
  assert.deepEqual(page.requests.slice(requestsBeforeDetails), [
    './data/generated-watch-catalog/watches-001.json?v=124',
  ]);
  assert.match(page.elements.get('detailDesc').textContent, /Ikoniczny zegarek cyfrowy/);
  assert.equal(page.elements.get('detailModal').classList.contains('hidden'), false);
  // Placeholder w modalu ukryty (decyzja Sebastiana): nie ma go w DOM.
  assert.equal(page.elements.get('detailImageWrap'), undefined);

  const importedEntry = index.items.find((watch) => watch.id.startsWith('timepiecepedia-'));
  assert.ok(importedEntry);
  page.elements.get('movement').value = 'any';
  page.elements.get('movement').dispatch('change');
  search.value = importedEntry.ref;
  search.dispatch('input');
  page.flushTimers(200);
  assert.match(
    page.elements.get('results').innerHTML,
    new RegExp(`openDetails\\('${importedEntry.id}'\\)`)
  );
  const importedCard = page.context.renderWatchCards([importedEntry]);
  assert.doesNotMatch(importedCard, /watch-card-placeholder/);
  assert.doesNotMatch(importedCard, /<img/);
});

test('no typographic placeholders on watch cards or in detail modal', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }

  vm.runInNewContext(
    'MEDIA_OVERRIDES = { "watch-approved": { imageUrl: "https://images.example/exact-model.jpg" } }',
    page.context
  );
  const baseWatch = {
    id: 'watch-unapproved',
    brand: 'Example & Co',
    model: 'Exact Model',
    ref: 'EX-123',
    imageUrl: 'https://images.example/similar-watch.jpg',
    category: 'sportowy',
    movement: 'automatyczny',
    diameterMm: 40,
    pricePln: 1000,
    priceType: 'market',
  };
  const placeholderCard = page.context.renderWatchCards([baseWatch]);
  // Karta na stronie głównej: bez placeholdera (zajmował za dużo miejsca).
  assert.doesNotMatch(placeholderCard, /watch-card-placeholder/);
  assert.doesNotMatch(placeholderCard, /<img/);
  assert.doesNotMatch(placeholderCard, /similar-watch\.jpg/);
  // Funkcja placeholdera nie jest już używana w modalu ani na kartach.
  const placeholder = page.context.renderWatchPlaceholder(baseWatch);
  assert.match(placeholder, /style="aspect-ratio: 16 \/ 10"/);
  assert.match(placeholder, /placeholder-theme-sportowy/);
  assert.match(placeholder, /Sportowy · Automatyczny/);
  assert.match(placeholder, /Example &amp; Co/);
  assert.match(placeholder, /Ref\. EX-123/);
  assert.doesNotMatch(placeholder, /<img/);

  const approvedCard = page.context.renderWatchCards([
    { ...baseWatch, id: 'watch-approved' },
  ]);
  assert.doesNotMatch(approvedCard, /watch-card-placeholder/);
  assert.doesNotMatch(approvedCard, /<img/);
  assert.doesNotMatch(approvedCard, /exact-model\.jpg/);

  const importedCard = page.context.renderWatchCards([
    { ...baseWatch, id: 'watch-imported', category: null, movement: null },
  ]);
  assert.doesNotMatch(importedCard, /placeholder-theme-neutral/);
  assert.match(page.context.renderWatchPlaceholder({ ...baseWatch, id: 'watch-imported', category: null, movement: null }), /placeholder-theme-neutral/);
  assert.match(page.context.renderWatchPlaceholder({ ...baseWatch, id: 'watch-imported', category: null, movement: null }), /Zdjęcia modelu w Google Grafika/);
  assert.doesNotMatch(importedCard, /undefined/);
});

test('water resistance, size and microbrand filters use explicit ranges and known data', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }

  assert.equal(page.context.matchesWaterResistanceFilter({ waterResistanceM: 50 }, '50-99'), true);
  assert.equal(page.context.matchesWaterResistanceFilter({ waterResistanceM: 100 }, '50-99'), false);
  assert.equal(page.context.matchesWaterResistanceFilter({ waterResistanceM: 120 }, '100-199'), true);
  assert.equal(page.context.matchesWaterResistanceFilter({}, '50-99'), false);

  assert.equal(page.context.matchesSizeFilter({ diameterMm: 35 }, 'lt36'), true);
  assert.equal(page.context.matchesSizeFilter({}, 'lt36'), false);
  assert.equal(page.context.formatSizeLabel({}), 'Brak rozmiaru koperty');

  const microCard = page.context.renderWatchCards([{
    id: 'micro-example',
    brand: 'Baltic',
    model: 'Aquascaphe',
    ref: 'EX-1',
    category: 'diver',
    movement: 'automatyczny',
    diameterMm: 39,
    waterResistanceM: 200,
    isMicrobrand: true,
    pricePln: 3000,
  }]);
  assert.match(microCard, /Mikrobrand/);
});

test('budget excludes models without price and price meta explains its source', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }

  const budget = { id: '0-1000', min: 0, max: 1000 };
  assert.equal(page.context.matchesBudgetFilter({ pricePln: 900 }, budget), true);
  assert.equal(page.context.matchesBudgetFilter({}, budget), false);
  assert.equal(page.context.matchesBudgetFilter({}, { id: 'any', min: 0, max: Infinity }), true);
  assert.equal(page.context.formatPriceMeta({}), '');
  assert.equal(page.context.formatPriceSummary({}), 'cena nie została podana');
  assert.equal(
    page.context.formatPriceMeta({ pricePln: 12000, priceType: 'msrp', priceUpdatedAt: '2026-12' }),
    'cena katalogowa (MSRP) · sprawdzono 12.2026'
  );
  assert.match(page.context.formatPriceSummary({ pricePln: 12000 }), /12.000 zł/);
});

test('purpose, strap and unknown-data filters cover all catalog values', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }

  assert.equal(page.context.matchesPurposeFilter({ category: 'garniturowy' }, 'any'), true);
  assert.equal(page.context.matchesPurposeFilter({ category: 'diver' }, 'sportowy'), true);
  assert.equal(page.context.matchesPurposeFilter({ category: 'chronograf' }, 'sportowy'), true);
  assert.equal(page.context.matchesPurposeFilter({ category: 'toolwatch' }, 'toolwatch'), true);
  assert.equal(page.context.matchesPurposeFilter({ category: 'toolwatch' }, 'sportowy'), true);
  assert.equal(page.context.matchesPurposeFilter({ category: 'diver' }, 'toolwatch'), false);
  assert.equal(page.context.matchesPurposeFilter({}, 'unknown'), true);
  assert.equal(page.context.matchesStrapFilter({ strap: 'skora' }, 'pasek'), true);
  assert.equal(page.context.matchesStrapFilter({ strap: 'guma' }, 'pasek'), true);
  assert.equal(page.context.matchesStrapFilter({ strap: 'pasek' }, 'pasek-inny'), true);
  assert.equal(page.context.matchesStrapFilter({ strap: 'skora' }, 'pasek-inny'), false);
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /Na pasku — wszystkie rodzaje/);
  assert.match(html, /↳ pasek skórzany/);
  assert.doesNotMatch(html, /value="codzienny"/);
  assert.equal(page.context.matchesStrapFilter({}, 'unknown'), true);
  assert.equal(page.context.matchesKnownOrUnknownFilter(null, 'unknown'), true);
  assert.equal(page.context.matchesBudgetFilter({}, { id: 'no-price', min: 0, max: 0 }), true);
});

test('snapshot price labels, date and budget range containment', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }
  const watch = {
    pricePln: 900,
    priceRange: { min: 900, max: 1200 },
    priceType: 'retail',
    priceEstimate: { offerCount: 2, checkedAt: '2026-12-27' },
  };
  assert.equal(page.context.formatPriceMeta(watch, new Date(2026, 11, 31)), 'oferty sklepów w Polsce · 2 oferty · sprawdzono 27.12.2026');
  assert.equal(page.context.matchesBudgetFilter(watch, { id: '1000-3000', min: 1000, max: 3000 }), false);
});

test('search matches compact references and card price meta wraps', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }
  const watch = { brand: 'Casio', model: 'World Time', ref: 'AE1200WH-1A', searchText: 'casio ae1200wh 1a' };
  assert.equal(page.context.matchesWatchSearch(watch, page.context.normalizeSearchQuery('AE-1200')), true);
  assert.equal(page.context.matchesWatchSearch(watch, page.context.normalizeSearchQuery('Casio World Time')), true);
  assert.match(page.context.formatPriceSummary({ pricePln: 1234 }), /1.234 zł/);
  const html = page.context.renderWatchCards([{ id: 'x', brand: 'Steeldive', model: 'SD1953', pricePln: 744, priceType: 'retail' }]);
  assert.doesNotMatch(html, /whitespace-nowrap/);
  assert.match(html, /break-words/);
});


test('detail condition slider switches price and shops without copying price between states', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const watch = {
    id: 'both-states', brand: 'Example', model: 'Both', condition: ['nowy', 'uzywany'],
    pricePln: 1000, priceType: 'retail',
    priceEstimate: { sources: [{ condition: 'nowy', priceType: 'retail', amount: 1000, url: 'https://example.com/new' }] },
  };
  vm.runInNewContext(`detailWatch = ${JSON.stringify(watch)}`, page.context);

  page.context.renderDetailCondition('nowy');
  assert.match(page.elements.get('detailPrice').textContent, /1.000 zł/);
  assert.match(page.elements.get('detailOfferLinks').innerHTML, /Ceneo/);
  assert.match(page.elements.get('detailOfferLinks').innerHTML, /Chrono24/);
  assert.equal(page.elements.get('detailOfficialLink').classList.contains('hidden'), false);
  assert.equal(page.elements.get('detailConditionSlider').dataset.state, 'nowy');

  page.context.renderDetailCondition('uzywany');
  assert.equal(page.elements.get('detailPrice').textContent, 'cena nie została podana');
  assert.match(page.elements.get('detailOfferLinks').innerHTML, /OLX/);
  assert.match(page.elements.get('detailOfferLinks').innerHTML, /eBay/);
  assert.doesNotMatch(page.elements.get('detailOfferLinks').innerHTML, /Ceneo|Zegarownia/);
  assert.equal(page.elements.get('detailOfficialLink').classList.contains('hidden'), true);
  assert.equal(page.elements.get('detailConditionSlider').dataset.state, 'uzywany');
});

test('detail condition defaults come from filter, then verified price; vintage locks to used', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const usedPriced = {
    condition: ['nowy', 'uzywany'], pricePln: 500, priceType: 'secondary',
    priceEstimate: { sources: [{ condition: 'uzywany', priceType: 'secondary', amount: 500 }] },
  };
  assert.equal(page.context.getDefaultDetailCondition(usedPriced, 'any'), 'uzywany');
  assert.equal(page.context.getDefaultDetailCondition(usedPriced, 'nowy'), 'nowy');
  assert.equal(page.context.getDefaultDetailCondition(usedPriced, 'uzywany'), 'uzywany');
  assert.equal(page.context.formatPriceSummaryForCondition(usedPriced, 'nowy'), 'cena nie została podana');
  assert.match(page.context.formatPriceSummaryForCondition(usedPriced, 'uzywany'), /500 zł/);

  const msrp = { condition: ['nowy', 'uzywany'], pricePln: 2000, priceType: 'msrp' };
  assert.equal(page.context.getDefaultDetailCondition(msrp, 'any'), 'nowy');
  assert.equal(page.context.formatPriceSummaryForCondition(msrp, 'uzywany'), 'cena nie została podana');

  const vintage = { brand: 'Poljot', model: 'Vintage', condition: ['uzywany', 'vintage'], isVintage: true, pricePln: 300, priceType: 'market' };
  assert.deepEqual([...page.context.getAvailableDetailConditions(vintage)], ['uzywany']);
  assert.equal(page.context.getDefaultDetailCondition(vintage, 'nowy'), 'uzywany');
  vm.runInNewContext(`detailWatch = ${JSON.stringify(vintage)}`, page.context);
  page.context.renderDetailCondition('nowy');
  assert.equal(page.elements.get('detailCondNowy').disabled, true);
  assert.equal(page.elements.get('detailCondUzywany').disabled, false);
  assert.match(page.elements.get('detailConditionNote').textContent, /vintage/);
  assert.doesNotMatch(page.elements.get('detailOfferLinks').innerHTML, /Ceneo/);
  assert.equal(page.elements.get('detailOfficialLink').classList.contains('hidden'), true);

  const newOnly = { condition: ['nowy'], pricePln: 100, priceType: 'retail' };
  assert.equal(page.context.getDefaultDetailCondition(newOnly, 'uzywany'), 'nowy');
});

test('condition slider markup supports drag and reduced motion', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  assert.match(html, /id="detailConditionSlider"/);
  assert.match(html, /Cena i sklepy dla stanu:/);
  assert.match(html, /prefers-reduced-motion/);
  assert.match(app, /pointerdown/);
  assert.match(app, /pointerup/);
});

test('mobile UX puts search before filters with 44px touch targets', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.ok(html.indexOf('id="watchSearch"') < html.indexOf('id="budget"'));
  assert.match(html, /id="watchSearch"[^>]*min-h-\[44px\]/s);
  assert.match(html, /@media \(max-width: 640px\) \{[^}]*min-height: 44px/s);
  assert.match(html, /id="editQuizBtn"/);
  const quizCss = fs.readFileSync(path.join(root, 'quiz/quiz.css'), 'utf8');
  assert.match(quizCss, /\.quiz-option \{[^}]*min-height: 44px/s);
  assert.match(quizCss, /\.quiz-btn \{[^}]*min-height: 48px/s);
});

test('similar models keep ranking without similarity percentages', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const watches = [
    { id: 'base', brand: 'A', model: 'Base', category: 'gada', movement: 'automatyczny', strap: 'skora', color: 'czarny', diameterMm: 38, pricePln: 1000 },
    { id: 'close', brand: 'B', model: 'Close', category: 'gada', movement: 'automatyczny', strap: 'skora', color: 'czarny', diameterMm: 39, pricePln: 1100 },
    { id: 'far', brand: 'C', model: 'Far', category: 'diver', movement: 'kwarc', strap: 'guma', color: 'niebieski', diameterMm: 45, pricePln: 9000 },
  ];
  vm.runInNewContext(`WATCHES = ${JSON.stringify(watches)}`, page.context);
  page.window.openSimilar('base');
  const html = page.elements.get('similarList').innerHTML;
  assert.doesNotMatch(html, /% podobieństwa/);
  assert.match(html, /Podobny model/);
  assert.ok(html.indexOf('Close') < html.indexOf('Far'));
});

test('quiz answers can be edited after results without overwriting on close', async () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  for (const listener of page.documentListeners.DOMContentLoaded) {
    await listener();
  }
  const quizNext = page.elements.get('quizNext');
  for (let step = 0; step < 5; step += 1) {
    await quizNext.onclick();
  }
  const resultsBefore = page.elements.get('resultsCount').textContent;
  assert.equal(page.elements.get('editQuizBtn').classList.contains('hidden'), false);

  page.elements.get('editQuizBtn').dispatch('click');
  assert.equal(page.elements.get('quizModal').hidden, false);
  assert.match(page.elements.get('quizEditNotice').textContent, /nadpisane dopiero/);
  const options = page.elements.get('quizOptions').children;
  assert.ok(options.some((option) => option.className.includes('selected')));

  page.elements.get('quizClose').onclick();
  assert.equal(page.elements.get('quizModal').hidden, true);
  assert.equal(page.elements.get('resultsCount').textContent, resultsBefore);
});

test('quiz explains inclusive diameter ranges and soft size criterion', () => {
  const quiz = fs.readFileSync(path.join(root, 'quiz/quiz.js'), 'utf8');
  assert.match(quiz, /Przedziały są włączne/);
  assert.match(quiz, /kryterium miękkie/);
  assert.match(quiz, /budżet i mechanizm pozostają twarde/);
});

test('QA fixes: quiz label, neutral missing price, 44px targets', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const watch = { id: 'q1', brand: 'A', model: 'Quiz', category: 'gada', movement: 'kwarc', diameterMm: 38, pricePln: 500, priceType: 'retail', condition: ['nowy', 'uzywany'] };
  const quizCard = page.context.renderWatchCards([watch], { fromQuiz: true });
  assert.match(quizCard, /Podobny model/);
  assert.doesNotMatch(quizCard, /% podobieństwa/);
  assert.match(quizCard, /min-h-\[44px\][^>]*>\s*Podobne/);
  assert.match(quizCard, /Szczegóły i oferty/);
  const plainCard = page.context.renderWatchCards([watch]);
  assert.doesNotMatch(plainCard, /Podobny model/);

  vm.runInNewContext(`detailWatch = ${JSON.stringify({ ...watch, priceEstimate: { sources: [{ condition: 'nowy', priceType: 'retail', amount: 500 }] } })}`, page.context);
  page.context.renderDetailCondition('uzywany');
  assert.equal(page.elements.get('detailPrice').textContent, 'cena nie została podana');
  assert.match(page.elements.get('detailPrice').className, /text-slate-400/);
  assert.doesNotMatch(page.elements.get('detailPrice').className, /emerald|font-semibold/);
  assert.match(page.elements.get('detailOfferLinks').innerHTML, /min-h-\[44px\]/);

  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /id="resetBtn"[^>]*min-h-\[44px\]/s);
  assert.match(html, /id="detailSimilarBtn"[^>]*min-h-\[44px\]/s);
  const quizCss = fs.readFileSync(path.join(root, 'quiz/quiz.css'), 'utf8');
  assert.match(quizCss, /\.quiz-btn \{[^}]*min-width: 44px/s);
});

test('edit quiz without saved answers opens fresh with warning, never dead click', async () => {
  const page = createPageContext();
  page.context.localStorage.setItem(
    'dobor_zegarka_saved_quiz_v1',
    JSON.stringify({ answers: {}, meta: {}, watchIds: ['casio-f91w'], savedAt: '2026-12-28T10:00:00Z' })
  );
  let confirmMessage = '';
  page.window.confirm = (message) => { confirmMessage = message; return true; };
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  for (const listener of page.documentListeners.DOMContentLoaded) {
    await listener();
  }
  assert.equal(page.elements.get('editQuizBtn').classList.contains('hidden'), false);
  page.elements.get('editQuizBtn').dispatch('click');
  assert.match(confirmMessage, /Nie ma zapisanych odpowiedzi/);
  assert.match(confirmMessage, /nadpisane dopiero/);
  assert.equal(page.elements.get('quizModal').hidden, false);
  assert.match(page.elements.get('quizEditNotice').textContent, /Brak zapisanych odpowiedzi/);
});

test('budget hint explains whole price range must fit, in filter and quiz', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /id="budgetHint"[^>]*>Pokazujemy tylko modele, których cały zakres ceny mieści się w wybranym budżecie\.</);
  assert.match(html, /id="budget" aria-describedby="budgetHint"/);
  // Podpowiedź jest zwykłym tekstem pod polem (zawija się na mobile),
  // a nie nakładką zasłaniającą wyniki.
  assert.doesNotMatch(html, /id="budgetHint"[^>]*class="[^"]*(absolute|fixed)/);
  const quiz = fs.readFileSync(path.join(root, 'quiz/quiz.js'), 'utf8');
  assert.match(quiz, /cały zakres ceny mieści się w wybranym budżecie/);
});

test('card description is a deliberate 3-line ellipsis, modal description is full', async () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const longDesc = 'Bardzo długi opis modelu. '.repeat(20).trim();
  const card = page.context.renderWatchCards([{
    id: 'long-desc', brand: 'Example', model: 'Long', desc: longDesc,
    category: 'gada', movement: 'automatyczny', diameterMm: 38, pricePln: 1000,
  }]);
  // Cały tekst jest w HTML karty; skraca go wyłącznie CSS z wielokropkiem.
  assert.match(card, /watch-card-desc[^"]*line-clamp-3/);
  assert.ok(card.includes(longDesc));

  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /\.watch-card-desc \{[^}]*-webkit-line-clamp: 3;[^}]*text-overflow: ellipsis;/s);
  assert.match(html, /#detailDesc \{[^}]*overflow: visible;/s);
  const detailDescTag = html.match(/<p id="detailDesc"[^>]*>/)[0];
  assert.doesNotMatch(detailDescTag, /line-clamp/);

  const watch = {
    id: 'long-desc', brand: 'Example', model: 'Long', desc: longDesc,
    condition: ['nowy', 'uzywany'], pricePln: 1000, priceType: 'retail',
  };
  vm.runInNewContext(`WATCHES = ${JSON.stringify([watch])}`, page.context);
  page.window.WatchCatalog = { loadWatch: async (entry) => ({ ...entry }) };
  await page.window.openDetails('long-desc');
  assert.equal(page.elements.get('detailDesc').textContent, longDesc);
});

test('material labels are translated in UI for every catalog caseMaterial value', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const translate = page.context.translateMaterialLabel;
  assert.equal(translate('Stainless Steel'), 'stal nierdzewna');
  assert.equal(translate('Titanium, Ceramic, Aluminium'), 'tytan, ceramika, aluminium');
  assert.equal(translate('Rose Gold, Stainless Steel'), 'różowe złoto, stal nierdzewna');
  assert.equal(translate('Mother of Pearl'), 'masa perłowa');
  assert.equal(translate('18k white gold, yellow gold, or platinum'), 'białe złoto 18 karatów, żółte złoto lub platyna');
  assert.equal(translate('Titanium/Gold'), 'tytan/złoto');
  assert.equal(translate('Unobtainium XYZ'), 'Unobtainium XYZ');
  assert.equal(page.context.formatStrapLabel({ strap: 'skora' }), 'Pasek skórzany');
  assert.equal(page.context.formatStrapLabel({ strap: 'bransoleta' }), 'Bransoleta');
  assert.equal(page.context.formatStrapLabel({ strapMaterial: 'Alligator leather' }), 'Pasek: skóra aligatora');
  assert.equal(page.context.formatStrapLabel({ braceletMaterial: 'Stainless Steel' }), 'Pasek: stal nierdzewna');
  assert.equal(
    page.context.translateDescriptionMaterials('Model z kolekcji Pilot. Koperta: titanium, stainless steel, średnica 46,5 mm.'),
    'Model z kolekcji Pilot. Koperta: tytan, stal nierdzewna, średnica 46,5 mm.'
  );
  assert.equal(
    page.context.translateDescriptionMaterials('Model z kolekcji X. Koperta: stal nierdzewna, średnica 40 mm.'),
    'Model z kolekcji X. Koperta: stal nierdzewna, średnica 40 mm.'
  );

  // Pokrycie słownika na prawdziwym katalogu, nie tylko przykładach.
  const values = new Set();
  let recordsWithMaterial = 0;
  for (let i = 1; i <= 14; i += 1) {
    const chunk = JSON.parse(fs.readFileSync(
      path.join(root, `data/generated-watch-catalog/watches-${String(i).padStart(3, '0')}.json`), 'utf8'
    ));
    for (const record of chunk) {
      if (record.caseMaterial) {
        values.add(record.caseMaterial);
        recordsWithMaterial += 1;
      }
    }
  }
  assert.ok(recordsWithMaterial > 5000);
  assert.ok(values.size > 150);
  const english = /\b(steel|gold|titanium|ceramic|resin|brass|bronze|silver|platinum|mother|pearl|enamel|plastic|diamond|diamonds|sapphire|carbon|wood|leather|rubber|silicone|acrylic|tungsten|copper|marble|ivory|quartz|and|or|with)\b/i;
  for (const value of values) {
    assert.doesNotMatch(translate(value), english, `${value} -> ${translate(value)}`);
  }
});

test('limited edition badge includes count when known', () => {
  const page = createPageContext();
  vm.runInNewContext(fs.readFileSync(path.join(root, 'app.js'), 'utf8'), page.context, { filename: 'app.js' });
  assert.match(page.context.formatLimitedEditionBadge({ limitedEdition: true, limitedEditionCount: 50 }), /Edycja limitowana · 50 szt\./);
  assert.match(page.context.formatLimitedEditionBadge({ limitedEdition: true }), /Edycja limitowana<\/span>/);
  assert.equal(page.context.formatLimitedEditionBadge({ limitedEdition: false }), '');
});

test('vintage and used-only models never show the manufacturer button', async () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const show = page.context.shouldShowOfficialLink;
  const vintagePoljot = { brand: 'Poljot', model: 'De Luxe 23 Jewels (Vintage)', isVintage: true, condition: ['uzywany', 'vintage'] };
  assert.equal(show(vintagePoljot, 'nowy'), false);
  assert.equal(show(vintagePoljot, 'uzywany'), false);
  // Samo oznaczenie vintage w condition (bez isVintage) też blokuje.
  assert.equal(show({ condition: ['uzywany', 'vintage'] }, 'nowy'), false);
  assert.equal(show({ condition: ['uzywany'] }, 'nowy'), false);
  assert.equal(show({ condition: ['uzywany'] }, 'uzywany'), false);
  assert.equal(show({ condition: ['nowy', 'uzywany'] }, 'nowy'), true);
  assert.equal(show({ condition: ['nowy', 'uzywany'] }, 'uzywany'), false);
  assert.equal(show({ condition: ['nowy'] }, 'nowy'), true);

  // Integracja: modal vintage Poljota — przycisk ukryty jawnie (display:none),
  // bez adresu producenta, z przetłumaczonym materiałem i pełnym opisem.
  const watch = {
    ...vintagePoljot, id: 'poljot-de-luxe-vintage', pricePln: 900, priceType: 'market',
    caseMaterial: 'Stainless Steel', strap: 'skora',
    desc: 'Model vintage. Koperta: brass, średnica 36 mm.',
  };
  vm.runInNewContext(`WATCHES = ${JSON.stringify([watch])}`, page.context);
  page.window.WatchCatalog = { loadWatch: async (entry) => ({ ...entry }) };
  const official = page.elements.get('detailOfficialLink');
  official.parentElement = { classList: new FakeClassList(), style: {} };
  await page.window.openDetails('poljot-de-luxe-vintage');
  assert.equal(official.classList.contains('hidden'), true);
  assert.equal(official.style.display, 'none');
  assert.equal(official.parentElement.style.display, 'none');
  assert.equal(official.href, '#');
  assert.match(page.elements.get('detailBadges').innerHTML, /Koperta: stal nierdzewna/);
  assert.match(page.elements.get('detailBadges').innerHTML, /Pasek skórzany/);
  assert.doesNotMatch(page.elements.get('detailBadges').innerHTML, /Stainless Steel/);
  assert.equal(page.elements.get('detailDesc').textContent, 'Model vintage. Koperta: mosiądz, średnica 36 mm.');
  assert.doesNotMatch(page.elements.get('detailOfferLinks').innerHTML, /Ceneo|Zegarownia/);
});

test('complications filter is last, modal shows chips, lug-to-lug has counts', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.ok(html.indexOf('id="watchSearch"') < html.indexOf('id="budget"'));
  assert.ok(html.indexOf('id="cuff"') < html.indexOf('id="complications"'));
  assert.ok(html.indexOf('id="complications"') < html.indexOf('id="sortBy"'));
  for (const tag of ['tourbillon', 'grand-complication', 'compressor', 'perpetual-calendar']) {
    assert.match(html, new RegExp(`value="${tag}"`));
  }
  // Dropdown wielokrotnego wyboru: tylko prawdziwe komplikacje.
  assert.match(html, /id="complicationsToggle"/);
  assert.match(html, /id="complicationsToggleLabel">Komplikacje</);
  assert.doesNotMatch(html, /value="day-date"/);
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  assert.match(app, /COMPLICATION_LABELS\[tag\]/);
  assert.match(app, /lugToLug: \(w, value\) =>/);
  assert.match(app, /matchesComplicationsFilter\(w, state\.complications\)/);
  const index = JSON.parse(
    fs.readFileSync(path.join(root, 'data/generated-watch-catalog/search-index.json'), 'utf8')
  );
  const tagged = index.items.filter((w) => Array.isArray(w.complications) && w.complications.length);
  assert.ok(tagged.length > 1500, `tagged=${tagged.length}`);
  assert.ok(index.items.some((w) => (w.complications || []).includes('compressor')));
  assert.ok(index.items.every((w) => !(w.complications || []).some((t) => ['skeleton', 'open-heart', 'day-date'].includes(t))));
  assert.ok(index.items.some((w) => (w.finishStyles || []).includes('skeleton')));
  assert.ok(index.items.some((w) => (w.finishStyles || []).includes('guilloche')));
  assert.match(app, /FINISH_STYLE_LABELS\[tag\]/);
  assert.match(app, /Guilloché/);
  assert.match(app, /updateComplicationsToggleLabel/);
  assert.match(app, /closeComplicationsDropdown/);
});

test('QA2: dynamic microbrand count, disjoint lug ranges, budget straddle hint, Polish labels', () => {
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  // Mikrobrandy liczone dynamicznie, nie globalnie.
  assert.match(app, /passesExceptFilter\(failures, 'microOnly'\)/);
  assert.doesNotMatch(app, /const microCount = WATCHES\.filter\(\(w\) => w\.isMicrobrand\)\.length/);
  // Przedziały lug-to-lug rozłączne.
  assert.match(app, /case '46-48':\s+return value > 46 && value <= 48/);
  assert.match(app, /case '48-50':\s+return value > 48 && value <= 50/);
  assert.match(html, /powyżej 46 – 48 mm/);
  // Wyjaśnienie modeli przekraczających granice budżetu.
  assert.match(app, /zakres ceny przekraczający granicę przedziałów/);
  // Polskie etykiety kolorów i komplikacji.
  assert.match(app, /zloty: 'złoty'/);
  assert.match(app, /bialy: 'biały'/);
  assert.match(app, /formatColorLabel\(w\.color\)/);
  assert.match(app, /chronograph: 'Chronograf'/);
  assert.match(app, /moonphase: 'Faza Księżyca'/);
  assert.match(html, /data-complication-label>Chronograf</);
  assert.match(html, /data-complication-label>Faza Księżyca</);
  // Materiały tarczy pokazywane jako tarcza, nie koperta.
  assert.match(app, /DIAL_MATERIALS/);
  assert.match(app, /Tarcza: /);
  assert.match(app, /formatMaterialBadges\(w\)/);
});

test('sorting puts models without price last in both price directions', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, {
      filename: file,
    });
  }
  const watches = [
    { id: 'no-price-b', brand: 'Beta', model: 'Bez ceny', diameterMm: 40 },
    { id: 'cheap', brand: 'Alfa', model: 'Tani', pricePln: 500, diameterMm: 36 },
    { id: 'no-price-a', brand: 'Alfa', model: 'Bez ceny', pricePln: 0 },
    { id: 'pricey', brand: 'Gamma', model: 'Drogi', pricePln: 9000, diameterMm: 42 },
    { id: 'tie-b', brand: 'Beta', model: 'Remis', pricePln: 500, diameterMm: 38 },
    { id: 'negative', brand: 'Delta', model: 'Ujemna', pricePln: -10, diameterMm: 39 },
  ];
  const ids = (mode) => page.context.sortWatches(watches, mode).map((w) => w.id).join(',');

  // Rosnąco: cena, remisy po marce/modelu, bez ceny na końcu (też A–Z).
  assert.equal(ids('price-asc'), ['cheap', 'tie-b', 'pricey', 'no-price-a', 'no-price-b', 'negative',].join(','));
  // Malejąco: bez ceny nadal na końcu, nigdy na początku.
  assert.equal(ids('price-desc'), ['pricey', 'cheap', 'tie-b', 'no-price-a', 'no-price-b', 'negative',].join(','));
  // Średnica: bez średnicy na końcu w obu kierunkach.
  assert.equal(ids('diameter-asc'), ['cheap', 'tie-b', 'negative', 'no-price-b', 'pricey', 'no-price-a',].join(','));
  assert.equal(ids('diameter-desc'), ['pricey', 'no-price-b', 'negative', 'tie-b', 'cheap', 'no-price-a',].join(','));
  // Domyślne zachowuje kolejność wejściową (katalog / wyniki quizu).
  assert.equal(ids('default'), watches.map((w) => w.id).join(','));

  // Cena zakresowa sortuje się po dolnej granicy zakresu, nie po
  // środku zakresu z pricePln (QA Kitki v97, decyzja Sebastiana).
  const ranged = [
    { id: 'flat-753', brand: 'Alfa', model: 'Płaska 753', pricePln: 753 },
    // Swatch Sistem51 Blue: zakres 680–820, pricePln to środek 750.
    { id: 'swatch', brand: 'Swatch', model: 'Sistem51 Blue', pricePln: 750, priceRange: { min: 680, max: 820 } },
    { id: 'flat-669', brand: 'Beta', model: 'Płaska 669', pricePln: 669 },
    // Vostok Amphibia 420059: zakres 669–832, pricePln to dolna granica.
    { id: 'vostok', brand: 'Vostok', model: 'Amphibia 420059', pricePln: 669, priceRange: { min: 669, max: 832 } },
    { id: 'flat-749', brand: 'Gamma', model: 'Płaska 749', pricePln: 749 },
    { id: 'no-price', brand: 'Delta', model: 'Bez ceny' },
  ];
  const rangedIds = (mode) => page.context.sortWatches(ranged, mode).map((w) => w.id).join(',');
  // Rosnąco po dolnej granicy: 669 (płaska przed zakresem 669–832),
  // potem Swatch od 680, dopiero potem płaskie 749 i 753.
  assert.equal(rangedIds('price-asc'), ['flat-669', 'vostok', 'swatch', 'flat-749', 'flat-753', 'no-price'].join(','));
  // Malejąco też po dolnej granicy, bez ceny nadal na końcu.
  assert.equal(rangedIds('price-desc'), ['flat-753', 'flat-749', 'swatch', 'vostok', 'flat-669', 'no-price'].join(','));
  // Oryginalna lista bez zmian.
  assert.equal(watches[0].id, 'no-price-b');

  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /Domyślne \(kolejność katalogu\)/);
  assert.match(html, /value="diameter-asc">Średnica: rosnąco</);
  assert.match(html, /modele bez ceny są zawsze na końcu listy/);
});


test('finish styles dropdown filter and MSRP source meta', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.ok(html.indexOf('id="complications"') < html.indexOf('id="finishStyles"'));
  assert.ok(html.indexOf('id="finishStyles"') < html.indexOf('id="sortBy"'));
  assert.match(html, /id="finishStylesToggleLabel">Style wykończenia</);
  for (const tag of ['skeleton', 'open-heart', 'guilloche']) {
    assert.match(html, new RegExp(`value="${tag}"`));
  }
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  // OR: kilka stylow to suma, bo zbiory sa rozlaczne.
  assert.equal(page.context.matchesFinishStylesFilter({ finishStyles: ['skeleton'] }, ['skeleton', 'guilloche']), true);
  assert.equal(page.context.matchesFinishStylesFilter({ finishStyles: [] }, ['skeleton']), false);
  assert.equal(page.context.matchesFinishStylesFilter({}, []), true);
  const msrp = {
    pricePln: 43000, priceType: 'msrp', condition: ['nowy', 'uzywany'],
    priceEstimate: { sources: [{ source: 'Producent', priceType: 'msrp', condition: 'nowy', originalAmount: 10000, originalCurrency: 'EUR', rateDate: '2026-12-29', checkedAt: '2026-12-30', url: 'https://example.test' }] },
  };
  const meta = page.context.formatPriceMetaForCondition(msrp, 'nowy', new Date(2026, 11, 31));
  assert.match(meta, /cena katalogowa \(MSRP\)/);
  assert.match(meta, /źródło: Producent/);
  assert.match(meta, /migawka z 30\.12\.2026/);
  assert.match(meta, /10.000 EUR/);
  assert.equal(page.context.formatPriceMetaForCondition(msrp, 'uzywany'), 'Mediana ofert używanych: jeszcze nie sprawdzono');
  assert.match(
    page.context.formatPriceMetaForCondition({ pricePln: 1000, priceType: 'msrp', condition: ['nowy'] }, 'nowy'),
    /brak źródła i daty migawki/
  );
});

test('used median labels', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const w = { condition: ['nowy','uzywany'], usedMedian: { status:'median', medianPln: 5000, q1Pln:4500, q3Pln:5500, offerCount:12, checkedAt:'2026-12-30', sources:['Chrono24','eBay'] } };
  assert.match(page.context.formatPriceSummaryForCondition(w,'uzywany'), /5.000/);
  assert.match(page.context.formatPriceMetaForCondition(w,'uzywany',new Date(2026,11,31)), /Mediana cen ofertowych używanych z 30\.12\.2026 · 12 ofert · Chrono24\/eBay/);
  const few = { condition:['uzywany'], usedMedian:{status:'too_few',offerCount:3,checkedAt:'2026-12-30'} };
  assert.equal(page.context.formatPriceSummaryForCondition(few,'uzywany'),'cena nie została podana');
  assert.match(page.context.formatPriceMetaForCondition(few,'uzywany',new Date(2026,11,31)),/Za mało ofert do mediany \(3 z 30\.12\.2026\)/);
  const none = { condition:['uzywany'], usedMedian:{status:'none',offerCount:0,checkedAt:'2026-12-30'} };
  assert.match(page.context.formatPriceMetaForCondition(none,'uzywany',new Date(2026,11,31)),/Brak ofert używanych z 30\.12\.2026/);
});

test('lowest new price button label', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const w = { condition:['nowy','uzywany'], lowestNew:{status:'found',checkedAt:'2026-12-30',offerCount:3,lowest:{shop:'Time Trend',pricePln:1234,url:'https://timetrend.pl/x'}} };
  assert.match(page.context.buildLowestNewHtml(w,'nowy',new Date(2026,11,31)), /Najniższa znaleziona cena z 30\.12\.2026 · Time Trend · 1.234/);
  assert.equal(page.context.buildLowestNewHtml(w,'uzywany'), '');
  const none = { condition:['nowy'], lowestNew:{status:'none',checkedAt:'2026-12-30',offerCount:0,lowest:null} };
  assert.match(page.context.buildLowestNewHtml(none,'nowy',new Date(2026,11,31)), /Potwierdzone oferty nowych[\s\S]*Nie znaleziono ofert w sprawdzonych polskich sklepach \(sprawdzono 30\.12\.2026\)/);
  const unchecked = { condition:['nowy'] };
  assert.match(page.context.buildLowestNewHtml(unchecked,'nowy'), /Potwierdzone oferty nowych[\s\S]*jeszcze nie sprawdzono/);
});

test('QA3: median presentation, unchecked note, Polish plurals, touch targets, ref search', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const ctx = page.context;
  // Odmiana liczebników 1 / 2-4 / 5+, z wyjątkami 12-14 i 22-24.
  assert.equal(ctx.pluralCount(1, 'marka', 'marki', 'marek'), '1 marka');
  assert.equal(ctx.pluralCount(2, 'model', 'modele', 'modeli'), '2 modele');
  assert.equal(ctx.pluralCount(5, 'oferta', 'oferty', 'ofert'), '5 ofert');
  assert.equal(ctx.pluralCount(12, 'oferta', 'oferty', 'ofert'), '12 ofert');
  assert.equal(ctx.pluralCount(22, 'oferta', 'oferty', 'ofert'), '22 oferty');
  // Model spoza pilota mediany: uczciwy dopisek zamiast samej ciszy.
  const unchecked = { condition: ['nowy', 'uzywany'] };
  assert.equal(ctx.formatPriceSummaryForCondition(unchecked, 'uzywany'), 'cena nie została podana');
  assert.equal(ctx.formatPriceMetaForCondition(unchecked, 'uzywany'),
    'Mediana ofert używanych: jeszcze nie sprawdzono');
  // Wyszukiwanie referencji: dokładny ref niezależnie od myślników,
  // GA-2100 znajduje GA-B2100, ale nie Ligure z 2100 w referencji.
  const casio = { brand: 'Casio', model: 'G-Shock GA-B2100-1AER', ref: 'GA-B2100-1AER' };
  const ligure = { brand: 'Ligure', model: 'Tartaruga Scuba Diver', ref: 'LWT21001', searchText: 'ligure tartaruga garniturowy' };
  assert.equal(ctx.matchesWatchSearch(casio, ctx.normalizeSearchQuery('GA-B2100-1AER')), true);
  assert.equal(ctx.matchesWatchSearch(casio, ctx.normalizeSearchQuery('gab21001aer')), true);
  assert.equal(ctx.matchesWatchSearch(casio, ctx.normalizeSearchQuery('GA-2100')), true);
  assert.equal(ctx.matchesWatchSearch(ligure, ctx.normalizeSearchQuery('GA-2100')), false);
  assert.ok(ctx.searchScoreWatch(casio, ctx.normalizeSearchQuery('GA-B2100-1AER'))
    > ctx.searchScoreWatch(casio, ctx.normalizeSearchQuery('GA-2100')));
  // Prezentacja mediany i cele dotyku w HTML/CSS.
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  assert.match(html, /id="detailPriceHeading"/);
  assert.match(app, /Mediana cen ofertowych używanych \(orientacyjna\)/);
  assert.match(app, /isMedianPrice[\s\S]*text-slate-100/);
  assert.match(html, /#closeDetailModal, #closeModal, #resetBtn, #detailSimilarBtn \{ min-height: 44px; min-width: 44px; \}/);
  assert.match(html, /label:has\(> input\[type="checkbox"\]\) \{ min-height: 44px; \}/);
  assert.match(html, /input\[type="checkbox"\] \{ width: 24px; height: 24px;/);
});

test('price freshness tiers, stale labels and promo detection', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const ctx = page.context;
  const now = new Date(2026, 11, 31);
  // Parsowanie i wiek: YYYY-MM bez wieku dziennego, brak daty nigdy świeży.
  assert.equal(ctx.parsePriceDate('2026-12-30').precision, 'day');
  assert.equal(ctx.parsePriceDate('2026-12').precision, 'month');
  assert.equal(ctx.parsePriceDate('2026-02-30'), null);
  assert.equal(ctx.parsePriceDate(''), null);
  assert.equal(ctx.priceAgeDays('2026-12-01', now), 30);
  assert.equal(ctx.priceAgeDays('2026-12', now), null);
  assert.equal(ctx.priceAgeDays(null, now), null);
  assert.equal(ctx.freshnessTier('2026-12-01', now), 'fresh');
  assert.equal(ctx.freshnessTier('2026-11-30', now), 'stale');
  assert.equal(ctx.freshnessTier('2026-10-02', now), 'stale');
  assert.equal(ctx.freshnessTier('2026-10-01', now), 'very-stale');
  assert.equal(ctx.freshnessTier('2026-12', now), 'unknown');
  assert.equal(ctx.freshnessTier(null, now), 'unknown');

  const retail = (checkedAt) => ({
    pricePln: 1000, priceType: 'retail', condition: ['nowy', 'uzywany'],
    priceEstimate: { offerCount: 1, checkedAt, sources: [{ source: 'Sklep', priceType: 'retail', condition: 'nowy', amount: 1000, checkedAt, url: 'https://example.test/x' }] },
  });
  // Świeża migawka jak dotąd, starsza jako ostatnia znana cena ofertowa.
  assert.match(ctx.formatPriceMetaForCondition(retail('2026-12-30'), 'nowy', now), /migawka z 30\.12\.2026/);
  const staleMeta = ctx.formatPriceMetaForCondition(retail('2026-11-15'), 'nowy', now);
  assert.match(staleMeta, /^ostatnia znana cena ofertowa z 15\.11\.2026/);
  assert.doesNotMatch(staleMeta, /migawka z/);
  assert.match(ctx.formatPriceMeta(retail('2026-11-15'), now), /^ostatnia znana cena ofertowa z 15\.11\.2026/);
  // MSRP po 30 dniach to cena katalogowa z datą, nigdy ofertowa.
  const msrp = {
    pricePln: 1000, priceType: 'msrp', condition: ['nowy'],
    priceEstimate: { sources: [{ source: 'Producent', priceType: 'msrp', condition: 'nowy', amount: 1000, checkedAt: '2026-11-15', url: 'https://example.test' }] },
  };
  const msrpMeta = ctx.formatPriceMetaForCondition(msrp, 'nowy', now);
  assert.match(msrpMeta, /^cena katalogowa \(MSRP\) z 15\.11\.2026/);
  assert.doesNotMatch(msrpMeta, /ofertowa/);
  // Brak daty i data miesięczna.
  assert.match(ctx.formatPriceMeta({ pricePln: 1000, priceType: 'retail' }, now), /brak daty migawki/);
  assert.equal(
    ctx.formatPriceMeta({ pricePln: 1000, priceType: 'msrp', priceUpdatedAt: '2026-12' }, now),
    'cena katalogowa (MSRP) · sprawdzono 12.2026'
  );

  // Mediana i najniższa cena po 30 dniach jako ostatnie znane.
  const median = { condition: ['uzywany'], usedMedian: { status: 'median', medianPln: 5000, offerCount: 9, checkedAt: '2026-11-15', sources: ['eBay'] } };
  assert.match(ctx.formatPriceMetaForCondition(median, 'uzywany', now), /^Ostatnia znana mediana cen ofertowych używanych z 15\.11\.2026/);
  const few = { condition: ['uzywany'], usedMedian: { status: 'too_few', offerCount: 3, checkedAt: '2026-11-15' } };
  assert.match(ctx.formatPriceMetaForCondition(few, 'uzywany', now), /Za mało ofert do mediany \(3 z 15\.11\.2026\) · sprawdzono 46 dni temu/);
  const lowest = { condition: ['nowy'], lowestNew: { status: 'found', checkedAt: '2026-11-15', offerCount: 2, lowest: { shop: 'Sklep', pricePln: 900, url: 'https://example.test' } } };
  assert.match(ctx.buildLowestNewHtml(lowest, 'nowy', now), /Ostatnia znana najniższa cena z 15\.11\.2026 · Sklep/);

  // Promocja względem MSRP: świeża oferta retail/dealer/lowestNew.
  const promoWatch = {
    condition: ['nowy', 'uzywany'],
    priceEstimate: { sources: [
      { source: 'Producent', priceType: 'msrp', condition: 'nowy', amount: 10000, checkedAt: '2026-12-20', url: 'https://example.test/msrp' },
      { source: 'Sklep A', priceType: 'retail', condition: 'nowy', amount: 8000, checkedAt: '2026-12-30', url: 'https://example.test/a' },
    ] },
  };
  const promo = ctx.promoInfo(promoWatch, 'nowy', now);
  assert.equal(promo.basis, 'msrp');
  assert.equal(promo.discountPct, 20);
  assert.match(promo.label, /promocja · −20% względem MSRP · Sklep A, 30\.12\.2026/);
  // Za mały rabat procentowy albo kwotowy to nie promocja.
  const smallPct = JSON.parse(JSON.stringify(promoWatch));
  smallPct.priceEstimate.sources[1].amount = 9000;
  assert.equal(ctx.promoInfo(smallPct, 'nowy', now), null);
  const smallPln = {
    condition: ['nowy'],
    priceEstimate: { sources: [
      { source: 'Producent', priceType: 'msrp', condition: 'nowy', amount: 500, checkedAt: '2026-12-20', url: 'https://example.test/msrp' },
      { source: 'Sklep A', priceType: 'retail', condition: 'nowy', amount: 420, checkedAt: '2026-12-30', url: 'https://example.test/a' },
    ] },
  };
  assert.equal(ctx.promoInfo(smallPln, 'nowy', now), null);
  // Nigdy używany, vintage, stara migawka ani brak źródła/URL.
  assert.equal(ctx.promoInfo(promoWatch, 'uzywany', now), null);
  assert.equal(ctx.promoInfo({ ...promoWatch, isVintage: true }, 'nowy', now), null);
  const stalePromo = JSON.parse(JSON.stringify(promoWatch));
  stalePromo.priceEstimate.sources[1].checkedAt = '2026-11-15';
  assert.equal(ctx.promoInfo(stalePromo, 'nowy', now), null);
  const noUrl = JSON.parse(JSON.stringify(promoWatch));
  delete noUrl.priceEstimate.sources[1].url;
  assert.equal(ctx.promoInfo(noUrl, 'nowy', now), null);
  // Promocja względem mediany pozostałych co najmniej 3 świeżych ofert.
  const medianPromo = {
    condition: ['nowy'],
    priceEstimate: { sources: [10000, 10200, 9800, 7500].map((amount, i) => ({
      source: `Sklep ${i}`, priceType: 'dealer', condition: 'nowy', amount,
      checkedAt: '2026-12-30', url: `https://example.test/${i}`,
    })) },
  };
  const medianInfo = ctx.promoInfo(medianPromo, 'nowy', now);
  assert.equal(medianInfo.basis, 'median');
  assert.equal(medianInfo.discountPct, 25);
  // Badge w modalu i przygaszenie ceny starszej niż 90 dni.
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  assert.match(html, /id="detailPromoBadge"/);
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  assert.match(app, /promocja −\$\{promo\.discountPct\}%/);
  assert.match(app, /very-stale[\s\S]*opacity-60/);
  assert.match(app, /sw\.js\?v=\$\{ASSET_VERSION\}/);
  // Notatka VAT przy cenie tylko dla ustalonego statusu migawki.
  const vatWatch = (vatStatus) => ({
    pricePln: 1000, priceType: 'msrp', condition: ['nowy'],
    priceEstimate: { sources: [{ source: 'Producent', priceType: 'msrp', condition: 'nowy', amount: 1000, checkedAt: '2026-12-30', url: 'https://example.test', vatStatus }] },
  });
  assert.match(ctx.formatPriceMetaForCondition(vatWatch('included'), 'nowy', now), /· z VAT$/);
  assert.match(ctx.formatPriceMetaForCondition(vatWatch('excluded'), 'nowy', now), /· bez VAT$/);
  assert.match(ctx.formatPriceMetaForCondition(vatWatch('import_taxes_separate'), 'nowy', now), /podatki importowe osobno$/);
  assert.doesNotMatch(ctx.formatPriceMetaForCondition(vatWatch(undefined), 'nowy', now), /VAT/);
});

test('performance: debounce, cached search index, versioned assets, local CSS', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  const loader = fs.readFileSync(path.join(root, 'catalog-loader.js'), 'utf8');
  const sw = fs.readFileSync(path.join(root, 'sw.js'), 'utf8');
  // Lokalny CSS zamiast Tailwind CDN runtime.
  assert.doesNotMatch(html, /cdn\.tailwindcss\.com/);
  assert.match(html, /styles\.css\?v=124/);
  const styles = fs.readFileSync(path.join(root, 'styles.css'), 'utf8');
  assert.ok(styles.length > 5000 && styles.length < 100000, `styles=${styles.length}`);
  assert.match(styles, /\.bg-slate-950/);
  assert.match(styles, /\.min-h-\\\[44px\\\]/);
  // Debounce wyszukiwania 150-250 ms.
  assert.match(app, /SEARCH_DEBOUNCE_MS = 200/);
  assert.match(app, /addEventListener\('input', scheduleSearchRender\)/);
  // Indeks wyszukiwania raz przy starcie + cache punktacji zapytania.
  assert.match(app, /WATCHES\.forEach\(prepareWatchSearchIndex\)/);
  assert.match(app, /searchScoreCacheQuery/);
  // Liczniki w jednym przejściu katalogu.
  assert.match(app, /Jedno przejście katalogu dla wszystkich liczników/);
  // Wersjonowane URL-e, normalny cache, zgodna wersja v124 wszędzie.
  assert.doesNotMatch(app + loader, /cache: 'no-store'/);
  assert.match(app, /ASSET_VERSION = '124'/);
  assert.match(loader, /CATALOG_VERSION = '124'/);
  assert.match(sw, /watch-finder-v124/);
  assert.match(sw, /searchParams\.has\('v'\)/);
});


test('favorites, compare, saved searches and quiz why reasons', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const ctx = page.context;
  const watch = {
    id: 'fav-1', brand: 'Seiko', model: '5 Sports', ref: 'SRPE53K1',
    category: 'gada', movement: 'automatyczny', diameterMm: 40,
    waterResistanceM: 100, pricePln: 1200, color: 'black', strap: 'bransoleta',
  };
  // Ulubione i porównanie przełączają się i trafiają na kartę.
  assert.equal(ctx.isFavorite('fav-1'), false);
  ctx.toggleFavorite('fav-1');
  assert.equal(ctx.isFavorite('fav-1'), true);
  assert.match(ctx.renderWatchCards([watch]), /favorite-heart-btn[^>]*aria-label="Usuń z ulubionych"[^>]*>♥<\/button>/);
  assert.doesNotMatch(ctx.renderWatchCards([watch]), /♡ Ulubione|♥ W ulubionych/);
  ctx.toggleCompare('fav-1');
  ctx.toggleCompare('fav-2');
  assert.equal(ctx.isInCompare('fav-2'), true);
  assert.match(ctx.renderWatchCards([watch]), /✓ W porównaniu/);
  // Limit porównania: czwarty model nie wchodzi.
  ctx.toggleCompare('fav-3');
  assert.equal(ctx.toggleCompare('fav-4'), false);
  assert.equal(ctx.isInCompare('fav-4'), false);
  // Tabela porównania z kluczowymi wierszami.
  vm.runInNewContext(`WATCHES = [${JSON.stringify(watch)}, { ...${JSON.stringify(watch)}, id: 'fav-2', model: 'Inny', pricePln: 900 }]`, ctx);
  ctx.renderCompare();
  const table = page.elements.get('compareTableWrap').innerHTML;
  assert.match(table, /compare-table/);
  assert.match(table, /Mechanizm/);
  assert.match(table, /Wodoszczelność/);
  // „Dlaczego ten?” tylko spełnione odpowiedzi, bez procentów.
  const reasons = ctx.quizWhyReasons(watch, {
    budget: '1000_3000', category: 'gada', movement: 'automatyczny',
    diameter: 'medium', waterResistance: 'swim',
  });
  assert.equal(reasons.length, 5);
  assert.match(reasons.join(' '), /budżet 1 000–3 000 zł/);
  assert.doesNotMatch(reasons.join(' '), /%/);
  const card = ctx.renderWatchCards([watch], { fromQuiz: true, answers: { budget: '1000_3000', movement: 'automatyczny' } });
  assert.match(card, /Dlaczego ten\?/);
  // Zapisane wyszukiwanie: zapis, lista i zastosowanie stanu.
  page.elements.get('watchSearch').value = 'seiko';
  const entry = ctx.saveCurrentSearch();
  assert.equal(entry.name, 'seiko');
  assert.match(page.elements.get('savedSearchesList').innerHTML, /seiko/);
  page.elements.get('watchSearch').value = '';
  assert.equal(ctx.applySavedSearch(entry.id), true);
  assert.equal(page.elements.get('watchSearch').value, 'seiko');
  ctx.deleteSavedSearch(entry.id);
  assert.equal(ctx.loadSavedSearches().length, 0);
  // Alert cenowy ulubionych: spadek względem ceny przy dodaniu.
  vm.runInNewContext(`WATCHES = [${JSON.stringify(watch)}]; favoritePrices = { 'fav-1': 1500 }`, ctx);
  assert.match(ctx.favoritePriceAlert(watch), /Cena spadła/);
  assert.equal(ctx.favoritePriceAlerts().length, 1);
  // UI w HTML: przyciski, panel i modal porównania.
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  for (const id of ['favoritesBtn', 'compareBtn', 'saveSearchBtn', 'savedSearchesPanel', 'compareModal', 'compareTableWrap']) {
    assert.match(html, new RegExp(`id="${id}"`));
  }
});


test('kolory: ciemny burgund, jasny lazur z butelkową zielenią, mniej filtrów', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  const quizCss = fs.readFileSync(path.join(root, 'quiz/quiz.css'), 'utf8');
  // Ciemny: czarne tło + burgund; jasny: lazurowe tło + butelkowa zieleń.
  assert.match(html, /--bg: #000000;/);
  assert.match(html, /--accent: #8a1530;/);
  assert.match(html, /html\.light \{[^}]*--bg: #dff2fa;[^}]*--accent: #14532d;/s);
  assert.match(html, /html\.light \{[^}]*--text: #0f3d24;/s);
  assert.match(quizCss, /var\(--accent/);
  // Większy tekst kart i cele dotyku 44 px.
  assert.match(html, /\.watch-card h3 \{ font-size: 1\.125rem;/);
  assert.match(html, /\.watch-card-desc \{ font-size: 0\.875rem;/);
  assert.match(html, /button \{ min-height: 44px; \}/);
  assert.match(app, /class="watch-card /);
  // Mniej filtrów naraz: zaawansowane zwinięte, aktywne się rozwijają.
  assert.match(html, /id="moreFiltersBtn"[^>]*aria-expanded="false"/);
  assert.ok((html.match(/filter-advanced/g) || []).length >= 10);
  assert.match(html, /\.filter-advanced \{ display: none; \}/);
  assert.match(app, /function advancedFiltersActive\(\)/);
  assert.match(app, /initAdvancedFilters\(\);/);
  // Widok prosty: slider, kafelki w jednej linii, marka top 10 + wyszukiwarka.
  assert.match(html, /id="filterModeSlider"[^>]*data-mode="simple"/);
  assert.match(html, /id="simpleFilterRow" class="simple-filter-row"/);
  assert.match(html, /4\. Rodzaj zegarka/);
  assert.match(app, /function topBrands\(limit = 10\)/);
  assert.match(app, /10 najpopularniejszych marek/);
});

test('poprawki: chip L2L, brak placeholdera w modalu, serduszko ulubionych', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  // Chip L2L: kremowe tło, ciemny tekst, burgundowa obwódka.
  assert.match(html, /\.l2l-chip \{[^}]*background: #fff7e6 !important;[^}]*color: #4a0e1c !important;[^}]*border: 1px solid #8a1530;/s);
  assert.match(app, /class="l2l-chip l2l-chip-estimated"/);
  assert.doesNotMatch(app, /bg-amber-950\/60 text-amber-300[^"]*">L2L/);
  // Placeholder toolwatcha: butelkowa zieleń z kremowym akcentem, bez oliwki.
  assert.match(html, /placeholder-theme-toolwatch,[\s\S]*?--placeholder-bg: #14532d;[\s\S]*?--placeholder-accent: #f5e6c8;/);
  assert.doesNotMatch(html, /--placeholder-bg: #3f4a2a;/);
  // Placeholder ukryty także w modalu; karta i modal bez niego.
  assert.doesNotMatch(html, /id="detailImageWrap"/);
  assert.doesNotMatch(app, /renderDetailPlaceholder/);
  assert.doesNotMatch(app, /watch-card[\s\S]{0,200}\$\{renderWatchPlaceholder\(w\)\}/);
  // Ulubione jako serduszko z etykietą dla czytników ekranu.
  assert.match(html, /\.favorite-heart-btn \{ min-width: 44px; min-height: 44px;/);
  assert.match(app, /favorite-heart-btn/);
  assert.match(app, /aria-label="\$\{isFavorite\(w\.id\) \? 'Usuń z ulubionych' : 'Dodaj do ulubionych'\}"/);
});


test('szkice rodzajów zegarków po lewej stronie karty, w tym GMT', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  assert.match(html, /\.watch-card-main \{ display: flex;/);
  assert.match(html, /\.watch-sketch \{ flex: 0 0 5\.25rem;/);
  assert.match(html, /@media \(max-width: 640px\) \{[\s\S]*?\.watch-sketch \{ flex-basis: 4\.25rem;/);
  assert.match(app, /function renderWatchSketch\(watch\)/);
  assert.match(app, /complications\.includes\('gmt'\)/);
  assert.match(app, /sketch-gmt-top/);
  assert.match(app, /data-sketch-kind/);
  // Każdy rodzaj ma własny, rozpoznawalny szkic; sportowy != GADA.
  for (const marker of ['sketch-coin-bezel', 'sketch-nato', 'sketch-fluted',
    'sketch-tachy', 'sketch-gmt-bottom', 'sketch-integrated', 'sketch-rubber',
    'sketch-octagon', 'sketch-digital', 'sketch-numeral-large']) {
    assert.match(app, new RegExp(marker), marker);
  }
  assert.match(app, /sportowy: straps\.rubber/);
  assert.match(app, /gada: straps\.integrated/);
  assert.match(html, /\.watch-sketch-label \{[^}]*white-space: nowrap;/);
  assert.doesNotMatch(app, /renderWatchSketch[\s\S]{0,9000}<img/);
});

test('quiz sticky footer, Pomiń quiz i sklepy w modalu', () => {
  const page = createPageContext();
  for (const file of ['catalog-loader.js', 'quiz/quiz.js', 'app.js']) {
    vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), page.context, { filename: file });
  }
  const ctx = page.context;
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const quizCss = fs.readFileSync(path.join(root, 'quiz/quiz.css'), 'utf8');
  // Quiz: karta w granicach ekranu, opcje przewijane, stopka zawsze widoczna.
  assert.match(quizCss, /\.quiz-card \{[^}]*max-height: calc\(100dvh - 24px\);/s);
  assert.match(quizCss, /\.quiz-options \{[^}]*overflow-y: auto;/s);
  assert.match(quizCss, /\.quiz-footer \{[^}]*position: sticky;[^}]*bottom: 0;/s);
  assert.match(quizCss, /\.quiz-btn \{[^}]*min-height: 48px;/s);
  assert.match(html, /id="quizSkip" class="quiz-btn quiz-btn-skip">Pomiń quiz</);
  assert.match(html, /id="quizClose"[^>]*aria-label="Zamknij quiz" title="Zamknij quiz"/);
  // Sklepy polskie w osobnej grupie, szukane po referencji.
  const links = ctx.buildOfferLinks(
    { brand: 'Sinn', model: '556 A', ref: '556.014', condition: ['nowy'] }, 'nowy');
  const labels = links.map((l) => l.label);
  for (const shop of ['Zatoka Zegarków', 'Time Trend', 'Zegarek.net', 'zegarki.zgora.pl']) {
    assert.ok(labels.includes(shop), shop);
  }
  assert.equal(links[0].group, 'Sklepy polskie');
  assert.match(links.find((l) => l.label === 'Zegarek.net').url, /zegarek\.net\/szukaj\?search=Sinn%20556\.014/);
  const usedLabels = ctx.buildOfferLinks(
    { brand: 'Sinn', model: '556 A', ref: '556.014', condition: ['uzywany'] }, 'uzywany')
    .map((l) => l.label);
  assert.equal(usedLabels.join(','), 'Chrono24,eBay,OLX,Watchfinder (pilot),Allegro Lokalnie');
  // Wszystkie zweryfikowane oferty jako zwarta lista, najtańsza oznaczona.
  const w = { condition: ['nowy'], lowestNew: { status: 'found', checkedAt: '2026-12-30', offerCount: 2,
    lowest: { shop: 'Zatoka Zegarków', pricePln: 5000, url: 'https://zatokazegarkow.pl/x' },
    offers: [
      { shop: 'Time Trend', pricePln: 5400, url: 'https://www.timetrend.pl/x' },
      { shop: 'Zatoka Zegarków', pricePln: 5000, url: 'https://zatokazegarkow.pl/x' },
    ] } };
  const offersHtml = ctx.buildLowestNewHtml(w, 'nowy', new Date(2026, 11, 31));
  assert.match(offersHtml, /Zweryfikowane oferty w polskich sklepach z 30\.12\.2026/);
  assert.ok(offersHtml.indexOf('Zatoka Zegarków') < offersHtml.indexOf('Time Trend'));
  assert.match(offersHtml, /najniższa/);
  // Porównanie: szacunkowe L2L oznaczone jak na karcie.
  const rows = ctx.compareRows([{ brand: 'A', model: 'B', diameterMm: 40, category: 'gada', condition: ['nowy'] }]);
  assert.match(rows.find(([label]) => label === 'Lug-to-lug')[1][0], /^~\d+(\.\d+)? mm \(szac\.\)$/);
  // Usunięcie ostatniego ulubionego wyłącza filtr ulubionych.
  ctx.toggleFavorite('fav-x');
  vm.runInNewContext('favoritesOnly = true', ctx);
  ctx.toggleFavorite('fav-x');
  assert.equal(vm.runInNewContext('favoritesOnly', ctx), false);
});

test('porownanie: widoczny komunikat, latwe zamkniecie, etykieta ofert', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
  // Komunikat o przesuwaniu: wyraźny pasek z ikoną, nie drobny dopisek.
  assert.match(app, /compare-scroll-hint[^>]*>Przesuń tabelę w bok/);
  assert.match(html, /\.compare-scroll-hint \{[^}]*font-weight: 700;[^}]*border: 1px solid var\(--accent\);/s);
  // Łatwe zamknięcie: duży przycisk w nagłówku i stopce, oba sticky.
  assert.match(html, /id="closeCompareModal"[^>]*class="compare-close-btn">Zamknij/);
  assert.match(html, /id="closeCompareModalFoot"[^>]*>Zamknij porównanie</);
  assert.match(html, /\.compare-modal-head \{ position: sticky; top: 0;/);
  assert.match(html, /\.compare-modal-foot \{ position: sticky; bottom: 0;/);
  assert.match(html, /\.compare-close-btn \{ min-height: 48px; min-width: 48px;/);
  assert.match(app, /closeCompareModalFoot/);
  // Oferty i linki w osobnych sekcjach: linki nigdy jako oferty.
  assert.match(app, /✓ Potwierdzone oferty nowych/);
  assert.match(app, /🔎 Linki do wyszukiwania w polskich sklepach/);
  assert.match(app, /bez potwierdzonej oferty ani ceny/);
  assert.doesNotMatch(app, /Brak potwierdzonych ofert nowych/);
  // Placeholderów nie ma w modalu szczegółów.
  assert.doesNotMatch(html, /id="detailImageWrap"/);
  assert.doesNotMatch(app, /renderDetailPlaceholder/);
});
