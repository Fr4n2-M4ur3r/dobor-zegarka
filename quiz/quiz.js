(() => {
  const STORAGE_KEY = "watchFinderQuizDone_v1";

  const QUIZ_STEPS = [
    {
      key: "budget",
      title: "Jaki masz budżet?",
      subtitle: "Wybierz orientacyjny przedział cenowy (w PLN).",
      options: [
        { value: "up_to_2500", label: "Do 2 500 zł", test: (w) => w.pricePln <= 2500 },
        { value: "2500_6000", label: "2 500 – 6 000 zł", test: (w) => w.pricePln > 2500 && w.pricePln <= 6000 },
        { value: "6000_15000", label: "6 000 – 15 000 zł", test: (w) => w.pricePln > 6000 && w.pricePln <= 15000 },
        { value: "15000_40000", label: "15 000 – 40 000 zł", test: (w) => w.pricePln > 15000 && w.pricePln <= 40000 },
        { value: "over_40000", label: "Powyżej 40 000 zł", test: (w) => w.pricePln > 40000 },
        { value: "any", label: "Bez znaczenia", test: () => true },
      ],
    },
    {
      key: "category",
      title: "Do czego głównie szukasz zegarka?",
      subtitle: "Dopasujemy styl koperty i charakter tarczy.",
      options: [
        { value: "gada", label: "Uniwersalny (na co dzień)", test: (w) => w.category === "gada" },
        { value: "sportowy", label: "Sportowy / diver / chrono", test: (w) => w.category === "sportowy" },
        { value: "garniturowy", label: "Elegancki / do koszuli", test: (w) => w.category === "garniturowy" },
        { value: "any", label: "Obojętnie, pokaż wszystko", test: () => true },
      ],
    },
    {
      key: "movement",
      title: "Jaki mechanizm preferujesz?",
      subtitle: "Jeśli dopiero zaczynasz, automat lub kwarc to najwygodniejszy wybór.",
      options: [
        { value: "automatyczny", label: "Automatyczny (nakręca się ruchem ręki)", test: (w) => w.movement === "automatyczny" },
        { value: "mechaniczny", label: "Mechaniczny (nakręcany ręcznie)", test: (w) => w.movement === "mechaniczny" },
        { value: "kwarc", label: "Kwarcowy (maksymalna bezobsługowość)", test: (w) => w.movement === "kwarc" },
        { value: "any", label: "Nie mam preferencji", test: () => true },
      ],
    },
    {
      key: "diameter",
      title: "Jaki rozmiar koperty wolisz?",
      subtitle: "W razie wątpliwości 38–41 mm leży najlepiej na większości nadgarstków.",
      options: [
        { value: "small", label: "Kompaktowy (do 38 mm)", test: (w) => Number(w.diameterMm) <= 38 },
        { value: "medium", label: "Uniwersalny (38 – 41 mm)", test: (w) => Number(w.diameterMm) >= 38 && Number(w.diameterMm) <= 41 },
        { value: "large", label: "Większy (powyżej 41 mm)", test: (w) => Number(w.diameterMm) > 41 },
        { value: "any", label: "Dowolny rozmiar", test: () => true },
      ],
    },
    {
      key: "waterResistance",
      title: "Czy planujesz w nim pływać?",
      subtitle: "Wyższa wodoszczelność daje większy spokój na co dzień i na wyjazdach.",
      options: [
        { value: "swim", label: "Tak (min. 100 m wodoszczelności)", test: (w) => Number(w.waterResistanceM) >= 100 },
        { value: "diver", label: "Tak, w tym nurkowanie (min. 200 m)", test: (w) => Number(w.waterResistanceM) >= 200 },
        { value: "casual", label: "Nie, wystarczy odporność na deszcz", test: (w) => Number(w.waterResistanceM) >= 30 },
        { value: "any", label: "Nie ma znaczenia", test: () => true },
      ],
    },
  ];

  function filterByAnswers(watches, answers) {
    return watches.filter((watch) =>
      QUIZ_STEPS.every((step) => {
        const chosen = answers[step.key] || "any";
        const option = step.options.find((o) => o.value === chosen);
        return option ? option.test(watch) : true;
      })
    );
  }

  window.initWatchQuiz = function ({ watches, onApply, forceOpen = false }) {
    const modal = document.getElementById("quizModal");
    if (!modal || !Array.isArray(watches)) return;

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
      progressEl.textContent = `Pytanie ${stepIndex + 1} z ${QUIZ_STEPS.length}`;
      titleEl.textContent = step.title;
      subtitleEl.textContent = step.subtitle;
      backBtn.style.visibility = stepIndex === 0 ? "hidden" : "visible";
      nextBtn.textContent = stepIndex === QUIZ_STEPS.length - 1 ? "Pokaż wyniki" : "Dalej";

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

    backBtn.onclick = () => {
      if (stepIndex > 0) {
        stepIndex -= 1;
        renderStep();
      }
    };

    nextBtn.onclick = () => {
      const step = QUIZ_STEPS[stepIndex];
      if (!answers[step.key]) answers[step.key] = "any";

      if (stepIndex < QUIZ_STEPS.length - 1) {
        stepIndex += 1;
        renderStep();
      } else {
        const filtered = filterByAnswers(watches, answers);
        close(true);
        if (typeof onApply === "function") onApply(answers, filtered);
      }
    };

    skipBtn.onclick = () => close(true);
    closeBtn.onclick = () => close(true);

    const openBtn = document.getElementById("openQuizBtn");
    if (openBtn) openBtn.onclick = open;

    if (forceOpen || !localStorage.getItem(STORAGE_KEY)) {
      open();
    }
  };
})();