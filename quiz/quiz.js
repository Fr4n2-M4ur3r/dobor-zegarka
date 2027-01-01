(() => {
  const STORAGE_KEY = "watchFinderQuizDone_v1";
  const HARD_KEYS = ["budget", "movement"];
  const SOFT_KEYS = ["category", "diameter", "waterResistance"];

  const QUIZ_STEPS = [
    {
      key: "budget",
      title: "Jaki masz budżet?",
      subtitle: "Wybierz przedział cenowy (w PLN). Pokażemy tylko modele, których cały zakres ceny mieści się w wybranym budżecie.",
      options: [
        { value: "0_1000", label: "Do 1 000 zł", test: (w) => priceRangeWithin(w, 0, 1000) },
        { value: "1000_3000", label: "1 000 – 3 000 zł", test: (w) => priceRangeWithin(w, 1000, 3000) },
        { value: "3000_5000", label: "3 000 – 5 000 zł", test: (w) => priceRangeWithin(w, 3000, 5000) },
        { value: "5000_7500", label: "5 000 – 7 500 zł", test: (w) => priceRangeWithin(w, 5000, 7500) },
        { value: "7500_10000", label: "7 500 – 10 000 zł", test: (w) => priceRangeWithin(w, 7500, 10000) },
        { value: "10000_20000", label: "10 000 – 20 000 zł", test: (w) => priceRangeWithin(w, 10000, 20000) },
        { value: "20000_50000", label: "20 000 – 50 000 zł", test: (w) => priceRangeWithin(w, 20000, 50000) },
        { value: "50000_100000", label: "50 000 – 100 000 zł", test: (w) => priceRangeWithin(w, 50000, 100000) },
        { value: "over_100000", label: "Powyżej 100 000 zł", test: (w) => priceRangeWithin(w, 100000, Infinity) },
        { value: "any", label: "Bez znaczenia", test: () => true },
      ],
    },
    {
      key: "category",
      title: "Do czego głównie szukasz zegarka?",
      subtitle: "Dopasujemy styl koperty i charakter tarczy.",
      options: [
        { value: "gada", label: "Uniwersalny (na co dzień)", test: (w) => matchCategory(w, ["gada", "uniwersal", "everyday", "field"]) },
        { value: "sportowy", label: "Sportowy / diver / chrono / toolwatch", test: (w) => matchCategory(w, ["sport", "diver", "nurek", "chrono", "pilot", "toolwatch"]) },
        { value: "garniturowy", label: "Elegancki / do koszuli", test: (w) => matchCategory(w, ["garnitur", "dress", "elegan", "classic"]) },
        { value: "any", label: "Obojętnie, pokaż wszystko", test: () => true },
      ],
    },
    {
      key: "movement",
      title: "Jaki mechanizm preferujesz?",
      subtitle: "Jeśli dopiero zaczynasz, automat lub kwarc to najwygodniejszy wybór.",
      options: [
        { value: "automatyczny", label: "Automatyczny (nakręca się ruchem ręki)", test: (w) => matchMovement(w, ["automat", "automatic"]) },
        { value: "mechaniczny", label: "Mechaniczny (nakręcany ręcznie)", test: (w) => matchMovement(w, ["mechan", "manual", "hand-wound", "ręczny"]) },
        { value: "kwarc", label: "Kwarcowy (maksymalna bezobsługowość)", test: (w) => matchMovement(w, ["kwarc", "quartz", "solar", "eco-drive", "radio"]) },
        { value: "any", label: "Nie mam preferencji", test: () => true },
      ],
    },
    {
      key: "diameter",
      title: "Jaki rozmiar koperty wolisz?",
      subtitle: "W razie wątpliwości 38–41 mm leży najlepiej na większości nadgarstków. Przedziały są włączne (38 mm pasuje do „do 38” i „38–41”), a rozmiar to kryterium miękkie: gdy żaden model nie spełnia wszystkich odpowiedzi, quiz może pokazać najbliższe dopasowania spoza wybranego przedziału, ale budżet i mechanizm pozostają twarde.",
      options: [
        { value: "small", label: "Kompaktowy (do 38 mm)", test: (w) => { const d = getDiameter(w); return d > 0 && d <= 38; } },
        { value: "medium", label: "Uniwersalny (38 – 41 mm)", test: (w) => { const d = getDiameter(w); return d >= 38 && d <= 41; } },
        { value: "large", label: "Większy (powyżej 41 mm)", test: (w) => getDiameter(w) > 41 },
        { value: "any", label: "Dowolny rozmiar", test: () => true },
      ],
    },
    {
      key: "waterResistance",
      title: "Czy planujesz w nim pływać?",
      subtitle: "Wyższa wodoszczelność daje większy spokój na co dzień i na wyjazdach.",
      options: [
        { value: "swim", label: "Tak (min. 100 m wodoszczelności)", test: (w) => getWR(w) >= 100 },
        { value: "diver", label: "Tak, w tym nurkowanie (min. 200 m)", test: (w) => getWR(w) >= 200 },
        { value: "casual", label: "Nie, wystarczy odporność na deszcz", test: (w) => getWR(w) >= 30 },
        { value: "any", label: "Nie ma znaczenia", test: () => true },
      ],
    },
  ];

  function toNum(v) {
    if (typeof v === "number") return Number.isFinite(v) ? v : 0;
    const cleaned = String(v ?? "").replace(",", ".").match(/-?\d+(\.\d+)?/);
    return cleaned ? Number(cleaned[0]) : 0;
  }

  function norm(v) {
    return String(v ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim()
      .toLowerCase();
  }

  function getPrice(w) {
    return toNum(w.pricePln ?? w.price_pln ?? w.price ?? w.cena);
  }

  // Sortowanie po cenie: zakres sortuje się po dolnej granicy,
  // tak jak w głównym sortowaniu katalogu.
  function getSortPrice(w) {
    const min = toNum(w.priceRange?.min);
    return min > 0 ? min : getPrice(w);
  }

  // Jak w filtrze budżetu: cały zakres ceny musi mieścić się w przedziale.
  function priceRangeWithin(w, min, max) {
    const price = getPrice(w);
    if (price <= 0) return false;
    const rangeMin = toNum(w.priceRange?.min) || price;
    const rangeMax = toNum(w.priceRange?.max) || price;
    return rangeMin > min && rangeMax <= max;
  }

  function getDiameter(w) {
    return toNum(w.diameterMm ?? w.diameter_mm ?? w.diameter ?? w.caseSizeMm);
  }

  function getWR(w) {
    return toNum(w.waterResistanceM ?? w.water_resistance_m ?? w.waterResistance ?? w.wr);
  }

  function matchCategory(w, needles) {
    const val = norm(w.category ?? w.style ?? w.type);
    return needles.some((n) => val.includes(norm(n)));
  }

  function matchMovement(w, needles) {
    const val = norm(w.movement ?? w.caliberType ?? w.mechanism);
    return needles.some((n) => val.includes(norm(n)));
  }

  function getOption(step, answers) {
    const chosen = answers[step.key] || "any";
    return step.options.find((o) => o.value === chosen) || step.options[step.options.length - 1];
  }

  function filterOrRankWatches(watches, answers) {
    const activeSteps = QUIZ_STEPS.filter((step) => (answers[step.key] || "any") !== "any");

    const strict = watches.filter((watch) =>
      activeSteps.every((step) => getOption(step, answers).test(watch))
    );

    if (strict.length > 0) {
      return {
        items: strict,
        fallback: false,
        matchedCriteria: activeSteps.length,
        relaxedCriteria: [],
      };
    }

    const hardSteps = activeSteps.filter((step) => HARD_KEYS.includes(step.key));
    const softSteps = activeSteps.filter((step) => SOFT_KEYS.includes(step.key));
    const relaxedCriteria = softSteps.map((step) => step.key);

    // Budżet i mechanizm pozostają twardymi ograniczeniami w fallbacku.
    const hardFiltered = watches.filter((watch) =>
      hardSteps.every((step) => getOption(step, answers).test(watch))
    );

    if (hardFiltered.length === 0) {
      console.info("[WatchQuiz] Brak modeli spełniających twarde ograniczenia w fallbacku.", {
        total: watches.length,
        hardCriteria: hardSteps.map((s) => s.key),
        relaxedCriteria,
      });
      return {
        items: [],
        fallback: true,
        matchedCriteria: 0,
        relaxedCriteria,
      };
    }

    const scored = hardFiltered
      .map((watch) => {
        let softScore = 0;
        for (const step of softSteps) {
          if (getOption(step, answers).test(watch)) softScore += 1;
        }
        return { watch, softScore };
      })
      .filter((entry) => softSteps.length === 0 || entry.softScore > 0);

    if (scored.length === 0) {
      return {
        items: [],
        fallback: true,
        matchedCriteria: 0,
        relaxedCriteria,
      };
    }

    const bestSoftScore = Math.max(...scored.map((entry) => entry.softScore));

    // Zwracamy wyłącznie modele z najwyższym wynikiem kryteriów miękkich (bez dopychania do 30).
    const fallbackItems = scored
      .filter((entry) => entry.softScore === bestSoftScore)
      .sort((a, b) => getSortPrice(a.watch) - getSortPrice(b.watch))
      .map((entry) => entry.watch);

    const matchedCriteria = hardSteps.length + bestSoftScore;

    console.info("[WatchQuiz] Brak ścisłego dopasowania, użyto fallbacku z twardymi limitami.", {
      total: watches.length,
      hardCriteria: hardSteps.map((s) => s.key),
      relaxedCriteria,
      bestSoftScore,
      matchedCriteria,
      returned: fallbackItems.length,
      sampleKeys: watches[0] ? Object.keys(watches[0]) : [],
    });

    return {
      items: fallbackItems,
      fallback: true,
      matchedCriteria,
      relaxedCriteria,
    };
  }

  window.__watchQuizInternals = { filterOrRankWatches };

  let initialized = false;

  window.initWatchQuiz = function ({ watches = [], onApply, forceOpen = false } = {}) {
    // Wczesna inicjalizacja bez onApply (timeout) nie może nadpisać tej
    // z aplikacji, bo wyniki quizu nie miałyby dokąd wrócić.
    if (initialized && typeof onApply !== "function") return;
    const modal = document.getElementById("quizModal");
    if (!modal) {
      console.warn("[WatchQuiz] Brak #quizModal w DOM.");
      return;
    }

    const progressEl = document.getElementById("quizProgress");
    const titleEl = document.getElementById("quizTitle");
    const subtitleEl = document.getElementById("quizSubtitle");
    const optionsEl = document.getElementById("quizOptions");
    const backBtn = document.getElementById("quizBack");
    const nextBtn = document.getElementById("quizNext");
    const skipBtn = document.getElementById("quizSkip");
    const closeBtn = document.getElementById("quizClose");

    let stepIndex = 0;
    let answers = {};
    let editingResults = false;
    let dataset = Array.isArray(watches) ? watches : [];

    const open = (presetAnswers = null, editing = false, noticeText = null) => {
      stepIndex = 0;
      editingResults = editing;
      const preset = presetAnswers && typeof presetAnswers === "object"
        && QUIZ_STEPS.some((step) => step.key in presetAnswers)
        ? presetAnswers
        : null;
      answers = preset ? { ...preset } : {};
      const notice = document.getElementById("quizEditNotice");
      if (notice) {
        notice.hidden = !editing;
        notice.textContent = editing
          ? (noticeText || "Edytujesz odpowiedzi. Obecne wyniki zostaną nadpisane dopiero po kliknięciu „Pokaż wyniki”; zamknięcie quizu zostawi je bez zmian.")
          : "";
      }
      modal.hidden = false;
      renderStep();
    };

    window.openWatchQuiz = (presetAnswers = null, editing = false, noticeText = null) => {
      open(presetAnswers, editing, noticeText);
    };

    const close = (markDone = true) => {
      if (markDone) localStorage.setItem(STORAGE_KEY, "1");
      modal.hidden = true;
    };

    function renderStep() {
      const step = QUIZ_STEPS[stepIndex];
      if (progressEl) progressEl.textContent = `Pytanie ${stepIndex + 1} z ${QUIZ_STEPS.length}`;
      if (titleEl) titleEl.textContent = step.title;
      if (subtitleEl) subtitleEl.textContent = step.subtitle;
      if (backBtn) backBtn.style.display = stepIndex === 0 ? "none" : "";
      if (nextBtn) nextBtn.textContent = stepIndex === QUIZ_STEPS.length - 1 ? "Pokaż wyniki" : "Dalej";

      if (!optionsEl) return;
      optionsEl.innerHTML = "";
      optionsEl.scrollTop = 0;
      step.options.forEach((opt) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "quiz-option" + (answers[step.key] === opt.value ? " selected" : "");
        btn.textContent = opt.label;
        btn.addEventListener("click", () => {
          answers[step.key] = opt.value;
          optionsEl.querySelectorAll(".quiz-option").forEach((el) => el.classList.remove("selected"));
          btn.classList.add("selected");
        });
        optionsEl.appendChild(btn);
      });
    }

    if (backBtn) {
      backBtn.onclick = () => {
        if (stepIndex > 0) {
          stepIndex -= 1;
          renderStep();
        }
      };
    }

    if (nextBtn) {
      nextBtn.onclick = async () => {
        const step = QUIZ_STEPS[stepIndex];
        if (!answers[step.key]) answers[step.key] = "any";

        if (stepIndex < QUIZ_STEPS.length - 1) {
          stepIndex += 1;
          renderStep();
          return;
        }

        if (!dataset.length) {
          try {
            const res = await fetch("./watches.json");
            const json = await res.json();
            dataset = Array.isArray(json) ? json : Array.isArray(json.watches) ? json.watches : [];
          } catch (err) {
            console.warn("[WatchQuiz] Nie udało się dociągnąć watches.json:", err);
          }
        }

        const result = filterOrRankWatches(dataset, answers);
        close(true);

        if (typeof onApply === "function") {
          const summary = QUIZ_STEPS.map((step) => getOption(step, answers).label).join(" · ");
          onApply(answers, result.items, { ...result, summary });
        } else {
          window.dispatchEvent(new CustomEvent("watch-quiz:apply", { detail: { answers, ...result } }));
        }
      };
    }

    if (skipBtn) skipBtn.onclick = () => close(true);
    if (closeBtn) closeBtn.onclick = () => close(true);

    initialized = true;

    if (forceOpen || !localStorage.getItem(STORAGE_KEY)) {
      open();
    }
  };

  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(() => {
      if (!initialized && document.getElementById("quizModal")) {
        window.initWatchQuiz({ forceOpen: false });
      }
    }, 300);
  });
})();