import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

function loadFilterOrRankWatches() {
  const quizPath = path.resolve("quiz/quiz.js");
  const code = fs.readFileSync(quizPath, "utf8");

  const mockWindow = {
    dispatchEvent: () => {},
  };
  const mockDocument = {
    getElementById: () => null,
    addEventListener: () => {},
  };
  const mockLocalStorage = {
    getItem: () => null,
    setItem: () => {},
  };

  const sandbox = {
    window: mockWindow,
    document: mockDocument,
    localStorage: mockLocalStorage,
    console: { info: () => {}, warn: () => {}, error: () => {} },
    setTimeout: () => {},
    CustomEvent: class CustomEvent {
      constructor(type, init) {
        this.type = type;
        this.detail = init?.detail;
      }
    },
  };

  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: "quiz/quiz.js" });

  assert.equal(
    typeof sandbox.window.__watchQuizInternals?.filterOrRankWatches,
    "function",
    "Brak window.__watchQuizInternals.filterOrRankWatches w quiz/quiz.js"
  );

  return sandbox.window.__watchQuizInternals.filterOrRankWatches;
}

const filterOrRankWatches = loadFilterOrRankWatches();

test("fallback dla over_100000 + automatyczny nie zwraca modeli <= 100 000 zł ani innego mechanizmu", () => {
  const watches = [
    {
      id: "henry-archer-vesterhav",
      name: "Henry Archer Vesterhav",
      pricePln: 2950,
      category: "gada",
      movement: "automatyczny",
      diameterMm: 40,
      waterResistanceM: 200,
    },
    {
      id: "lux-auto-diver",
      name: "Lux Auto Diver",
      pricePln: 145000,
      category: "sportowy",
      movement: "automatyczny",
      diameterMm: 40,
      waterResistanceM: 200,
    },
    {
      id: "lux-quartz-gada",
      name: "Lux Quartz GADA",
      pricePln: 152000,
      category: "gada",
      movement: "kwarcowy",
      diameterMm: 40,
      waterResistanceM: 200,
    },
  ];

  const answers = {
    budget: "over_100000",
    category: "gada",
    movement: "automatyczny",
    diameter: "medium",
    waterResistance: "diver",
  };

  const result = filterOrRankWatches(watches, answers);

  assert.equal(result.fallback, true);
  assert.ok(result.items.length > 0, "Powinien zostać zwrócony model spełniający twarde ograniczenia");
  assert.ok(result.items.every((w) => w.pricePln > 100000));
  assert.ok(result.items.every((w) => w.movement.toLowerCase().includes("automat")));
  assert.ok(!result.items.some((w) => w.name === "Henry Archer Vesterhav"));
  assert.equal(result.items[0].id, "lux-auto-diver");
});

test("ścisłe dopasowanie nadal zwraca wyniki bez fallbacku", () => {
  const watches = [
    {
      id: "exact-match",
      name: "Exact GADA Auto",
      pricePln: 148000,
      category: "gada",
      movement: "automatyczny",
      diameterMm: 39,
      waterResistanceM: 200,
    },
    {
      id: "henry-archer-vesterhav",
      name: "Henry Archer Vesterhav",
      pricePln: 2950,
      category: "gada",
      movement: "automatyczny",
      diameterMm: 40,
      waterResistanceM: 200,
    },
  ];

  const answers = {
    budget: "over_100000",
    category: "gada",
    movement: "automatyczny",
    diameter: "medium",
    waterResistance: "diver",
  };

  const result = filterOrRankWatches(watches, answers);

  assert.equal(result.fallback, false);
  assert.equal(result.items.length, 1);
  assert.equal(result.items[0].id, "exact-match");
});

test("brak modeli spełniających twarde ograniczenia zwraca pustą listę", () => {
  const watches = [
    {
      id: "henry-archer-vesterhav",
      name: "Henry Archer Vesterhav",
      pricePln: 2950,
      category: "gada",
      movement: "automatyczny",
      diameterMm: 40,
      waterResistanceM: 200,
    },
  ];

  const answers = {
    budget: "over_100000",
    category: "gada",
    movement: "automatyczny",
    diameter: "medium",
    waterResistance: "diver",
  };

  const result = filterOrRankWatches(watches, answers);

  assert.equal(result.fallback, true);
  assert.equal(result.items.length, 0);
});