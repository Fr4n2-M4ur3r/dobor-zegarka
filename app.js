const BUDGET_RANGES = [
  { id: 'any', label: 'Dowolny budżet', min: 0, max: Infinity },
  { id: '0-1000', label: 'do 1 000 zł', min: 0, max: 1000 },
  { id: '1000-3000', label: '1 000 – 3 000 zł', min: 1000, max: 3000 },
  { id: '3000-5000', label: '3 000 – 5 000 zł', min: 3000, max: 5000 },
  { id: '5000-7500', label: '5 000 – 7 500 zł', min: 5000, max: 7500 },
  { id: '7500-10000', label: '7 500 – 10 000 zł', min: 7500, max: 10000 },
  { id: '10000-20000', label: '10 000 – 20 000 zł', min: 10000, max: 20000 },
  { id: '20000-50000', label: '20 000 – 50 000 zł', min: 20000, max: 50000 },
  { id: '50000+', label: '50 000 zł+', min: 50000, max: Infinity }
];

const MOVEMENT_LABELS = {
  kwarc: 'Kwarc',
  kwarc_solarny: 'Kwarc solarny',
  mechaniczny: 'Mechaniczny',
  automatyczny: 'Automatyczny'
};

const CATEGORY_LABELS = {
  gada: 'GADA / uniwersalny',
  garniturowy: 'Garniturowy',
  sportowy: 'Sportowy'
};

const BRAND_URLS = {
  'Atlantic': 'https://atlantic-watches.ch',
  'Baltic': 'https://baltic-watches.com',
  'Casio': 'https://www.casio.com',
  'Certina': 'https://www.certina.com',
  'Citizen': 'https://www.citizenwatch.com',
  'Doxa': 'https://doxawatches.com',
  'Frederique Constant': 'https://frederiqueconstant.com',
  'Glycine': 'https://glycine-watch.ch',
  'Hamilton': 'https://www.hamiltonwatch.com',
  'Junghans': 'https://www.junghans.de',
  'Longines': 'https://www.longines.com',
  'Maurice Lacroix': 'https://www.mauricelacroix.com',
  'Mido': 'https://www.midowatches.com',
  'Nomos': 'https://nomos-glashuette.com',
  'Omega': 'https://www.omegawatches.com',
  'Orient': 'https://orient-watch.com',
  'Oris': 'https://www.oris.ch',
  'Rado': '