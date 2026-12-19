(() => {
  const STORAGE_KEY = "watchFinderQuizDone_v1";

  const QUIZ_STEPS = [
    {
      key: "budget",
      title: "Jaki masz budżet?",
      subtitle: "Wybierz orientacyjny przedział cenowy (w PLN).",
      options: [
        { value: "up_to_2500", label: "Do 2 500 zł", test: (w) => toNum(w.pricePln) <= 2500 },
        { value: "2500_6000", label: "2 500 – 6 000 zł", test: (w) => toNum(w.pricePln) > 2500 && toNum(w.pricePln) <= 6000 },
        { value: "6000_15000", label: "6 000 – 15 000 zł", test: (w) => toNum(w.pricePln) > 6000 && toNum(w.pricePln) <= 15000 },
        { value: "15000_40000", label: "15 000 – 40 000 zł", test: (w) => toNum(w.pricePln) > 15000 && toNum(w.pricePln) <= 40000 },
        { value: "over_40000", label: "Powyżej 40 000 zł", test: (w) => toNum(w.pricePln) > 40000 },
        { value: "any", label: "Bez znaczenia", test: () => true },
      ],
    },
    {
      key: "category",
      title: "Do czego głównie szukasz zegarka?",
      subtitle: "Dopasujemy styl koperty i charakter tarczy.",
      options: [
        { value: "gada", label: "Uniwersalny (na co dzień)", test: (w) => norm(w.category) === "gada" },
        { value: "sportowy", label: "Sportowy / diver / chrono", test: (w) => norm(w.category) === "sportowy" },
        { value: "garniturowy", label: "Elegancki / do koszuli", test: (w) => norm(w.category) === "garniturowy" },
        { value: "any", label: "Obojętnie, pokaż wszystko", test: () => true },
      ],
    },
    {
      key: "movement",
      title: "Jaki mechanizm preferujesz?",
      subtitle: "Jeśli dopiero zaczynasz, automat lub kwarc to najwygodniejszy wybór.",
      options: [
        { value: "automatyczny", label: "Automatyczny (nakręca się ruchem ręki)", test: (w) => norm(w.movement).includes("automat") },
        { value: "mechaniczny", label: "Mechaniczny (nakręcany ręcznie)", test: (w) => norm(w.movement).includes("mechan") },
        { value: "kwarc", label: "Kwarcowy (maksymalna bezobsługowość)", test: (w) => norm(w.movement).includes("kwarc") },
        { value: "any", label: "Nie mam preferencji", test: () => true },
      ],
    },
    {
      key: "diameter",
      title: "Jaki rozmiar koperty wolisz?",
      subtitle: "W razie wątpliwości 38–41 mm leży najlepiej na większości nadgarstków.",
      options: [
        { value: "small", label: "Kompaktowy (do 38 mm)", test: (w) => toNum(w.diameterMm) > 0 && toNum(w.diameterMm) <= 38 },
        { value: "medium", label: "Uniwersalny (38 – 41 mm)", test: (w) => toNum(w.diameterMm) >= 38 && toNum(w.diameterMm) <= 41 },
        { value: "large", label: "Większy (powyżej 41 mm)", test: (w) => toNum(w.diameterMm) > 41 },
        { value: "any", label: "Dowolny rozmiar", test: () => true },
      ],
    },
    {
      key: "waterResistance",
      title: "Czy planujesz w nim pływać?",
      subtitle: "Wyższa wodoszczelność daje większy spokój na co dzień i na wyjazdach.",
      options: [
        { value: "swim", label: "Tak (min. 100 m wodoszczelności)", test: (w) => toNum(w.waterResistanceM) >= 100 },
        { value: "diver", label: "Tak, w tym nurkowanie (min. 200 m)", test: (w) => toNum(w.waterResistanceM) >= 200 },
        { value: "casual", label: "Nie, wystarczy odporność na deszcz", test: (w) => toNum(w.waterResistanceM) >= 30 },
        { value: "any", label: "Nie ma znaczenia", test: () => true },
      ],
    },
  ];

  function toNum(v) {
    const n = Number(v);
    return Number.isFinite(n) ? n : 0;
  }

  function norm(v) {
    return String(v || "").trim().toLowerCase();
  }

  function filterByAnswers(watches, answers) {
    return watches.filter((watch) =>
      QUIZ_STEPS.every((step) => {
        const chosen = answers[step.key] || "any";
        const option = step.options.find((o) => o.value === chosen);
        return option ? option.test(watch) : true;
      })
    );
  }

  let initialized = false;

  window.initWatchQuiz = function ({ watches = [], onApply, forceOpen = false } = {}) {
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
    const answers = {};
    let dataset = Array.isArray(watches) ? watches : [];

    const open = () => {
      stepIndex = 0;
      modal.hidden = false;
      renderStep();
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
      if (backBtn) backBtn.style.visibility = stepIndex === 0 ? "hidden" : "visible";
      if (nextBtn) nextBtn.textContent = stepIndex === QUIZ_STEPS.length - 1 ? "Pokaż wyniki" : "Dalej";

      if (!optionsEl) return;
      optionsEl.innerHTML = "";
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

        const filtered = filterByAnswers(dataset, answers);
        close(true);

        if (typeof onApply === "function") {
          onApply(answers, filtered);
        } else {
          window.dispatchEvent(new CustomEvent("watch-quiz:apply", { detail: { answers, filtered } }));
        }
      };
    }

    if (skipBtn) skipBtn.onclick = () => close(true);
    if (closeBtn) closeBtn.onclick = () => close(true);

    const openBtn = document.getElementById("openQuizBtn");
    if (openBtn) openBtn.onclick = open;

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