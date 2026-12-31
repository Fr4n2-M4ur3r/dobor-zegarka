const BUDGET_RANGES = [
  { id: 'any', label: 'Dowolny budżet', min: 0, max: Infinity },
  { id: '0-1000', label: 'do 1 000 zł', min: 0, max: 1000 },
  { id: '1000-3000', label: '1 000 – 3 000 zł', min: 1000, max: 3000 },
  { id: '3000-5000', label: '3 000 – 5 000 zł', min: 3000, max: 5000 },
  { id: '5000-7500', label: '5 000 – 7 500 zł', min: 5000, max: 7500 },
  { id: '7500-10000', label: '7 500 – 10 000 zł', min: 7500, max: 10000 },
  { id: '10000-20000', label: '10 000 – 20 000 zł', min: 10000, max: 20000 },
  { id: '20000-50000', label: '20 000 – 50 000 zł', min: 20000, max: 50000 },
  { id: '50000-100000', label: '50 000 – 100 000 zł', min: 50000, max: 100000 },
  { id: '100000+', label: '100 000 zł+', min: 100000, max: Infinity },
  { id: 'no-price', label: 'Cena nie została podana', min: 0, max: 0 }
];

const MOVEMENT_LABELS = {
  kwarc: 'Kwarc',
  kwarc_solarny: 'Kwarc solarny',
  solarny: 'Kwarc solarny',
  mechaniczny: 'Mechaniczny',
  manualny: 'Manualny',
  automatyczny: 'Automatyczny',
  smartwatch: 'Smartwatch'
};

const CATEGORY_LABELS = {
  gada: 'GADA / uniwersalny',
  garniturowy: 'Garniturowy',
  sportowy: 'Sportowy',
  sport: 'Sport',
  diver: 'Diver',
  pilot: 'Pilot',
  chronograf: 'Chronograf',
  field: 'Field',
  toolwatch: 'Toolwatch',
  gmt: 'GMT',
  luksusowy: 'Luksusowy',
  smartwatch: 'Smartwatch'
};

const COMPLICATION_LABELS = {
  tourbillon: 'Tourbillon',
  'grand-complication': 'Grand Complication',
  compressor: 'Compressor',
  'perpetual-calendar': 'Kalendarz wieczysty',
  'annual-calendar': 'Kalendarz roczny',
  'equation-of-time': 'Równanie czasu',
  'minute-repeater': 'Repetier minutowy',
  flyback: 'Flyback',
  retrograde: 'Wskazówka retrogradacyjna',
  'world-time': 'Czas światowy',
  moonphase: 'Faza Księżyca',
  'power-reserve': 'Rezerwa chodu',
  alarm: 'Alarm',
  gmt: 'GMT',
  chronograph: 'Chronograf'
};

const COLOR_LABELS_PL = {
  czarny: 'czarny',
  bialy: 'biały',
  niebieski: 'niebieski',
  srebrny: 'srebrny',
  zielony: 'zielony',
  zloty: 'złoty',
  szary: 'szary',
  brazowy: 'brązowy',
  czerwony: 'czerwony',
  rozowy: 'różowy',
  bezowy: 'beżowy',
  pomaranczowy: 'pomarańczowy',
  zolty: 'żółty',
  fioletowy: 'fioletowy',
  burgundowy: 'burgundowy',
  turkusowy: 'turkusowy'
};

function formatColorLabel(color) {
  return COLOR_LABELS_PL[color] || color || '';
}

// Materiały tarczy, które w danych źródłowych bywają wpisane w pole
// caseMaterial (np. „Mother of Pearl” jako jedyny materiał). W UI pokazujemy
// je jako tarczę, nie kopertę; dane źródłowe zostają bez zmian.
const DIAL_MATERIALS = new Set([
  'mother of pearl', 'mother-of-pearl', 'enamel', 'aventurine',
  'lapis lazuli', 'meteorite', 'onyx', 'malachite', "tiger's eye",
  'jade', 'opal', 'agate', 'jasper', 'sodalite', 'dumortierite',
  'marble', 'sunstone', "bull's eye", 'coeur de rubis',
  'hermalite specularite', 'bronzite', 'ivory'
]);

function splitCaseAndDialMaterials(value) {
  const caseParts = [];
  const dialParts = [];
  String(value || '')
    .split(/\s*,\s*|\s*\/\s*/)
    .map((part) => part.trim())
    .filter(Boolean)
    .forEach((part) => {
      const lower = part.toLowerCase();
      if (DIAL_MATERIALS.has(lower)) dialParts.push(part);
      else if (lower === 'white gold with mother-of-pearl dial') {
        caseParts.push('White Gold');
        dialParts.push('Mother of Pearl');
      } else caseParts.push(part);
    });
  return { caseParts, dialParts };
}

function formatMaterialBadges(w) {
  if (!w?.caseMaterial) return '';
  const { caseParts, dialParts } = splitCaseAndDialMaterials(w.caseMaterial);
  const badges = [];
  if (caseParts.length) {
    badges.push(`<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">Koperta: ${escapeHtml(translateMaterialLabel(caseParts.join(', ')))}</span>`);
  }
  if (dialParts.length) {
    badges.push(`<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">Tarcza: ${escapeHtml(translateMaterialLabel(dialParts.join(', ')))}</span>`);
  }
  return badges.join('');
}

const FINISH_STYLE_LABELS = {
  skeleton: 'Skeleton',
  'open-heart': 'Open Heart',
  guilloche: 'Guilloché'
};

function getSelectedComplications() {
  if (typeof document.querySelectorAll !== 'function') return [];
  return Array.from(
    document.querySelectorAll('#complications input[type="checkbox"]:checked')
  ).map((input) => input.value);
}

function matchesComplicationsFilter(w, selected) {
  if (!selected?.length) return true;
  const tags = Array.isArray(w.complications) ? w.complications : [];
  return selected.every((tag) => tags.includes(tag));
}

function updateComplicationsToggleLabel() {
  const label = el('complicationsToggleLabel');
  if (!label) return;
  const count = getSelectedComplications().length;
  label.textContent = count ? `Komplikacje (${count})` : 'Komplikacje';
}

function closeComplicationsDropdown() {
  el('complications')?.classList?.add('hidden');
  el('complicationsToggle')?.setAttribute?.('aria-expanded', 'false');
}

function getSelectedFinishStyles() {
  if (typeof document.querySelectorAll !== 'function') return [];
  return Array.from(
    document.querySelectorAll('#finishStyles input[type="checkbox"]:checked')
  ).map((input) => input.value);
}

function matchesFinishStylesFilter(w, selected) {
  if (!selected?.length) return true;
  const tags = Array.isArray(w.finishStyles) ? w.finishStyles : [];
  // Style sa rozlaczne w danych, wiec kilka zaznaczen to suma (OR),
  // inaczej wybor dwoch stylow zawsze dawalby zero wynikow.
  return selected.some((tag) => tags.includes(tag));
}

function updateFinishStylesToggleLabel() {
  const label = el('finishStylesToggleLabel');
  if (!label) return;
  const count = getSelectedFinishStyles().length;
  label.textContent = count ? `Style wykończenia (${count})` : 'Style wykończenia';
}

function closeFinishStylesDropdown() {
  el('finishStyles')?.classList?.add('hidden');
  el('finishStylesToggle')?.setAttribute?.('aria-expanded', 'false');
}

const PLACEHOLDER_CATEGORY_LABELS = {
  gada: 'GADA',
  garniturowy: 'Garniturowy',
  sportowy: 'Sportowy',
  sport: 'Sport',
  diver: 'Diver',
  pilot: 'Pilot',
  chronograf: 'Chronograf',
  field: 'Field',
  toolwatch: 'Toolwatch',
  gmt: 'GMT',
  luksusowy: 'Luksusowy',
  smartwatch: 'Smartwatch'
};

const PRICE_TYPE_LABELS = {
  street: 'cena ofertowa w Polsce',
  retail: 'oferty sklepów w Polsce',
  dealer: 'oferty dealerów w Polsce',
  msrp: 'cena katalogowa (MSRP)',
  market: 'rynek wtórny',
  secondary: 'rynek wtórny'
};


// Etykiety materiałów tłumaczymy tylko w UI; dane źródłowe zostają bez zmian.
// Słownik pokrywa wszystkie wartości caseMaterial z katalogu (także złożone,
// rozdzielane przecinkami/ukośnikami) oraz typowe wartości strapMaterial,
// gdyby pojawiły się w danych. Nieznane nazwy zostają jak w źródle.
const MATERIAL_LABELS_PL = {
  'stainless steel': 'stal nierdzewna',
  'stainless steel 316l': 'stal nierdzewna 316L',
  'stainless steel 316l pvd': 'stal nierdzewna 316L z powłoką PVD',
  'stainless steel pvd': 'stal nierdzewna z powłoką PVD',
  'steel': 'stal',
  'black pvd steel': 'stal z czarną powłoką PVD',
  'pvd coated steel': 'stal z powłoką PVD',
  'pvd-coated steel': 'stal z powłoką PVD',
  'pvd-coated steel with moon dust': 'stal z powłoką PVD i pyłem księżycowym',
  'gold-plated steel': 'stal pozłacana',
  'steel with titanic steel': 'stal ze stalą z Titanica',
  'steel with moon dust': 'stal z pyłem księżycowym',
  'steel with delorean dmc-12 steel': 'stal ze stalą z DeLoreana DMC-12',
  'steel with diamonds': 'stal z diamentami',
  'titanium': 'tytan',
  'grade 5 titanium': 'tytan klasy 5',
  'dlc-coated titanium': 'tytan z powłoką DLC',
  'black titanium carbide': 'czarny węglik tytanu',
  'black titanium carbide coated titanium': 'tytan pokryty czarnym węglikiem tytanu',
  'ceramic': 'ceramika',
  'black ceramic': 'czarna ceramika',
  'bioceramic': 'bioceramika',
  'white gold': 'białe złoto',
  'rose gold': 'różowe złoto',
  'pink gold': 'różowe złoto',
  'yellow gold': 'żółte złoto',
  'red gold': 'czerwone złoto',
  'gold': 'złoto',
  '18k gold': 'złoto 18 karatów',
  '18k white gold': 'białe złoto 18 karatów',
  '18k rose gold': 'różowe złoto 18 karatów',
  '18k pink gold': 'różowe złoto 18 karatów',
  '18k yellow gold': 'żółte złoto 18 karatów',
  'sedna gold': 'złoto Sedna',
  'magic gold': 'złoto Magic',
  'king gold': 'złoto King',
  'honey gold': 'miodowe złoto',
  'bronze gold': 'brązowe złoto',
  'white gold with hand-engraved gold': 'białe złoto z ręcznie grawerowanym złotem',
  'white gold with mother-of-pearl dial': 'białe złoto z tarczą z masy perłowej',
  'red gold with pvd treatment': 'czerwone złoto z powłoką PVD',
  'mother of pearl': 'masa perłowa',
  'mother-of-pearl': 'masa perłowa',
  'enamel': 'emalia',
  'platinum': 'platyna',
  'platinum 950': 'platyna 950',
  'resin': 'żywica',
  'brass': 'mosiądz',
  'bronze': 'brąz',
  'carbon': 'karbon',
  'forged carbon': 'kuty karbon',
  'plastic': 'tworzywo sztuczne',
  'superluminova': 'Super-LumiNova',
  'luminova': 'LumiNova',
  'silver': 'srebro',
  'sapphire': 'szafir',
  'sapphire crystal case': 'koperta ze szkła szafirowego',
  'lapis lazuli': 'lapis lazuli',
  'diamond': 'diament',
  'diamonds': 'diamenty',
  'meteorite': 'meteoryt',
  'aventurine': 'awenturyn',
  'aluminium': 'aluminium',
  'aluminum': 'aluminium',
  'onyx': 'onyks',
  'tungsten': 'wolfram',
  'acrylic': 'akryl',
  'palladium': 'pallad',
  'zirconium': 'cyrkon',
  'malachite': 'malachit',
  'silicone': 'silikon',
  'zalium': 'Zalium',
  "tiger's eye": 'tygrysie oko',
  'jade': 'jadeit',
  'fiber glass': 'włókno szklane',
  'fiberglass': 'włókno szklane',
  'opal': 'opal',
  'jasper': 'jaspis',
  'composite': 'kompozyt',
  'wood': 'drewno',
  'sodalite': 'sodalit',
  'rhodium': 'rod',
  'rubber': 'guma',
  'copper': 'miedź',
  'cermet': 'cermet',
  'ceramos': 'Ceramos',
  'tantalum': 'tantal',
  'leather': 'skóra',
  'agate': 'agat',
  'hermalite specularite': 'Hermalite Specularite',
  "bull's eye": 'bycze oko',
  'bmg': 'BMG',
  'polyurethane': 'poliuretan',
  'pvd': 'powłoka PVD',
  'sunstone': 'kamień słoneczny',
  'quartz': 'kwarc',
  'coeur de rubis': 'serce z rubinu',
  'dumortierite': 'dumortieryt',
  'marble': 'marmur',
  'ivory': 'kość słoniowa',
  'ruby': 'rubin',
  'ceratanium': 'Ceratanium',
  'bronzite': 'bronzyt',
  'moon dust': 'pył księżycowy',
  // Typowe materiały paska/bransolety (strapMaterial/braceletMaterial).
  'stainless steel bracelet': 'bransoleta ze stali nierdzewnej',
  'titanium bracelet': 'bransoleta tytanowa',
  'ceramic bracelet': 'bransoleta ceramiczna',
  'bracelet': 'bransoleta',
  'alligator': 'skóra aligatora',
  'alligator leather': 'skóra aligatora',
  'crocodile': 'skóra krokodyla',
  'crocodile leather': 'skóra krokodyla',
  'calfskin': 'skóra cielęca',
  'calf leather': 'skóra cielęca',
  'suede': 'zamsz',
  'nylon': 'nylon',
  'nato': 'NATO',
  'fabric': 'tkanina',
  'canvas': 'płótno',
  'textile': 'tekstylia',
  'mesh': 'siateczka mesh',
  'milanese': 'bransoleta mediolańska',
  'synthetic': 'materiał syntetyczny',
  'metal': 'metal',
  // Wartości już polskie w opisach — zostają bez zmian.
  'stal nierdzewna': 'stal nierdzewna',
  'tytan': 'tytan',
  'ceramika': 'ceramika',
  'białe złoto': 'białe złoto',
  'różowe złoto': 'różowe złoto',
  'żółte złoto': 'żółte złoto',
  'czerwone złoto': 'czerwone złoto',
  'platyna': 'platyna',
  'żywica': 'żywica',
  'brąz': 'brąz',
  'tworzywo': 'tworzywo',
  'srebro': 'srebro'
};

const STRAP_LABELS_PL = {
  bransoleta: 'Bransoleta',
  skora: 'Pasek skórzany',
  guma: 'Pasek gumowy',
  nato: 'Pasek NATO',
  pasek: 'Pasek'
};

function translateMaterialPart(part) {
  const raw = String(part || '').trim();
  if (!raw) return raw;
  const direct = MATERIAL_LABELS_PL[raw.toLowerCase()];
  if (direct) return direct;
  // Złożone frazy typu „Titanium and carbon”, „18k gold or platinum”,
  // „Yellow gold with diamonds”: tłumaczymy znane frazy i łączniki,
  // nieznane fragmenty zostawiamy w oryginale.
  const phrases = Object.keys(MATERIAL_LABELS_PL).sort((a, b) => b.length - a.length);
  const pattern = new RegExp(
    phrases.map((phrase) => phrase.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'),
    'gi'
  );
  return raw
    .replace(pattern, (match) => MATERIAL_LABELS_PL[match.toLowerCase()] || match)
    .replace(/\band\b/gi, 'i')
    .replace(/\bor\b/gi, 'lub')
    .replace(/\bwith\b/gi, 'z');
}

function translateMaterialLabel(value) {
  if (!value) return '';
  return String(value)
    .split(/(\s*,\s*|\s*\/\s*)/)
    .map((part) => (/^[\s,/]+$/.test(part) ? part : translateMaterialPart(part)))
    .join('')
    .replace(/,\s*(lub|i)\s+/g, ' $1 ');
}

function formatStrapLabel(w) {
  const material = w?.strapMaterial || w?.braceletMaterial;
  if (material) return `Pasek: ${translateMaterialLabel(material)}`;
  return STRAP_LABELS_PL[w?.strap] || '';
}

// Materiał koperty bywa też wpisany po angielsku w opisie
// („Koperta: brass, średnica …”) — tłumaczymy tylko ten fragment.
function translateDescriptionMaterials(desc) {
  if (!desc) return '';
  return String(desc).replace(
    /(Koperta:\s*)(.+?)(?=,\s*średnica|\.(?:\s|$))/,
    (_match, _prefix, material) => {
      const { caseParts, dialParts } = splitCaseAndDialMaterials(material);
      const parts = [];
      if (caseParts.length) parts.push(`Koperta: ${translateMaterialLabel(caseParts.join(', '))}`);
      if (dialParts.length) parts.push(`tarcza: ${translateMaterialLabel(dialParts.join(', '))}`);
      return parts.join(', ') || `Koperta: ${translateMaterialLabel(material)}`;
    }
  );
}

const BRAND_URLS = {
  'A. Lange & Söhne': 'https://www.alange-soehne.com',
  'Adriatica': 'https://www.adriaticawatches.ch',
  'Alpina': 'https://alpinawatches.com',
  'anOrdain': 'https://anordain.com',
  'Armin Strom': 'https://arminstrom.com',
  'Arnold & Son': 'https://www.arnoldandson.com',
  'Atlantic': 'https://atlantic-watches.ch',
  'Audemars Piguet': 'https://www.audemarspiguet.com',
  'Autodromo': 'https://www.autodromo.com',
  'Baltic': 'https://baltic-watches.com',
  'Balticus': 'https://balticus-watches.com',
  'Baume & Mercier': 'https://www.baume-et-mercier.com',
  'Bell & Ross': 'https://www.bellross.com',
  'Bering': 'https://beringtime.com',
  'Blancpain': 'https://www.blancpain.com',
  'Błonie': 'https://zegarkiblonie.com',
  'Boccia': 'https://www.boccia.com',
  'Bovet': 'https://www.bovet.com',
  'Braun': 'https://braun-clocks.com',
  'Breguet': 'https://www.breguet.com',
  'Breitling': 'https://www.breitling.com',
  'Brew': 'https://www.brew-watches.com',
  'Bulgari': 'https://www.bulgari.com',
  'Bulova': 'https://www.bulova.com',
  'Cartier': 'https://www.cartier.com',
  'Casio': 'https://www.casio.com',
  'Certina': 'https://www.certina.com',
  'Chopard': 'https://www.chopard.com',
  'Christopher Ward': 'https://www.christopherward.com',
  'Chronoswiss': 'https://chronoswiss.com',
  'Citizen': 'https://www.citizenwatch.com',
  'Corum': 'https://www.corum-watches.com',
  'Czapek & Cie.': 'https://czapek.com',
  'D. Dornblüth & Sohn': 'https://www.dornblueth.com',
  'Damasko': 'https://www.damasko-watches.com',
  'Dan Henry': 'https://danhenrywatches.com',
  'De Bethune': 'https://www.debethune.ch',
  'Direnzo': 'https://direnzowatches.com',
  'Doxa': 'https://doxawatches.com',
  'Dugena': 'https://www.dugena.de',
  'Ebel': 'https://www.ebel.com',
  'Echo/Neutra': 'https://echoneutra.com',
  'Edox': 'https://www.edox.ch',
  'Eterna': 'https://www.eterna.com',
  'F.P. Journe': 'https://www.fpjourne.com',
  'Farer': 'https://farer.com',
  'Festina': 'https://festina.com',
  'Formex': 'https://formexwatch.com',
  'Franck Muller': 'https://www.franckmuller.com',
  'Frederique Constant': 'https://frederiqueconstant.com',
  'Furlan Marri': 'https://www.furlanmarri.com',
  'G. Gerlach': 'https://www.gerlach.org.pl',
  'Girard-Perregaux': 'https://www.girard-perregaux.com',
  'Glashütte Original': 'https://www.glashuette-original.com',
  'Glycine': 'https://glycine-watch.ch',
  'Grand Seiko': 'https://www.grand-seiko.com',
  'Greubel Forsey': 'https://www.greubelforsey.com',
  'Grönefeld': 'https://www.gronefeld.com',
  'H. Moser & Cie.': 'https://www.h-moser.com',
  'Habring²': 'https://www.habring2.com',
  'Halios': 'https://halioswatches.com',
  'Hamilton': 'https://www.hamiltonwatch.com',
  'Hanhart': 'https://www.hanhart.com',
  'Henry Archer': 'https://henryarcher.com',
  'Holthinrichs': 'https://holthinrichswatches.com',
  'Hublot': 'https://www.hublot.com',
  'Invicta': 'https://www.invictawatch.com',
  'Iron Annie': 'https://www.pointtec.de/ironannie/',
  'IWC': 'https://www.iwc.com',
  'Jacob & Co.': 'https://jacobandco.com',
  'Jaeger-LeCoultre': 'https://www.jaeger-lecoultre.com',
  'Junghans': 'https://www.junghans.de',
  'Junkers': 'https://www.junkers.de',
  'Kari Voutilainen': 'https://www.voutilainen.ch',
  'KUDOKE': 'https://www.kudoke.eu',
  'Kurono Tokyo': 'https://kuronotokyo.com',
  'Laco': 'https://www.laco.de',
  'Laurent Ferrier': 'https://laurentferrier.ch',
  'Laventure': 'https://www.laventure.swiss',
  'LIP': 'https://www.lip.fr',
  'Longines': 'https://www.longines.com',
  'Lorier': 'https://www.lorierwatches.com',
  'Lorus': 'https://www.loruswatches.com',
  'Louis Erard': 'https://www.louiserard.com',
  'Maen': 'https://www.maenwatches.com',
  'Maurice Lacroix': 'https://www.mauricelacroix.com',
  'MB&F': 'https://www.mbandf.com',
  'Meistersinger': 'https://www.meistersinger.com',
  'Mido': 'https://www.midowatches.com',
  'MING': 'https://www.ming.watch',
  'Mondaine': 'https://mondaine.com',
  'Monta': 'https://montawatch.com',
  'Montblanc': 'https://www.montblanc.com',
  'Moritz Grossmann': 'https://www.grossmann-uhren.com',
  'Mühle Glashütte': 'https://www.muehle-glashuette.de',
  'Nivada Grenchen': 'https://nivadagrenchenofficial.com',
  'Nodus': 'https://www.noduswatches.com',
  'NOMOS Glashütte': 'https://nomos-glashuette.com',
  'Oak & Oscar': 'https://oakandoscar.com',
  'Omega': 'https://www.omegawatches.com',
  'Orient': 'https://orient-watch.com',
  'Orient Star': 'https://orient-watch.com',
  'Oris': 'https://www.oris.ch',
  'Out of Order': 'https://outoforderwatches.com',
  'Panerai': 'https://www.panerai.com',
  'Parmigiani Fleurier': 'https://www.parmigiani.com',
  'Patek Philippe': 'https://www.patek.com',
  'Perrelet': 'https://www.perrelet.com',
  'Piaget': 'https://www.piaget.com',
  'Poljot': 'https://www.poljot-international.com',
  'Pulsar': 'https://www.pulsarwatches.com',
  'Q&Q': 'https://www.qq-watch.jp',
  'QLOCKTWO': 'https://www.qlocktwo.com',
  'Rado': 'https://www.rado.com',
  'Raymond Weil': 'https://www.raymond-weil.com',
  'Ressence': 'https://ressencewatches.com',
  'Richard Mille': 'https://www.richardmille.com',
  'Roamer': 'https://roamer.ch',
  'Roger Dubuis': 'https://www.rogerdubuis.com',
  'Rolex': 'https://www.rolex.com',
  'Romain Gauthier': 'https://www.romaingauthier.com',
  'RZE': 'https://www.rzewatches.com',
  'Sartory Billard': 'https://sartory-billard.com',
  'Seiko': 'https://www.seikowatches.com',
  'Seiko Credor': 'https://www.credor.com',
  'Serica': 'https://www.serica-watches.com',
  'Sinn': 'https://www.sinn.de',
  'Skagen': 'https://www.skagen.com',
  'Speake-Marin': 'https://www.speake-marin.com',
  'Spinnaker': 'https://spinnaker-watches.com',
  'Squale': 'https://www.squale.ch',
  'Sternglas': 'https://www.sternglas.com',
  'Stowa': 'https://www.stowa.de',
  'Studio Underd0g': 'https://underd0g.com',
  'Swatch': 'https://www.swatch.com',
  'Tag Heuer': 'https://www.tagheuer.com',
  'Timex': 'https://www.timex.com',
  'Tissot': 'https://www.tissotwatches.com',
  'Traska': 'https://www.traskawatch.com',
  'Tudor': 'https://www.tudorwatch.com',
  'Tutima': 'https://www.tutima.com',
  'Ulysse Nardin': 'https://www.ulysse-nardin.com',
  'Unimatic': 'https://www.unimaticwatches.com',
  'Union Glashütte': 'https://www.union-glashuette.com',
  'Universal Genève': 'https://www.universalgeneve.com',
  'Urwerk': 'https://www.urwerk.com',
  'Vacheron Constantin': 'https://www.vacheron-constantin.com',
  'Venezianico': 'https://www.venezianico.com',
  'Vero': 'https://vero-watch.com',
  'Vostok': 'https://meranom.com',
  'Vratislavia Conceptum': 'https://vratislavia-watches.com',
  'Vulcain': 'https://vulcain.ch',
  'Xicorr': 'https://xicorr.com',
  'Yema': 'https://yema.com',
  'Zelos': 'https://zeloswatches.com',
  'Zenith': 'https://www.zenith-watches.com',
  'Zeppelin': 'https://www.pointtec.de/zeppelin/',
  'Zodiac': 'https://www.zodiacwatches.com'
};

const BRAND_ALIASES = {
  'Union Glashutte': 'Union Glashütte',
  'Universal Geneve': 'Universal Genève',
  'Xiccor': 'Xicorr'
};

function normalizeBrandKey(name) {
  const raw = String(name || '').trim();
  const aliased = BRAND_ALIASES[raw] || raw;
  return aliased
    .replace(/ł/g, 'l').replace(/Ł/g, 'L')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

const BRAND_URLS_NORMALIZED = Object.fromEntries(
  Object.entries(BRAND_URLS).map(([k, v]) => [normalizeBrandKey(k), v])
);

function resolveBrandUrl(brand) {
  if (!brand) return null;
  if (BRAND_URLS[brand]) return BRAND_URLS[brand];
  const aliased = BRAND_ALIASES[brand];
  if (aliased && BRAND_URLS[aliased]) return BRAND_URLS[aliased];
  return BRAND_URLS_NORMALIZED[normalizeBrandKey(brand)] || null;
}

const L2L_OFFSETS = {
  garniturowy: 5.5,
  gada: 7.0,
  field: 7.5,
  pilot: 8.0,
  chronograf: 8.2,
  gmt: 8.0,
  diver: 8.5,
  sportowy: 8.5,
  sport: 8.5
};

const PAGE_SIZE = 48;

let WATCHES = [];
let L2L_ESTIMATED_MAP = {};
let MEDIA_OVERRIDES = {};
let lastQuizResults = null;
let lastQuizMeta = null;
let lastQuizAnswers = null;
let currentSortedList = [];
let visibleCount = PAGE_SIZE;

const QUIZ_STORAGE_KEY = 'dobor_zegarka_saved_quiz_v1';
const THEME_STORAGE_KEY = 'dobor_zegarka_theme_v1';

const el = (id) => document.getElementById(id);

function isFiniteNumber(val) {
  return typeof val === 'number' && Number.isFinite(val);
}

function applyTheme(theme) {
  const isLight = theme === 'light';
  document.documentElement.classList.toggle('light', isLight);
  const btn = el('themeToggleBtn');
  if (btn) {
    btn.setAttribute('aria-pressed', String(isLight));
    btn.textContent = isLight ? '🌙 Przełącz na ciemny' : '☀️ Przełącz na jasny';
    btn.title = isLight
      ? 'Aktywny tryb jasny — kliknij, aby przełączyć na ciemny'
      : 'Aktywny tryb ciemny — kliknij, aby przełączyć na jasny';
  }
}

function initThemeToggle() {
  const saved = localStorage.getItem(THEME_STORAGE_KEY) || 'dark';
  applyTheme(saved);
  el('themeToggleBtn')?.addEventListener('click', () => {
    const next = document.documentElement.classList.contains('light') ? 'dark' : 'light';
    localStorage.setItem(THEME_STORAGE_KEY, next);
    applyTheme(next);
  });
}

function saveQuizState(answers, filtered, meta) {
  try {
    const payload = {
      answers: answers || {},
      meta: meta || {},
      watchIds: (filtered || []).map((w) => w.id),
      savedAt: new Date().toISOString()
    };
    localStorage.setItem(QUIZ_STORAGE_KEY, JSON.stringify(payload));
    updateSavedQuizUI();
  } catch (err) {
    console.warn('Nie udało się zapisać wyników quizu:', err);
  }
}

function loadQuizState() {
  try {
    const raw = localStorage.getItem(QUIZ_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.watchIds)) return null;

    const watchesById = new Map(WATCHES.map((w) => [w.id, w]));
    const restoredWatches = parsed.watchIds
      .map((id) => watchesById.get(id))
      .filter(Boolean);

    if (!restoredWatches.length) return null;
    return { ...parsed, watches: restoredWatches };
  } catch {
    return null;
  }
}

function clearQuizState() {
  localStorage.removeItem(QUIZ_STORAGE_KEY);
  updateSavedQuizUI();
}

function updateSavedQuizUI() {
  const restoreBtn = el('restoreQuizBtn');
  const clearBtn = el('clearSavedQuizBtn');
  const editBtn = el('editQuizBtn');
  if (!restoreBtn) return;

  const saved = loadQuizState();
  if (!saved) {
    restoreBtn.classList.add('hidden');
    clearBtn?.classList.add('hidden');
    editBtn?.classList.add('hidden');
    return;
  }
  // Przycisk edycji pokazujemy zawsze przy zapisanych wynikach; brak
  // zapisanych odpowiedzi obsługuje handler komunikatem, nie martwym klikiem.
  editBtn?.classList.remove('hidden');
  if (editBtn) {
    editBtn.title = saved.answers && Object.keys(saved.answers).length
      ? 'Zmień odpowiedzi quizu'
      : 'Brak zapisanych odpowiedzi — quiz otworzy się od zera';
  }

  const dateLabel = saved.savedAt
    ? new Date(saved.savedAt).toLocaleDateString('pl-PL', {
        day: '2-digit',
        month: '2-digit'
      })
    : '';
  restoreBtn.textContent = `Ostatnie wyniki quizu (${saved.watches.length}${dateLabel ? ` · ${dateLabel}` : ''})`;
  restoreBtn.classList.remove('hidden');
  clearBtn?.classList.remove('hidden');
}

function getWatchPrice(w) {
  const val = w.pricePln ?? w.price;
  return isFiniteNumber(val) ? val : 0;
}

// Klucz sortowania cenowego: cena zakresowa sortuje się po dolnej
// granicy zakresu (decyzja Sebastiana po QA v97), nie po środku
// zakresu zapisanym w pricePln. Bez zakresu: zwykła cena.
function getWatchSortPrice(w) {
  const min = w.priceRange?.min;
  if (isFiniteNumber(min) && min > 0) return min;
  return getWatchPrice(w);
}

function getWatchSortPriceMax(w) {
  const max = w.priceRange?.max;
  if (isFiniteNumber(max) && max > 0) return max;
  return getWatchSortPrice(w);
}

function matchesBudgetFilter(w, budget) {
  if (!budget || budget.id === 'any') return true;
  const price = getWatchPrice(w);
  if (budget.id === 'no-price') return price <= 0;
  if (price <= 0) return false;
  const min = isFiniteNumber(w.priceRange?.min) ? w.priceRange.min : price;
  const max = isFiniteNumber(w.priceRange?.max) ? w.priceRange.max : price;
  return min >= budget.min && max <= budget.max;
}

function matchesPurposeFilter(w, purpose) {
  if (!purpose || purpose === 'any') return true;
  if (purpose === 'unknown') return !w.category;
  if (purpose === 'sportowy') {
    return ['sportowy', 'diver', 'chronograf', 'toolwatch'].includes(w.category);
  }
  return w.category === purpose;
}

function matchesStrapFilter(w, strap) {
  if (!strap || strap === 'any') return true;
  if (strap === 'unknown') return !w.strap;
  if (strap === 'pasek-inny') return w.strap === 'pasek';
  if (strap === 'pasek') return ['pasek', 'skora', 'guma', 'nato'].includes(w.strap);
  return w.strap === strap;
}

function matchesKnownOrUnknownFilter(value, selected) {
  if (!selected || selected === 'any') return true;
  if (selected === 'unknown') return !value;
  return value === selected;
}

function matchesConditionFilter(w, cond) {
  if (!cond || cond === 'any') return true;
  if (cond === 'nowy') return !isVintageWatch(w) && (w.condition || []).includes('nowy');
  if (cond === 'vintage') return isVintageWatch(w);
  return (w.condition || []).includes(cond);
}

function matchesOtherFilters(w, exceptId) {
  const budget = getSelectedBudget();
  if (exceptId !== 'budget' && !matchesBudgetFilter(w, budget)) return false;
  if (exceptId !== 'condition' && !matchesConditionFilter(w, el('condition')?.value || 'any')) return false;
  const brand = el('brand')?.value || 'any';
  if (exceptId !== 'brand' && brand !== 'any' && w.brand !== brand) return false;
  if (exceptId !== 'purpose' && !matchesPurposeFilter(w, el('purpose')?.value || 'any')) return false;
  if (exceptId !== 'movement' && !matchesKnownOrUnknownFilter(w.movement, el('movement')?.value || 'any')) return false;
  if (exceptId !== 'size' && !matchesSizeFilter(w, el('size')?.value || 'any')) return false;
  if (exceptId !== 'color' && !matchesKnownOrUnknownFilter(w.color, el('color')?.value || 'any')) return false;
  if (exceptId !== 'strap' && !matchesStrapFilter(w, el('strap')?.value || 'any')) return false;
  if (exceptId !== 'wr' && !matchesWaterResistanceFilter(w, el('wr')?.value || 'any')) return false;
  if (exceptId !== 'lugToLug' && !matchesLugToLugFilter(w, el('lugToLug')?.value || 'any', Boolean(el('l2lMeasuredOnly')?.checked))) return false;
  if (exceptId !== 'cuff' && el('cuff')?.value === 'tak' && (!isFiniteNumber(w.thicknessMm) || w.thicknessMm > 11)) return false;
  if (exceptId !== 'complications' && !matchesComplicationsFilter(w, getSelectedComplications())) return false;
  if (exceptId !== 'finishStyles' && !matchesFinishStylesFilter(w, getSelectedFinishStyles())) return false;
  if (exceptId !== 'microOnly' && el('microOnly')?.checked && !w.isMicrobrand) return false;
  const searchQuery = normalizeSearchQuery(el('watchSearch')?.value);
  if (!matchesWatchSearch(w, searchQuery)) return false;
  return true;
}

function populateFilterCounts() {
  const counters = {
    budget: (w, value) => matchesBudgetFilter(w, BUDGET_RANGES.find((b) => b.id === value)),
    condition: (w, value) => matchesConditionFilter(w, value),
    purpose: (w, value) => matchesPurposeFilter(w, value),
    movement: (w, value) => matchesKnownOrUnknownFilter(w.movement, value),
    size: (w, value) => matchesSizeFilter(w, value),
    color: (w, value) => matchesKnownOrUnknownFilter(w.color, value),
    wr: (w, value) => matchesWaterResistanceFilter(w, value),
    strap: (w, value) => matchesStrapFilter(w, value),
    lugToLug: (w, value) =>
      matchesLugToLugFilter(w, value, Boolean(el('l2lMeasuredOnly')?.checked)),
  };
  Object.entries(counters).forEach(([id, matcher]) => {
    const select = el(id);
    if (!select?.querySelectorAll) return;
    select.querySelectorAll('option').forEach((option) => {
      const baseLabel = option.dataset?.label || option.textContent.replace(/ \(\d+\)$/, '');
      if (option.dataset) option.dataset.label = baseLabel;
      const count = WATCHES.filter((w) => matcher(w, option.value) && matchesOtherFilters(w, id)).length;
      option.textContent = `${baseLabel} (${count})`;
    });
  });

  // Licznik mikrobrandów: dynamiczny przy bieżących pozostałych filtrach
  // i wyszukiwarce (wcześniej zawsze globalny).
  const microLabel = el('microOnlyLabel');
  if (microLabel) {
    const microCount = WATCHES.filter(
      (w) => w.isMicrobrand && matchesOtherFilters(w, 'microOnly')
    ).length;
    microLabel.textContent = `Tylko mikrobrandy (${microCount})`;
  }

  // Modele, których zakres ceny przekracza granicę kubełków budżetu, nie
  // wpadają do żadnego płatnego przedziału (reguła całego zakresu zostaje);
  // pokazujemy ich liczbę przy bieżących pozostałych filtrach.
  const budgetHint = el('budgetHint');
  if (budgetHint) {
    const paidBuckets = BUDGET_RANGES.filter(
      (b) => b.id !== 'any' && b.id !== 'no-price'
    );
    const straddling = WATCHES.filter((w) => {
      if (getWatchPrice(w) <= 0) return false;
      if (!matchesOtherFilters(w, 'budget')) return false;
      return !paidBuckets.some((b) => matchesBudgetFilter(w, b));
    }).length;
    budgetHint.textContent =
      'Pokazujemy tylko modele, których cały zakres ceny mieści się w wybranym budżecie.' +
      (straddling
        ? ` ${pluralCount(straddling, 'model ma', 'modele mają', 'modeli ma')} zakres ceny przekraczający granicę przedziałów, więc nie pojawia się w żadnym płatnym przedziale.`
        : '');
  }

  if (typeof document.querySelectorAll === 'function') {
    document
      .querySelectorAll('#complications input[type="checkbox"]')
      .forEach((input) => {
        const label = input.closest?.('label')?.querySelector?.('[data-complication-label]');
        if (!label) return;
        const baseLabel =
          label.dataset?.label || label.textContent.replace(/ \(\d+\)$/, '');
        if (label.dataset) label.dataset.label = baseLabel;
        const count = WATCHES.filter(
          (w) =>
            matchesComplicationsFilter(w, [input.value]) &&
            matchesOtherFilters(w, 'complications')
        ).length;
        label.textContent = `${baseLabel} (${count})`;
      });
    document
      .querySelectorAll('#finishStyles input[type="checkbox"]')
      .forEach((input) => {
        const label = input.closest?.('label')?.querySelector?.('[data-finish-style-label]');
        if (!label) return;
        const baseLabel =
          label.dataset?.label || label.textContent.replace(/ \(\d+\)$/, '');
        if (label.dataset) label.dataset.label = baseLabel;
        const count = WATCHES.filter(
          (w) =>
            matchesFinishStylesFilter(w, [input.value]) &&
            matchesOtherFilters(w, 'finishStyles')
        ).length;
        label.textContent = `${baseLabel} (${count})`;
      });
  }
}

function normalizeSearchQuery(value) {
  return String(value || '')
    .replace(/ł/g, 'l').replace(/Ł/g, 'L')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function compactSearchText(value) {
  return normalizeSearchQuery(value).replace(/\s+/g, '');
}

// Punktacja trafności wyszukiwarki: dokładna referencja (niezależnie od
// myślników i spacji) najwyżej, potem początek referencji, potem dopasowanie
// wyrazowe. Krótkie człony (np. „ga”) muszą być całym wyrazem, żeby
// „GA-2100” nie łapało przypadkowych „ga” w innych słowach (np. Ligure).
function searchScoreWatch(watch, query) {
  if (!query) return 0;
  const searchText = normalizeSearchQuery(
    [watch.searchText, watch.brand, watch.model, watch.ref]
      .filter(Boolean)
      .join(' ')
  );
  const tokens = searchText.split(/\s+/).filter(Boolean);
  const compactText = searchText.replace(/\s+/g, '');
  const compactQuery = query.replace(/\s+/g, '');
  const compactRef = compactSearchText(watch.ref || '');
  const compactModel = compactSearchText(watch.model || '');

  if (compactRef && compactRef === compactQuery) return 100;
  if (compactModel && compactModel === compactQuery) return 95;
  if (compactRef && compactQuery.length >= 4 && compactRef.startsWith(compactQuery)) return 90;
  if (compactQuery.length >= 5 && compactText.includes(compactQuery)) return 80;

  const terms = query.split(/\s+/).filter(Boolean);
  const termMatches = (term) => tokens.some((token) => {
    if (token === term) return true;
    if (term.length <= 2) return false;
    if (token.startsWith(term)) return true;
    return term.length >= 4 && token.includes(term);
  });
  if (terms.length && terms.every(termMatches)) {
    const exactTerms = terms.filter((term) => tokens.includes(term)).length;
    return 50 + exactTerms;
  }
  return -1;
}

function matchesWatchSearch(watch, query) {
  if (!query) return true;
  return searchScoreWatch(watch, query) >= 0;
}

function getWatchDiameter(w) {
  const diameter = w?.diameterMm ?? w?.caseDiameterMm;
  return isFiniteNumber(diameter) && diameter > 0 ? diameter : null;
}

function matchesSizeFilter(w, size) {
  if (!size || size === 'any') return true;
  const diameter = getWatchDiameter(w);
  if (diameter === null) return false;
  if (size === 'lt36') return diameter < 36;
  if (size === '36-40') return diameter >= 36 && diameter <= 40;
  if (size === 'gt40') return diameter > 40;
  return true;
}

function matchesWaterResistanceFilter(w, rangeKey) {
  if (!rangeKey || rangeKey === 'any') return true;
  const waterResistance = w?.waterResistanceM;
  if (!isFiniteNumber(waterResistance)) return false;
  switch (rangeKey) {
    case 'lt30':
      return waterResistance < 30;
    case '30-49':
      return waterResistance >= 30 && waterResistance < 50;
    case '50-99':
      return waterResistance >= 50 && waterResistance < 100;
    case '100-199':
      return waterResistance >= 100 && waterResistance < 200;
    case '200-299':
      return waterResistance >= 200 && waterResistance < 300;
    case '300+':
      return waterResistance >= 300;
    default:
      return true;
  }
}

function estimateLugToLugMm(w) {
  const rawDiam = isFiniteNumber(w?.diameterMm) ? w.diameterMm : w?.caseDiameterMm;
  if (!isFiniteNumber(rawDiam)) return null;
  const cat = String(w?.category || '').toLowerCase();
  const offset = L2L_OFFSETS[cat] ?? 7.5;
  return Math.round((rawDiam + offset) * 10) / 10;
}

function resolveLugToLug(w) {
  const override = MEDIA_OVERRIDES?.[w?.id];
  if (isFiniteNumber(override?.lugToLugMm)) {
    return { value: override.lugToLugMm, source: 'measured' };
  }
  if (isFiniteNumber(w?.lugToLugMm)) {
    return { value: w.lugToLugMm, source: 'measured' };
  }
  if (isFiniteNumber(w?.lugToLugEstimatedMm)) {
    return { value: w.lugToLugEstimatedMm, source: 'estimated' };
  }
  const fromMap = L2L_ESTIMATED_MAP?.[w?.id];
  if (isFiniteNumber(fromMap)) {
    return { value: fromMap, source: 'estimated' };
  }
  const est = estimateLugToLugMm(w);
  if (isFiniteNumber(est)) {
    return { value: est, source: 'estimated' };
  }
  return { value: null, source: 'none' };
}

function matchesLugToLugRange(value, rangeKey) {
  if (!rangeKey || rangeKey === 'any') return true;
  if (!isFiniteNumber(value)) return false;

  switch (rangeKey) {
    case 'lt46':
      return value <= 46;
    case '46-48':
      return value > 46 && value <= 48;
    case '48-50':
      return value > 48 && value <= 50;
    case 'gt50':
      return value > 50;
    default:
      return true;
  }
}

function matchesLugToLugFilter(w, rangeKey, requireMeasuredOnly = false) {
  if (!rangeKey || rangeKey === 'any') return true;
  const info = resolveLugToLug(w);
  if (info.source === 'none') return false;
  if (requireMeasuredOnly && info.source !== 'measured') return false;
  return matchesLugToLugRange(info.value, rangeKey);
}

function formatSizeLabel(w) {
  const diameter = getWatchDiameter(w);
  if (diameter === null) return 'Brak rozmiaru koperty';
  return w.thicknessMm ? `${diameter} mm / ${w.thicknessMm} mm` : `${diameter} mm`;
}

function formatLugToLugBadge(w) {
  const info = resolveLugToLug(w);
  if (info.source === 'none' || !isFiniteNumber(info.value)) return '';
  if (info.source === 'measured') {
    return `<span class="px-2 py-0.5 rounded bg-slate-800 text-slate-300">L2L ${info.value} mm</span>`;
  }
  return `<span class="px-2 py-0.5 rounded bg-amber-950/60 text-amber-300 border border-amber-700/40" title="Szacunek ze średnicy i kategorii">L2L ~${info.value} mm (szac.)</span>`;
}

function formatPrice(val) {
  return new Intl.NumberFormat('pl-PL', { useGrouping: 'always' }).format(val) + ' zł';
}

// Polska odmiana liczebników: 1 marka/model/oferta, 2-4 marki/modele/oferty
// (poza 12-14), 5+ marek/modeli/ofert; 22-24 znów forma „few”.
function polishPlural(count, one, few, many) {
  const n = Math.abs(Number(count));
  if (n === 1) return one;
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function pluralCount(count, one, few, many) {
  return `${count} ${polishPlural(count, one, few, many)}`;
}

function formatUpdatedAt(value) {
  if (!value) return null;
  const full = String(value).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (full) return `${full[3]}.${full[2]}.${full[1]}`;
  const monthOnly = String(value).match(/^(\d{4})-(\d{2})$/);
  if (monthOnly) return `${monthOnly[2]}.${monthOnly[1]}`;
  return null;
}

// --- Świeżość cen i promocje ---
// Migawka do 30 dni jest świeża i opisywana jak dotąd. Starsza cena to
// „ostatnia znana cena ofertowa” (MSRP nigdy nie jest ofertowa), a po
// 90 dniach cena w modalu jest dodatkowo przygaszona. Brak daty albo
// sama data miesięczna (YYYY-MM) nigdy nie udaje świeżej migawki
// dziennej: dla YYYY-MM nie liczymy wieku w dniach.
const PRICE_FRESH_DAYS = 30;
const PRICE_STALE_DAYS = 90;
const PROMO_MIN_DISCOUNT_PCT = 15;
const PROMO_MIN_DISCOUNT_PLN = 100;
const PROMO_MAX_AGE_DAYS = 30;
const PROMO_MEDIAN_MIN_DISCOUNT_PCT = 20;
const PROMO_MEDIAN_MIN_OTHER_OFFERS = 3;

function parsePriceDate(value) {
  if (!value) return null;
  const text = String(value).trim();
  const full = text.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/);
  if (full) {
    const year = Number(full[1]);
    const month = Number(full[2]);
    const day = Number(full[3]);
    const date = new Date(Date.UTC(year, month - 1, day));
    if (
      date.getUTCFullYear() !== year
      || date.getUTCMonth() !== month - 1
      || date.getUTCDate() !== day
    ) return null;
    return { date, precision: 'day', year, month, day };
  }
  const monthOnly = text.match(/^(\d{4})-(\d{2})$/);
  if (monthOnly) {
    const year = Number(monthOnly[1]);
    const month = Number(monthOnly[2]);
    if (month < 1 || month > 12) return null;
    return {
      date: new Date(Date.UTC(year, month - 1, 1)),
      precision: 'month',
      year,
      month,
      day: null,
    };
  }
  return null;
}

function priceAgeDays(value, now = new Date()) {
  const parsed = parsePriceDate(value);
  if (!parsed || parsed.precision !== 'day') return null;
  const nowDate = now instanceof Date ? now : new Date(now);
  if (Number.isNaN(nowDate.getTime())) return null;
  const todayUtc = Date.UTC(nowDate.getFullYear(), nowDate.getMonth(), nowDate.getDate());
  return Math.round((todayUtc - parsed.date.getTime()) / 86400000);
}

function freshnessTier(value, now = new Date()) {
  const age = priceAgeDays(value, now);
  if (age === null) return 'unknown';
  if (age <= PRICE_FRESH_DAYS) return 'fresh';
  if (age <= PRICE_STALE_DAYS) return 'stale';
  return 'very-stale';
}

function isStalePriceDate(value, now = new Date()) {
  const age = priceAgeDays(value, now);
  return age !== null && age > PRICE_FRESH_DAYS;
}

function priceAgeNote(value, now = new Date()) {
  const age = priceAgeDays(value, now);
  return age !== null && age > PRICE_FRESH_DAYS
    ? `sprawdzono ${age} dni temu`
    : '';
}

function medianOfAmounts(amounts) {
  const sorted = [...amounts].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2;
}

// Promocja dotyczy wyłącznie nowego egzemplarza: świeża migawka
// (do 30 dni) ze znanym źródłem i URL, co najmniej 15% i 100 zł poniżej
// MSRP tej samej referencji albo co najmniej 20% poniżej mediany
// pozostałych co najmniej 3 świeżych ofert. Nigdy używany, vintage,
// mediana używanych ani cena legacy bez daty.
function promoInfo(w, condition = 'nowy', now = new Date()) {
  if (!w || condition !== 'nowy' || isVintageWatch(w)) return null;
  const sources = w.priceEstimate?.sources || [];
  const msrpAmounts = sources
    .filter((src) => src.priceType === 'msrp' && src.condition !== 'uzywany'
      && isFiniteNumber(src.amount) && src.amount > 0)
    .map((src) => src.amount);
  const msrpPln = msrpAmounts.length ? Math.min(...msrpAmounts) : null;

  const candidates = [];
  const addCandidate = (candidate) => {
    const age = priceAgeDays(candidate.checkedAt, now);
    if (
      isFiniteNumber(candidate.amount) && candidate.amount > 0
      && candidate.source && candidate.url
      && age !== null && age >= 0 && age <= PROMO_MAX_AGE_DAYS
    ) candidates.push(candidate);
  };
  for (const src of sources) {
    if (src.condition === 'nowy' && ['retail', 'dealer'].includes(src.priceType)) {
      addCandidate({
        amount: src.amount,
        source: src.source,
        url: src.url,
        checkedAt: src.checkedAt,
        priceType: src.priceType,
      });
    }
  }
  const lowest = w.lowestNew;
  if (lowest?.status === 'found' && lowest.lowest) {
    addCandidate({
      amount: lowest.lowest.pricePln,
      source: lowest.lowest.shop,
      url: lowest.lowest.url,
      checkedAt: lowest.checkedAt,
      priceType: 'lowestNew',
    });
  }

  let best = null;
  const consider = (candidate, basis, referencePln) => {
    const discountPln = referencePln - candidate.amount;
    const discountPct = (discountPln / referencePln) * 100;
    const qualifies = basis === 'msrp'
      ? discountPct >= PROMO_MIN_DISCOUNT_PCT && discountPln >= PROMO_MIN_DISCOUNT_PLN
      : discountPct >= PROMO_MEDIAN_MIN_DISCOUNT_PCT;
    if (!qualifies) return;
    if (
      !best
      || discountPct > best.discountPctExact
      || (discountPct === best.discountPctExact && basis === 'msrp' && best.basis !== 'msrp')
    ) {
      const rounded = Math.round(discountPct);
      const date = formatUpdatedAt(candidate.checkedAt);
      best = {
        basis,
        discountPct: rounded,
        discountPctExact: discountPct,
        discountPln,
        referencePln,
        amountPln: candidate.amount,
        source: candidate.source,
        url: candidate.url,
        checkedAt: candidate.checkedAt,
        priceType: candidate.priceType,
        label: basis === 'msrp'
          ? `promocja · −${rounded}% względem MSRP · ${candidate.source}, ${date}`
          : `promocja · −${rounded}% względem mediany ofert · ${candidate.source}, ${date}`,
      };
    }
  };

  candidates.forEach((candidate, index) => {
    if (msrpPln) consider(candidate, 'msrp', msrpPln);
    const others = candidates
      .filter((_, otherIndex) => otherIndex !== index)
      .map((other) => other.amount);
    if (others.length >= PROMO_MEDIAN_MIN_OTHER_OFFERS) {
      consider(candidate, 'median', medianOfAmounts(others));
    }
  });
  return best;
}

function formatPriceSummary(w) {
  const price = getWatchPrice(w);
  const min = w.priceRange?.min;
  const max = w.priceRange?.max;

  if (typeof min === 'number' && typeof max === 'number' && min > 0 && max > 0) {
    return min === max ? formatPrice(min) : `${new Intl.NumberFormat('pl-PL', { useGrouping: 'always' }).format(min)}–${formatPrice(max)}`;
  }
  return price > 0 ? formatPrice(price) : 'cena nie została podana';
}

const VAT_STATUS_LABELS = {
  included: 'z VAT',
  excluded: 'bez VAT',
  import_taxes_separate: 'podatki importowe osobno',
};

function vatStatusLabel(sources) {
  const statuses = [...new Set((sources || []).map((src) => src.vatStatus).filter(Boolean))];
  return statuses.length === 1 ? (VAT_STATUS_LABELS[statuses[0]] || '') : '';
}

function formatPriceMeta(w, now = new Date()) {
  if (getWatchPrice(w) <= 0) return '';
  const dateValue = w.priceEstimate?.checkedAt || w.priceUpdatedAt;
  const updated = formatUpdatedAt(dateValue);
  const stale = isStalePriceDate(dateValue, now);
  const parts = [];
  if (updated && stale) {
    // Starsza niż 30 dni migawka nie jest już bieżącą ofertą; MSRP
    // nazywamy ceną katalogową, nigdy ofertową.
    parts.push(w.priceType === 'msrp'
      ? `cena katalogowa (MSRP) z ${updated}`
      : `ostatnia znana cena ofertowa z ${updated}`);
  } else {
    parts.push(PRICE_TYPE_LABELS[w.priceType] || 'cena orientacyjna, źródło nieoznaczone');
  }
  const offerCount = w.priceEstimate?.offerCount;
  if (offerCount > 1) parts.push(pluralCount(offerCount, 'oferta', 'oferty', 'ofert'));
  if (updated && !stale) parts.push(`sprawdzono ${updated}`);
  else if (!updated) parts.push('brak daty migawki');
  const converted = (w.priceEstimate?.sources || []).find((src) => src.originalCurrency && src.originalCurrency !== 'PLN');
  if (converted) {
    const original = new Intl.NumberFormat('pl-PL').format(converted.originalAmount);
    const rateDate = formatUpdatedAt(converted.rateDate);
    parts.push(`${original} ${converted.originalCurrency} · kurs NBP${rateDate ? ` z ${rateDate}` : ''}`);
  }
  const vatLabel = vatStatusLabel(w.priceEstimate?.sources);
  if (vatLabel) parts.push(vatLabel);
  return parts.join(' · ');
}

function ensureDetailPriceMetaElement() {
  const priceEl = el('detailPrice');
  if (!priceEl) return null;

  let metaEl = el('detailPriceMeta');
  if (!metaEl) {
    metaEl = document.createElement('p');
    metaEl.id = 'detailPriceMeta';
    metaEl.className = 'text-xs text-slate-400 mt-0.5 break-words';
    priceEl.insertAdjacentElement('afterend', metaEl);
  }
  return metaEl;
}

function renderDetailPlaceholder() {
  // Zostawiamy ten kontener w DOM jako przyszłe miejsce na zdjęcia
  // użytkowników, ale na razie nie pokazujemy pustego okna w modalu.
  const wrap = el('detailImageWrap');
  if (wrap) wrap.classList.add('hidden');
}

function getSelectedBudget() {
  return BUDGET_RANGES.find((b) => b.id === el('budget').value) || BUDGET_RANGES[0];
}


// --- Stan nowy/używany w modalu szczegółów ---
// Cena należy do stanu jej źródła; ceny nie przepisujemy między stanami.
function isVintageWatch(w) {
  return Boolean(w?.isVintage) || (w?.condition || []).includes('vintage');
}

function getAvailableDetailConditions(w) {
  if (isVintageWatch(w)) return ['uzywany'];
  const available = ['nowy', 'uzywany'].filter((c) => (w.condition || []).includes(c));
  return available.length ? available : ['nowy', 'uzywany'];
}

// Vintage i modele tylko używane nie mają oficjalnego sklepu producenta:
// przycisk producenta pokazujemy wyłącznie dla stanu „nowy” modelu,
// który faktycznie występuje jako nowy.
function shouldShowOfficialLink(w, condition) {
  return condition === 'nowy'
    && !isVintageWatch(w)
    && getAvailableDetailConditions(w).includes('nowy');
}

function getPriceConditions(w) {
  if (getWatchPrice(w) <= 0) return [];
  const fromSources = [...new Set((w.priceEstimate?.sources || [])
    .map((src) => src.condition)
    .filter((c) => c === 'nowy' || c === 'uzywany'))];
  if (fromSources.length) return fromSources;
  // Bez oznaczonego źródła typ ceny rozstrzyga stan: katalogowa/ofertowa
  // sklepów dotyczy nowego, rynkowa rynku wtórnego dotyczy używanego.
  if (['msrp', 'retail', 'dealer', 'street'].includes(w.priceType)) return ['nowy'];
  if (['market', 'secondary'].includes(w.priceType)) return ['uzywany'];
  return [];
}

function hasPriceForCondition(w, condition) {
  return getPriceConditions(w).includes(condition);
}

function getDefaultDetailCondition(w, conditionFilter) {
  const available = getAvailableDetailConditions(w);
  if (available.length === 1) return available[0];
  if (conditionFilter === 'vintage') return 'uzywany';
  if (available.includes(conditionFilter)) return conditionFilter;
  const priced = getPriceConditions(w).find((c) => available.includes(c));
  return priced || 'nowy';
}

function formatPriceSummaryForCondition(w, condition) {
  if (condition === 'uzywany' && w.usedMedian?.status === 'median' && isFiniteNumber(w.usedMedian.medianPln)) {
    return formatPrice(w.usedMedian.medianPln);
  }
  if (!hasPriceForCondition(w, condition)) return 'cena nie została podana';
  const amounts = (w.priceEstimate?.sources || [])
    .filter((src) => src.condition === condition && isFiniteNumber(src.amount) && src.amount > 0)
    .map((src) => src.amount);
  if (amounts.length) {
    const min = Math.min(...amounts);
    const max = Math.max(...amounts);
    return min === max ? formatPrice(min)
      : `${new Intl.NumberFormat('pl-PL', { useGrouping: 'always' }).format(min)}–${formatPrice(max)}`;
  }
  return formatPriceSummary(w);
}

function formatPriceMetaForCondition(w, condition, now = new Date()) {
  if (condition === 'uzywany' && w.usedMedian) {
    const m = w.usedMedian;
    const date = formatUpdatedAt(m.checkedAt);
    const stale = isStalePriceDate(m.checkedAt, now);
    const ageNote = priceAgeNote(m.checkedAt, now);
    if (m.status === 'median') {
      const range = isFiniteNumber(m.q1Pln) && isFiniteNumber(m.q3Pln)
        ? ` · typowy zakres ${formatPrice(m.q1Pln)}–${formatPrice(m.q3Pln)}` : '';
      const heading = stale
        ? 'Ostatnia znana mediana cen ofertowych używanych'
        : 'Mediana cen ofertowych używanych';
      const datePart = date ? ` z ${date}` : ' · brak daty migawki';
      return `${heading}${datePart} · ${pluralCount(m.offerCount, 'oferta', 'oferty', 'ofert')} · ${(m.sources || []).join('/')}${range}`;
    }
    if (m.status === 'too_few') {
      const base = date
        ? `Za mało ofert do mediany (${m.offerCount} z ${date})`
        : `Za mało ofert do mediany (${m.offerCount} · brak daty migawki)`;
      return ageNote ? `${base} · ${ageNote}` : base;
    }
    if (m.status === 'none') {
      const base = date
        ? `Brak ofert używanych z ${date}`
        : 'Brak ofert używanych · brak daty migawki';
      return ageNote ? `${base} · ${ageNote}` : base;
    }
  }
  if (!hasPriceForCondition(w, condition)) {
    // Model spoza pilota mediany: uczciwie mówimy, że mediany jeszcze
    // nie sprawdzono, zamiast samego „cena nie została podana”.
    return condition === 'uzywany' ? 'Mediana ofert używanych: jeszcze nie sprawdzono' : '';
  }
  const sources = (w.priceEstimate?.sources || []).filter((src) => src.condition === condition);
  if (!sources.length) {
    // Cena bez migawki zrodlowej: jawnie mowimy, czego brakuje, zamiast
    // udawac zweryfikowane zrodlo i date (zwlaszcza przy MSRP).
    const base = formatPriceMeta(w, now);
    if (!base) return base;
    return base.includes('brak daty migawki')
      ? base.replace('brak daty migawki', 'brak źródła i daty migawki')
      : `${base} · brak źródła migawki`;
  }
  const dateValue = sources[0].checkedAt || w.priceEstimate?.checkedAt || w.priceUpdatedAt;
  const updated = formatUpdatedAt(dateValue);
  const stale = isStalePriceDate(dateValue, now);
  const parts = [];
  if (updated && stale) {
    const isMsrp = sources.every((src) => src.priceType === 'msrp');
    parts.push(isMsrp
      ? `cena katalogowa (MSRP) z ${updated}`
      : `ostatnia znana cena ofertowa z ${updated}`);
  } else {
    parts.push(PRICE_TYPE_LABELS[sources[0].priceType] || PRICE_TYPE_LABELS[w.priceType] || 'cena orientacyjna, źródło nieoznaczone');
  }
  if (sources.length > 1) parts.push(pluralCount(sources.length, 'oferta', 'oferty', 'ofert'));
  const sourceNames = [...new Set(sources.map((src) => src.source).filter(Boolean))];
  if (sourceNames.length) parts.push(`źródło: ${sourceNames.join(', ')}`);
  else parts.push('brak nazwy źródła migawki');
  if (updated && !stale) parts.push(`migawka z ${updated}`);
  else if (!updated) parts.push('brak daty migawki');
  const originals = sources.filter(
    (src) => src.originalCurrency && isFiniteNumber(src.originalAmount)
  );
  if (originals.length) {
    const shown = [...new Set(originals.map(
      (src) => `${new Intl.NumberFormat('pl-PL').format(src.originalAmount)} ${src.originalCurrency}`
    ))];
    parts.push(shown.join(' / '));
    const converted = originals.find((src) => src.originalCurrency !== 'PLN');
    if (converted) {
      const rateDate = formatUpdatedAt(converted.rateDate);
      parts.push(`kurs NBP${rateDate ? ` z ${rateDate}` : ''}`);
    }
  }
  const vatLabel = vatStatusLabel(sources);
  if (vatLabel) parts.push(vatLabel);
  if (condition === 'uzywany' && !w.usedMedian) {
    parts.push('mediana ofert używanych: jeszcze nie sprawdzono');
  }
  return parts.join(' · ');
}

function buildLowestNewHtml(w, condition, now = new Date()) {
  if (condition !== 'nowy' || !w.lowestNew) return '';
  const n = w.lowestNew;
  const date = formatUpdatedAt(n.checkedAt);
  const stale = isStalePriceDate(n.checkedAt, now);
  const ageNote = priceAgeNote(n.checkedAt, now);
  if (n.status === 'found' && n.lowest?.url && isFiniteNumber(n.lowest.pricePln)) {
    const heading = stale
      ? `Ostatnia znana najniższa cena z ${date}`
      : date
        ? `Najniższa znaleziona cena z ${date}`
        : 'Najniższa znaleziona cena · brak daty migawki';
    const label = `${heading} · ${n.lowest.shop} · ${formatPrice(n.lowest.pricePln)} ↗`;
    return `<a href="${escapeHtml(n.lowest.url)}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center min-h-[44px] w-full text-center bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold py-2.5 px-4 rounded-xl transition">${escapeHtml(label)}</a>`;
  }
  if (n.status === 'none') {
    const base = date
      ? `Brak ofert nowych w sprawdzonych polskich sklepach z ${date}`
      : 'Brak ofert nowych w sprawdzonych polskich sklepach · brak daty migawki';
    return `<p class="text-xs text-slate-400">${escapeHtml(ageNote ? `${base} · ${ageNote}` : base)}</p>`;
  }
  return '';
}

let detailWatch = null;
let detailCondition = 'nowy';

function renderDetailCondition(condition) {
  if (!detailWatch) return;
  const w = detailWatch;
  const available = getAvailableDetailConditions(w);
  detailCondition = available.includes(condition) ? condition : available[0];

  const slider = el('detailConditionSlider');
  if (slider) {
    slider.dataset.state = detailCondition;
    slider.setAttribute('data-state', detailCondition);
  }
  const buttons = { nowy: el('detailCondNowy'), uzywany: el('detailCondUzywany') };
  for (const [state, btn] of Object.entries(buttons)) {
    if (!btn) continue;
    btn.disabled = !available.includes(state);
    btn.setAttribute('aria-checked', String(state === detailCondition));
    btn.setAttribute('aria-disabled', String(!available.includes(state)));
  }
  const note = el('detailConditionNote');
  if (note) {
    note.textContent = available.length === 1
      ? (available[0] === 'uzywany'
        ? (isVintageWatch(w) ? 'Model vintage — dostępny tylko jako używany.' : 'Ten model jest dostępny tylko jako używany.')
        : 'Ten model jest dostępny tylko jako nowy.')
      : '';
  }

  const detailPriceEl = el('detailPrice');
  const now = new Date();
  const isMedianPrice = detailCondition === 'uzywany' && w.usedMedian?.status === 'median'
    && isFiniteNumber(w.usedMedian.medianPln);
  const priceHeadingEl = el('detailPriceHeading');
  if (priceHeadingEl) {
    // Mediana to wartość orientacyjna z ofert, nie cena zakupu:
    // osobny nagłówek nad kwotą, żeby nie wyglądała jak zwykła cena.
    priceHeadingEl.textContent = isMedianPrice
      ? (isStalePriceDate(w.usedMedian.checkedAt, now)
        ? 'Ostatnia znana mediana cen ofertowych używanych (orientacyjna)'
        : 'Mediana cen ofertowych używanych (orientacyjna)')
      : '';
    priceHeadingEl.classList.toggle('hidden', !isMedianPrice);
  }
  detailPriceEl.textContent = formatPriceSummaryForCondition(w, detailCondition);
  // Migawka starsza niż 90 dni: cena przygaszona, bo to już tylko
  // ostatnia znana wartość, nie bieżąca oferta.
  const conditionDates = (w.priceEstimate?.sources || [])
    .filter((src) => src.condition === detailCondition && src.checkedAt)
    .map((src) => src.checkedAt)
    .sort();
  const priceDateValue = isMedianPrice
    ? w.usedMedian.checkedAt
    : conditionDates[conditionDates.length - 1]
      || w.priceEstimate?.checkedAt || w.priceUpdatedAt;
  const veryStale = freshnessTier(priceDateValue, now) === 'very-stale';
  detailPriceEl.className = (isMedianPrice
    ? 'text-base font-semibold text-slate-100 mt-1'
    : hasPriceForCondition(w, detailCondition)
      ? 'text-base font-semibold text-emerald-400 mt-2'
      : 'text-sm font-normal text-slate-400 mt-2')
    + (veryStale ? ' opacity-60' : '');
  const metaEl = ensureDetailPriceMetaElement();
  if (metaEl) {
    const source = (w.priceEstimate?.sources || []).find((src) => src.condition === detailCondition && src.url);
    metaEl.innerHTML = escapeHtml(formatPriceMetaForCondition(w, detailCondition, now)) + (source
      ? ` · <a class="text-indigo-400 hover:text-indigo-300 underline" href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">źródło ceny</a>`
      : '');
  }
  const promoEl = el('detailPromoBadge');
  if (promoEl) {
    const promo = promoInfo(w, detailCondition, now);
    promoEl.innerHTML = promo
      ? `<span class="inline-block px-2 py-0.5 rounded bg-emerald-600 text-white text-xs font-semibold">promocja −${promo.discountPct}%</span> `
        + `<span class="text-xs text-emerald-300">${escapeHtml(promo.label)}</span>`
      : '';
    promoEl.classList.toggle('hidden', !promo);
  }

  const officialBtn = el('detailOfficialLink');
  if (officialBtn) {
    const showOfficial = shouldShowOfficialLink(w, detailCondition);
    officialBtn.classList.toggle('hidden', !showOfficial);
    // Jawny display:none, niezależnie od kolejności klas flex/hidden
    // w generowanym CSS Tailwinda.
    officialBtn.style.display = showOfficial ? '' : 'none';
    officialBtn.setAttribute('aria-hidden', String(!showOfficial));
    if (officialBtn.parentElement) {
      officialBtn.parentElement.classList.toggle('hidden', !showOfficial);
      officialBtn.parentElement.style.display = showOfficial ? '' : 'none';
    }
  }

  const lowestEl = el('detailLowestNew');
  if (lowestEl) lowestEl.innerHTML = buildLowestNewHtml(w, detailCondition);
  el('detailOfferLinks').innerHTML = buildOfferLinks(w, detailCondition)
    .map(
      (l) =>
        `<a href="${l.url}" target="_blank" rel="noopener"
            class="inline-flex items-center justify-center min-h-[44px] text-xs text-center px-3 py-2 rounded-lg bg-slate-800 hover:bg-indigo-600 transition font-medium">
          ${l.label} ↗
        </a>`
    )
    .join('');
}

function initDetailConditionSlider() {
  const slider = el('detailConditionSlider');
  if (!slider || slider.dataset.ready) return;
  slider.dataset.ready = '1';
  let suppressClickUntil = 0;
  const pick = (condition) => renderDetailCondition(condition);
  const pickByTap = (condition) => {
    if (Date.now() < suppressClickUntil) return;
    pick(condition);
  };
  el('detailCondNowy')?.addEventListener('click', () => pickByTap('nowy'));
  el('detailCondUzywany')?.addEventListener('click', () => pickByTap('uzywany'));
  slider.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight') pick('uzywany');
    if (e.key === 'ArrowLeft') pick('nowy');
  });

  let dragStartX = null;
  slider.addEventListener('pointerdown', (e) => { dragStartX = e.clientX; });
  slider.addEventListener('pointerup', (e) => {
    if (dragStartX === null) return;
    const dx = e.clientX - dragStartX;
    dragStartX = null;
    if (Math.abs(dx) < 24) return;
    suppressClickUntil = Date.now() + 350;
    pick(dx > 0 ? 'uzywany' : 'nowy');
  });
  slider.addEventListener('pointercancel', () => { dragStartX = null; });
}

function buildOfferLinks(w, conditionFilter) {
  const q = encodeURIComponent(`${w.brand} ${w.model}`);
  const isUsed = conditionFilter === 'uzywany' || conditionFilter === 'vintage' || isVintageWatch(w);

  if (isUsed) {
    return [
      { label: 'Chrono24', url: `https://www.chrono24.pl/search/index.htm?query=${q}&dosearch=true&searchexplain=1` },
      { label: 'eBay', url: `https://www.ebay.com/sch/i.html?_nkw=${q}` },
      { label: 'OLX', url: `https://www.olx.pl/oferty/q-${q}/` }
    ];
  }

  return [
    { label: 'Ceneo', url: `https://www.ceneo.pl/;szukaj-${q}` },
    { label: 'Allegro', url: `https://allegro.pl/listing?string=${q}` },
    { label: 'Chrono24', url: `https://www.chrono24.pl/search/index.htm?query=${q}&dosearch=true&searchexplain=1` },
    { label: 'Zegarownia', url: `https://zegarownia.pl/catalogsearch/result/?q=${q}` },
    { label: 'W.KRUK', url: `https://wkruk.pl/search?q=${q}` },
    { label: 'Apart', url: `https://www.apart.pl/zegarki/szukaj?q=${q}` }
  ];
}

function getOfficialUrl(w) {
  if (w.officialUrl) return w.officialUrl;
  const brandUrl = resolveBrandUrl(w.brand);
  if (brandUrl) return brandUrl;
  const q = encodeURIComponent(`${w.brand} ${w.model} watch`);
  return `https://www.google.com/search?q=${q}`;
}

function populateBudgets() {
  el('budget').innerHTML = BUDGET_RANGES
    .map((b) => `<option value="${b.id}">${b.label}</option>`)
    .join('');
}

function updateBrandDropdown() {
  const prevBrand = el('brand').value;
  const eligible = WATCHES.filter((w) => matchesOtherFilters(w, 'brand'));

  const counts = {};
  eligible.forEach((w) => {
    counts[w.brand] = (counts[w.brand] || 0) + 1;
  });

  const brands = Object.keys(counts).sort((a, b) => a.localeCompare(b, 'pl'));
  el('brand').innerHTML =
    `<option value="any">Dowolna (${pluralCount(brands.length, 'marka', 'marki', 'marek')})</option>` +
    brands.map((b) => `<option value="${b}">${b} (${counts[b]})</option>`).join('');

  el('brand').value = counts[prevBrand] ? prevBrand : 'any';
  el('brandHint').textContent = `Dostępne ${polishPlural(brands.length, 'marka', 'marki', 'marek')} przy bieżących filtrach: ${brands.length}`;
}

function compareWatchName(a, b) {
  return `${a.brand || ''} ${a.model || ''}`.localeCompare(
    `${b.brand || ''} ${b.model || ''}`,
    'pl',
    { sensitivity: 'base' }
  );
}

function sortWatches(list, mode = el('sortBy')?.value || 'default') {
  const copy = [...list];
  switch (mode) {
    case 'price-asc':
    case 'price-desc': {
      // Modele bez ceny zawsze na końcu, w obu kierunkach; remisy
      // i grupa bez ceny porządkowane stabilnie po marce i modelu.
      // Cena zakresowa: klucz to dolna granica zakresu, przy remisie
      // dolnych granic decyduje górna granica.
      const direction = mode === 'price-asc' ? 1 : -1;
      return copy.sort((a, b) => {
        const priceA = getWatchSortPrice(a);
        const priceB = getWatchSortPrice(b);
        const hasA = priceA > 0;
        const hasB = priceB > 0;
        if (hasA !== hasB) return hasA ? -1 : 1;
        if (hasA && priceA !== priceB) return direction * (priceA - priceB);
        if (hasA) {
          const maxA = getWatchSortPriceMax(a);
          const maxB = getWatchSortPriceMax(b);
          if (maxA !== maxB) return direction * (maxA - maxB);
        }
        return compareWatchName(a, b);
      });
    }
    case 'diameter-asc':
    case 'diameter-desc': {
      // Modele bez średnicy zawsze na końcu, w obu kierunkach.
      const direction = mode === 'diameter-asc' ? 1 : -1;
      return copy.sort((a, b) => {
        const diameterA = getWatchDiameter(a);
        const diameterB = getWatchDiameter(b);
        const hasA = diameterA !== null;
        const hasB = diameterB !== null;
        if (hasA !== hasB) return hasA ? -1 : 1;
        if (hasA && diameterA !== diameterB) return direction * (diameterA - diameterB);
        return compareWatchName(a, b);
      });
    }
    case 'name-asc':
      return copy.sort(compareWatchName);
    case 'name-desc':
      return copy.sort((a, b) => compareWatchName(b, a));
    default:
      // Domyślnie zachowujemy kolejność wejściową: kolejność katalogu
      // przy filtrach i kolejność wyników quizu po quizie.
      return copy;
  }
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  })[char]);
}

function getPlaceholderTheme(watch) {
  const category = String(watch?.category || '').toLowerCase();
  return PLACEHOLDER_CATEGORY_LABELS[category] ? category : 'neutral';
}

function renderWatchPlaceholder(watch) {
  const brand = escapeHtml(watch.brand);
  const model = escapeHtml(watch.model);
  const reference = escapeHtml(watch.ref || 'Brak referencji');
  const accessibleName = `${brand} ${model}, referencja ${reference}`;
  const theme = getPlaceholderTheme(watch);
  const kickerParts = [
    PLACEHOLDER_CATEGORY_LABELS[watch.category],
    MOVEMENT_LABELS[watch.movement]
  ].filter(Boolean);
  const kicker = kickerParts.length
    ? `<span class="watch-placeholder-kicker">${escapeHtml(kickerParts.join(' · '))}</span>`
    : '';
  const movementBadge = { automatyczny: 'AUTO', mechaniczny: 'MANUAL', kwarc: 'QUARTZ', kwarc_solarny: 'SOLAR', smartwatch: 'SMART' }[watch.movement] || '';
  const note = kickerParts.length
    ? ''
    : '<span class="watch-placeholder-note">Zdjęcia modelu w Google Grafika</span>';

  return `
    <div class="watch-card-media" style="aspect-ratio: 16 / 10">
      <div class="watch-card-placeholder placeholder-theme-${theme} placeholder-movement-${watch.movement || 'unknown'}" role="img" aria-label="${accessibleName}">
        ${kicker}
        <svg class="watch-placeholder-clock" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
          <circle cx="32" cy="32" r="27"></circle>
          <line class="clock-hand-accent" x1="32" y1="32" x2="21" y2="26"></line>
          <line x1="32" y1="32" x2="40" y2="17"></line>
          <circle class="clock-center" cx="32" cy="32" r="2.5"></circle>
        </svg>
        ${movementBadge ? `<span class="watch-placeholder-badge">${movementBadge}</span>` : ''}
        <span class="watch-placeholder-brand">${brand}</span>
        <span class="watch-placeholder-model">${model}</span>
        <span class="watch-placeholder-ref">Ref. ${reference}</span>
        ${note}
      </div>
    </div>`;
}

// Opis na karcie jest świadomie skracany CSS-em do 3 linii z wielokropkiem
// (.watch-card-desc / line-clamp-3); pełny opis bez ucinania pokazuje modal.
function renderWatchCards(list, options = {}) {
  return list
    .map((w) => {
      const sizeLabel = formatSizeLabel(w);
      const l2lBadge = formatLugToLugBadge(w);

      return `
        <article onclick="openDetails('${w.id}')" class="cursor-pointer bg-slate-900 border border-slate-800 hover:border-indigo-500/70 rounded-2xl p-4 flex flex-col justify-between gap-3 transition">
          ${renderWatchPlaceholder(w)}
          <div>
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <p class="text-xs uppercase tracking-wider text-indigo-400 font-semibold">${w.brand}</p>
                <h3 class="text-base font-bold leading-snug break-words">${w.model}</h3>
              </div>
              <div class="text-right shrink-0 max-w-[45%]">
                ${options.fromQuiz ? '<span class="block text-xs font-bold text-emerald-400">Podobny model</span>' : ''}
                <span class="block text-sm font-semibold ${getWatchPrice(w) > 0 ? 'text-emerald-400' : 'text-slate-400 font-normal'} break-words">${formatPriceSummary(w)}</span>
              </div>
            </div>
            <p class="text-[10px] text-slate-400 mt-1 break-words">${formatPriceMeta(w)}</p>
            <div class="flex flex-wrap gap-1.5 mt-2 text-[11px]">
              ${CATEGORY_LABELS[w.category] && w.category !== w.movement ? `<span class="px-2 py-0.5 rounded bg-slate-800 text-slate-300">${CATEGORY_LABELS[w.category]}</span>` : ''}
              ${MOVEMENT_LABELS[w.movement] ? `<span class="px-2 py-0.5 rounded bg-purple-950/70 text-purple-300">${MOVEMENT_LABELS[w.movement]}</span>` : ''}
              <span class="px-2 py-0.5 rounded bg-slate-800 text-slate-300">${sizeLabel}</span>
              ${l2lBadge}
              ${w.waterResistanceM ? `<span class="px-2 py-0.5 rounded bg-sky-950/70 text-sky-300">WR ${w.waterResistanceM} m</span>` : ''}
              ${w.isMicrobrand ? '<span class="px-2 py-0.5 rounded bg-amber-950/70 text-amber-300">Mikrobrand</span>' : ''}
              ${isVintageWatch(w) ? '<span class="px-2 py-0.5 rounded bg-rose-950/70 text-rose-300">Vintage</span>' : ''}
            </div>
            <p class="watch-card-desc text-xs text-slate-400 mt-3 line-clamp-3">${escapeHtml(translateDescriptionMaterials(w.desc))}</p>
          </div>
          <div class="pt-3 border-t border-slate-800 flex items-center justify-between gap-2">
            <span class="inline-flex items-center min-h-[44px] px-2 -ml-2 text-xs text-slate-400">Szczegóły i oferty →</span>
            <button onclick="event.stopPropagation(); openSimilar('${w.id}')" class="inline-flex items-center justify-center min-h-[44px] min-w-[44px] px-3 -mr-2 text-xs text-indigo-400 hover:text-indigo-300 font-medium">
              Podobne
            </button>
          </div>
        </article>
      `;
    })
    .join('');
}

function ensureLoadMoreBar() {
  const resultsEl = el('results');
  if (!resultsEl) return null;

  let bar = el('loadMoreBar');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'loadMoreBar';
    bar.className = 'mt-6 flex flex-col sm:flex-row items-center justify-center gap-3';
    resultsEl.insertAdjacentElement('afterend', bar);
  }
  return bar;
}

function updateResultsCountLabel(meta) {
  const total = currentSortedList.length;
  const shown = Math.min(visibleCount, total);
  const prefix = meta?.fromQuiz
    ? (meta?.fallback ? 'Najbliższe dopasowania (quiz)' : 'Znaleziono (quiz)')
    : 'Znaleziono';

  el('resultsCount').textContent =
    (total > shown
      ? `${prefix}: pokazano ${shown} z ${pluralCount(total, 'modelu', 'modeli', 'modeli')}`
      : `${prefix}: ${pluralCount(total, 'model', 'modele', 'modeli')}`) +
    (meta?.fromQuiz && meta?.summary ? ` — Twoje odpowiedzi: ${meta.summary}` : '');
}

function renderPaginationControls(meta) {
  const bar = ensureLoadMoreBar();
  if (!bar) return;

  const total = currentSortedList.length;
  const remaining = total - visibleCount;

  if (total === 0 || remaining <= 0) {
    bar.innerHTML = '';
    bar.classList.add('hidden');
    return;
  }

  bar.classList.remove('hidden');
  const nextBatch = Math.min(PAGE_SIZE, remaining);

  bar.innerHTML = `
    <button id="loadMoreBtn" type="button"
      class="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition">
      Pokaż więcej (+${nextBatch}, zostało ${remaining})
    </button>
    ${remaining > PAGE_SIZE ? `
      <button id="showAllBtn" type="button"
        class="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm font-medium transition">
        Pokaż wszystkie (${total})
      </button>
    ` : ''}
  `;

  el('loadMoreBtn')?.addEventListener('click', () => {
    const prevCount = visibleCount;
    visibleCount = Math.min(total, visibleCount + PAGE_SIZE);
    const chunk = currentSortedList.slice(prevCount, visibleCount);
    el('results').insertAdjacentHTML('beforeend', renderWatchCards(chunk, meta));
    updateResultsCountLabel(meta);
    renderPaginationControls(meta);
  });

  el('showAllBtn')?.addEventListener('click', () => {
    const prevCount = visibleCount;
    visibleCount = total;
    const chunk = currentSortedList.slice(prevCount, visibleCount);
    el('results').insertAdjacentHTML('beforeend', renderWatchCards(chunk, meta));
    updateResultsCountLabel(meta);
    renderPaginationControls(meta);
  });
}

function renderPaginatedList(sorted, meta) {
  currentSortedList = sorted;
  visibleCount = PAGE_SIZE;
  updateResultsCountLabel(meta);

  if (!sorted.length) {
    el('results').innerHTML = meta?.fromQuiz
      ? `<div class="col-span-full bg-slate-900 border border-slate-800 rounded-xl p-6 text-center text-slate-400">
          Brak dopasowań z quizu. Poluzuj kryteria lub użyj filtrów ręcznych.
        </div>`
      : `<div class="col-span-full bg-slate-900 border border-slate-800 rounded-xl p-6 text-center text-slate-400">
          Brak modeli spełniających wybrane kryteria. Poluzuj któryś z filtrów.
        </div>`;
    renderPaginationControls(meta);
    return;
  }

  el('results').innerHTML = renderWatchCards(sorted.slice(0, visibleCount), meta);
  renderPaginationControls(meta);
}

function renderResults() {
  lastQuizResults = null;
  lastQuizMeta = null;

  const budget = getSelectedBudget();
  const cond = el('condition').value;
  const brand = el('brand').value;
  const purpose = el('purpose').value;
  const movement = el('movement').value;
  const size = el('size').value;
  const lugToLug = el('lugToLug')?.value || 'any';
  const l2lMeasuredOnly = Boolean(el('l2lMeasuredOnly')?.checked);
  const color = el('color').value;
  const strap = el('strap').value;
  const cuff = el('cuff').value;
  const wr = el('wr')?.value || 'any';
  const microOnly = el('microOnly').checked;
  const searchQuery = normalizeSearchQuery(el('watchSearch')?.value);

  const filtered = WATCHES.filter((w) => {
    const price = getWatchPrice(w);
    const diameter = getWatchDiameter(w);

    if (!matchesWatchSearch(w, searchQuery)) return false;
    if (!matchesBudgetFilter(w, budget)) return false;
    if (!matchesConditionFilter(w, cond)) return false;
    if (brand !== 'any' && w.brand !== brand) return false;
    if (!matchesPurposeFilter(w, purpose)) return false;
    if (!matchesKnownOrUnknownFilter(w.movement, movement)) return false;
    if (!matchesSizeFilter(w, size)) return false;
    if (!matchesLugToLugFilter(w, lugToLug, l2lMeasuredOnly)) return false;
    if (!matchesKnownOrUnknownFilter(w.color, color)) return false;
    if (!matchesStrapFilter(w, strap)) return false;
    if (cuff === 'tak' && (!isFiniteNumber(w.thicknessMm) || w.thicknessMm > 11)) return false;
    if (!matchesWaterResistanceFilter(w, wr)) return false;
    if (!matchesComplicationsFilter(w, getSelectedComplications())) return false;
    if (!matchesFinishStylesFilter(w, getSelectedFinishStyles())) return false;
    if (microOnly && !w.isMicrobrand) return false;
    return true;
  });

  updateBrandDropdown();
  populateFilterCounts();
  let sorted = sortWatches(filtered);
  if (searchQuery && (!el('sortBy')?.value || el('sortBy').value === 'default')) {
    // Przy wyszukiwaniu dokładna referencja ma być na górze listy.
    sorted = [...sorted].sort((a, b) =>
      searchScoreWatch(b, searchQuery) - searchScoreWatch(a, searchQuery)
      || compareWatchName(a, b));
  }
  renderPaginatedList(sorted, { fromQuiz: false });
}

function renderQuizResults(filtered, meta) {
  const sorted = sortWatches(filtered);
  renderPaginatedList(sorted, { ...(meta || {}), fromQuiz: true });
}

let detailRequestId = 0;

window.openDetails = async function (id) {
  const indexEntry = WATCHES.find((item) => item.id === id);
  if (!indexEntry) return;

  const requestId = ++detailRequestId;
  el('detailBrand').textContent = indexEntry.brand;
  el('detailModel').textContent = indexEntry.model;
  detailWatch = indexEntry;
  initDetailConditionSlider();
  renderDetailCondition(getDefaultDetailCondition(indexEntry, el('condition')?.value));
  el('detailDesc').textContent = 'Wczytywanie pełnych danych modelu…';
  el('detailModal').classList.remove('hidden');

  let w;
  try {
    w = await window.WatchCatalog.loadWatch(indexEntry);
  } catch (err) {
    if (requestId !== detailRequestId) return;
    el('detailDesc').textContent = 'Nie udało się pobrać pełnych danych modelu.';
    console.error(err);
    return;
  }
  if (requestId !== detailRequestId) return;
  w = { ...w, brand: BRAND_ALIASES[w.brand] || w.brand };

  const sizeLabel = formatSizeLabel(w);
  const l2lBadge = formatLugToLugBadge(w);

  el('detailBrand').textContent = w.brand;
  el('detailModel').textContent = w.model;

  // Pełny opis w modalu: bez line-clamp i bez ucinania w JS.
  el('detailDesc').textContent = translateDescriptionMaterials(w.desc) || 'Brak dodatkowego opisu.';
  renderDetailPlaceholder();

  el('detailBadges').innerHTML = `
    ${CATEGORY_LABELS[w.category] && w.category !== w.movement ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">${CATEGORY_LABELS[w.category]}</span>` : ''}
    ${MOVEMENT_LABELS[w.movement] ? `<span class="px-2.5 py-1 rounded bg-purple-950/70 text-purple-300">${MOVEMENT_LABELS[w.movement]}</span>` : ''}
    <span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">${sizeLabel}</span>
    ${l2lBadge}
    ${w.waterResistanceM ? `<span class="px-2.5 py-1 rounded bg-sky-950/70 text-sky-300">WR ${w.waterResistanceM} m</span>` : ''}
    ${w.isMicrobrand ? '<span class="px-2.5 py-1 rounded bg-amber-950/70 text-amber-300">Mikrobrand</span>' : ''}
    ${isVintageWatch(w) ? '<span class="px-2.5 py-1 rounded bg-rose-950/70 text-rose-300">Vintage</span>' : ''}
    ${w.ref ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">Ref. ${escapeHtml(w.ref)}</span>` : ''}
    ${w.color ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">Kolor: ${escapeHtml(formatColorLabel(w.color))}</span>` : ''}
    ${formatMaterialBadges(w)}
    ${formatStrapLabel(w) ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">${escapeHtml(formatStrapLabel(w))}</span>` : ''}
    ${w.caliberType ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">${escapeHtml(w.caliberType)}</span>` : ''}
    ${w.productionYear ? `<span class="px-2.5 py-1 rounded bg-slate-800 text-slate-200">Rok: ${escapeHtml(w.productionYear)}</span>` : ''}
    ${(Array.isArray(w.complications) ? w.complications : [])
      .filter((tag) => COMPLICATION_LABELS[tag])
      .map((tag) => `<span class="px-2.5 py-1 rounded bg-indigo-950/70 text-indigo-300 border border-indigo-700/40">${COMPLICATION_LABELS[tag]}</span>`)
      .join('')}
    ${(Array.isArray(w.finishStyles) ? w.finishStyles : [])
      .filter((tag) => FINISH_STYLE_LABELS[tag])
      .map((tag) => `<span class="px-2.5 py-1 rounded bg-teal-950/70 text-teal-300 border border-teal-700/40" title="Styl wykończenia">${FINISH_STYLE_LABELS[tag]}</span>`)
      .join('')}
  `;

  const officialBtn = el('detailOfficialLink');
  const resolvedBrandUrl = resolveBrandUrl(w.brand);
  // Dla vintage/tylko używanych nie ustawiamy nawet adresu producenta;
  // widocznością w pozostałych przypadkach steruje renderDetailCondition.
  officialBtn.href = shouldShowOfficialLink(w, 'nowy') ? getOfficialUrl(w) : '#';
  officialBtn.textContent = w.officialUrl
    ? 'Strona modelu u producenta ↗'
    : resolvedBrandUrl
      ? `Strona producenta (${BRAND_ALIASES[w.brand] || w.brand}) ↗`
      : `Szukaj ${w.brand} ${w.model} ↗`;

  detailWatch = w;
  initDetailConditionSlider();
  renderDetailCondition(detailCondition);

  el('detailSimilarBtn').onclick = () => {
    el('detailModal').classList.add('hidden');
    window.openSimilar(w.id);
  };

  el('detailModal').classList.remove('hidden');
};

function similarityScore(a, b) {
  let score = 0;
  if (a.category === b.category) score += 30;
  if (a.movement === b.movement) score += 20;
  if (a.strap === b.strap) score += 10;
  if (a.color === b.color) score += 10;
  const diameterA = getWatchDiameter(a);
  const diameterB = getWatchDiameter(b);
  if (diameterA !== null && diameterB !== null && Math.abs(diameterA - diameterB) <= 2) score += 15;
  const priceA = Math.max(getWatchPrice(a), 1);
  const priceB = Math.max(getWatchPrice(b), 1);
  const priceRatio = Math.min(priceA, priceB) / Math.max(priceA, priceB);
  score += Math.round(priceRatio * 15);
  return score;
}

window.openSimilar = function (id) {
  const base = WATCHES.find((w) => w.id === id);
  if (!base) return;
  const baseDiameter = getWatchDiameter(base);
  el('baseWatchTitle').textContent = `${base.brand} ${base.model}`;
  el('baseWatchMeta').textContent = `${formatPriceSummary(base)} (${formatPriceMeta(base)}) • ${CATEGORY_LABELS[base.category] || base.category || 'Brak kategorii'} • ${MOVEMENT_LABELS[base.movement] || base.movement || 'Brak informacji o mechanizmie'} • ${baseDiameter === null ? 'brak rozmiaru koperty' : `${baseDiameter} mm`}`;

  const ranked = WATCHES.filter((w) => w.id !== base.id)
    .map((w) => ({ watch: w, score: similarityScore(base, w) }))
    .sort((a, b) => b.score - a.score)
    .slice(0, 4);

  el('similarList').innerHTML = ranked
    .map(
      ({ watch: w }) => `
      <div onclick="el('similarModal').classList.add('hidden'); openDetails('${w.id}');"
           class="cursor-pointer bg-slate-950 border border-slate-800 hover:border-indigo-500/70 rounded-xl p-3 flex flex-col justify-between gap-2 transition">
        <div>
          <div class="flex items-center justify-between">
            <span class="text-xs text-indigo-400 font-semibold">${w.brand}</span>
            <span class="text-xs font-bold text-emerald-400">Podobny model</span>
          </div>
          <p class="text-sm font-bold">${w.model}</p>
          <p class="text-xs text-slate-400 mt-1">${formatPriceSummary(w)} • ${formatSizeLabel(w)} • ${MOVEMENT_LABELS[w.movement] || w.movement || 'Brak informacji o mechanizmie'}</p>
          <p class="text-[10px] text-slate-500 mt-0.5">${formatPriceMeta(w)}</p>
        </div>
        <div class="flex items-center justify-between gap-2 pt-1">
          <span class="text-xs text-emerald-400 font-medium">Otwórz model →</span>
          <button type="button"
                  onclick="event.stopPropagation(); openSimilar('${w.id}');"
                  class="inline-flex items-center min-h-[44px] px-2 -mr-2 text-xs text-indigo-400 hover:text-indigo-300 text-left">
            Ustaw jako bazę
          </button>
        </div>
      </div>`
    )
    .join('');

  el('similarModal').classList.remove('hidden');
};

function scrollToQuizResults() {
  requestAnimationFrame(() => {
    const target = el('resultsCount') || el('results');
    if (target) {
      target.scrollIntoView({ behavior: 'auto', block: 'start' });
    } else {
      window.scrollTo({ top: 0, behavior: 'auto' });
    }
  });
}

async function fetchOptionalJson(url) {
  try {
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) return {};
    const data = await res.json();
    return data && typeof data === 'object' ? data : {};
  } catch {
    return {};
  }
}

async function init() {
  initThemeToggle();
  populateBudgets();

  try {
    const [catalog, l2lMap, overridesMap] = await Promise.all([
      window.WatchCatalog.loadCatalog(),
      fetchOptionalJson('./data/l2l_estimated.json'),
      fetchOptionalJson('./data/media_overrides.json')
    ]);
    WATCHES = catalog.watches.map((w) => ({
      ...w,
      brand: BRAND_ALIASES[w.brand] || w.brand
    }));
    L2L_ESTIMATED_MAP = l2lMap;
    MEDIA_OVERRIDES = overridesMap;
    const brandCount = new Set(WATCHES.map((w) => w.brand)).size;
    el('dbStats').textContent = `Baza: ${pluralCount(WATCHES.length, 'model', 'modele', 'modeli')} / ${pluralCount(brandCount, 'marka', 'marki', 'marek')}${catalog.source === 'fallback' ? ' (tryb awaryjny)' : ''}`;
    if (catalog.source === 'fallback') {
      console.warn('Użyto awaryjnego watches.json:', catalog.indexError);
    }
  } catch (err) {
    el('dbStats').textContent = `Błąd: ${err.message}`;
    console.error(err);
  }

  updateBrandDropdown();
  populateFilterCounts();
  renderResults();

  if (typeof window.initWatchQuiz === 'function') {
    window.initWatchQuiz({
      watches: WATCHES,
      onApply: (answers, filtered, meta) => {
        lastQuizResults = filtered;
        lastQuizMeta = meta;
        lastQuizAnswers = answers;
        saveQuizState(answers, filtered, meta);
        renderQuizResults(filtered, meta);
        scrollToQuizResults();
      }
    });
  }

  updateSavedQuizUI();

  el('openQuizBtn')?.addEventListener('click', () => {
    if (typeof window.openWatchQuiz === 'function') {
      window.openWatchQuiz();
      return;
    }
    const modal = el('quizModal') || el('watchQuizModal');
    if (modal) {
      modal.classList.remove('hidden');
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  });

  el('restoreQuizBtn')?.addEventListener('click', () => {
    const saved = loadQuizState();
    if (!saved) return;
    lastQuizResults = saved.watches;
    lastQuizMeta = saved.meta;
    lastQuizAnswers = saved.answers || null;
    renderQuizResults(saved.watches, saved.meta);
    scrollToQuizResults();
  });

  el('editQuizBtn')?.addEventListener('click', () => {
    const saved = loadQuizState();
    const answers = lastQuizAnswers || saved?.answers;
    const hasAnswers = answers && Object.keys(answers).length > 0;
    if (typeof window.openWatchQuiz !== 'function') {
      window.alert('Quiz jeszcze się wczytuje. Spróbuj ponownie za chwilę.');
      return;
    }
    const confirmed = typeof window.confirm !== 'function' || window.confirm(
      hasAnswers
        ? 'Edycja odpowiedzi nadpisze obecne wyniki quizu dopiero po kliknięciu „Pokaż wyniki”. Zamknięcie quizu zostawi obecne wyniki bez zmian. Kontynuować?'
        : 'Nie ma zapisanych odpowiedzi do edycji, więc quiz otworzy się od zera. Obecne wyniki zostaną nadpisane dopiero po kliknięciu „Pokaż wyniki”; zamknięcie quizu zostawi je bez zmian. Kontynuować?'
    );
    if (!confirmed) return;
    window.openWatchQuiz(
      hasAnswers ? answers : null,
      true,
      hasAnswers ? null : 'Brak zapisanych odpowiedzi — odpowiadasz od zera. Obecne wyniki zostaną nadpisane dopiero po kliknięciu „Pokaż wyniki”; zamknięcie quizu zostawi je bez zmian.'
    );
  });

  el('clearSavedQuizBtn')?.addEventListener('click', () => {
    clearQuizState();
    lastQuizResults = null;
    lastQuizMeta = null;
    lastQuizAnswers = null;
    renderResults();
  });

  ['budget', 'condition', 'microOnly'].forEach((id) =>
    el(id).addEventListener('change', () => {
      updateBrandDropdown();
      renderResults();
    })
  );

  ['brand', 'purpose', 'movement', 'size', 'lugToLug', 'l2lMeasuredOnly', 'color', 'strap', 'cuff', 'wr'].forEach((id) =>
    el(id)?.addEventListener('change', renderResults)
  );
  el('watchSearch')?.addEventListener('input', renderResults);
  el('complications')?.addEventListener('change', () => {
    updateComplicationsToggleLabel();
    renderResults();
  });
  el('complicationsToggle')?.addEventListener('click', () => {
    const panel = el('complications');
    if (!panel) return;
    const opening = panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !opening);
    el('complicationsToggle')?.setAttribute?.('aria-expanded', String(opening));
  });
  el('finishStyles')?.addEventListener('change', () => {
    updateFinishStylesToggleLabel();
    renderResults();
  });
  el('finishStylesToggle')?.addEventListener('click', () => {
    const panel = el('finishStyles');
    if (!panel) return;
    const opening = panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !opening);
    el('finishStylesToggle')?.setAttribute?.('aria-expanded', String(opening));
  });
  document.addEventListener('click', (e) => {
    const dropdown = el('complicationsDropdown');
    if (dropdown && e.target && !dropdown.contains?.(e.target)) {
      closeComplicationsDropdown();
    }
    const stylesDropdown = el('finishStylesDropdown');
    if (stylesDropdown && e.target && !stylesDropdown.contains?.(e.target)) {
      closeFinishStylesDropdown();
    }
  });

  el('sortBy')?.addEventListener('change', () => {
    if (Array.isArray(lastQuizResults)) {
      renderQuizResults(lastQuizResults, lastQuizMeta);
    } else {
      renderResults();
    }
  });

  el('resetBtn').addEventListener('click', () => {
    ['budget', 'condition', 'brand', 'purpose', 'movement', 'size', 'lugToLug', 'color', 'strap', 'cuff', 'wr'].forEach((id) => {
      if (el(id)) el(id).value = 'any';
    });
    if (el('watchSearch')) el('watchSearch').value = '';
    if (el('l2lMeasuredOnly')) el('l2lMeasuredOnly').checked = false;
    if (typeof document.querySelectorAll === 'function') {
      document
        .querySelectorAll('#complications input[type="checkbox"]')
        .forEach((input) => { input.checked = false; });
      document
        .querySelectorAll('#finishStyles input[type="checkbox"]')
        .forEach((input) => { input.checked = false; });
    }
    updateComplicationsToggleLabel();
    closeComplicationsDropdown();
    updateFinishStylesToggleLabel();
    closeFinishStylesDropdown();
    if (el('sortBy')) el('sortBy').value = 'default';
    el('microOnly').checked = false;
    updateBrandDropdown();
    renderResults();
  });

  el('closeModal').addEventListener('click', () => el('similarModal').classList.add('hidden'));
  el('similarModal').addEventListener('click', (e) => {
    if (e.target === el('similarModal')) el('similarModal').classList.add('hidden');
  });

  el('closeDetailModal')?.addEventListener('click', () => el('detailModal').classList.add('hidden'));
  el('detailModal')?.addEventListener('click', (e) => {
    if (e.target === el('detailModal')) el('detailModal').classList.add('hidden');
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeComplicationsDropdown();
      closeFinishStylesDropdown();
      el('similarModal').classList.add('hidden');
      el('detailModal')?.classList.add('hidden');
    }
  });

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js?v=98').catch(() => {});
  }
}

document.addEventListener('DOMContentLoaded', init);