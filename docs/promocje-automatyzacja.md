# Automatyzacja wyszukiwania promocji

Skrypt: `scripts/find_promotions.py` (tylko biblioteka standardowa Pythona).
Workflow: `.github/workflows/promotion-candidates.yml`.

Cel: zbieranie promocji ma robic GitHub, a nie Cezary, zeby nie
nadwyrezac jego limitu. Cezary i Sebastian wchodza dopiero przy
akceptacji kandydatow.

## Co robi

- Bierze znane oferty nowych zegarkow z pilota najnizszej ceny
  (`data/lowest-new.json`: 100 modeli, 104 oferty z polskich sklepow,
  m.in. Zegarek.net, Westwatches.pl, Zegarmistrz.com, Zegarownia.pl,
  CrazyTime.pl, Zegarki.pl) i pobiera strony tych ofert.
- Rotacja paczek: jeden przebieg sprawdza maks. 30 ofert, caly model
  w jednej paczce, paczka wybierana z daty (zmiana co 3 dni), wiec
  przebiegi poniedzialkowe i czwartkowe po kilku razach obejmuja
  wszystkie znane oferty. `--chunk N` wymusza konkretna paczke.
- Cena ze strony w kolejnosci zaufania: JSON-LD `Product`, meta
  `og:price` / `product:price:amount`, potem kwota w zl z tekstu
  strony (zrodlo ceny zapisane przy kandydacie). Waluty inne niz PLN
  przeliczane kursami NBP z `data/rates.json`; waluta bez kursu =
  oferta odrzucona, bez zgadywania.
- Tozsamosc oferty: referencja modelu musi wystapic na stronie sklepu
  (albo w SKU z JSON-LD). Brak referencji, brak ceny albo oferta
  niedostepna trafiaja do sekcji "Niezweryfikowane", nie do kandydatow.
- Promocja wedlug tych samych regul co `promoInfo` w `app.js`: tylko
  nowy egzemplarz (nigdy uzywany ani vintage), swieza migawka ze
  zrodlem i URL, co najmniej 15% i 100 zl ponizej MSRP tej samej
  referencji (migawki `msrp` z `data/prices.json`, najnizsze MSRP po
  przeliczeniu na PLN) albo co najmniej 20% ponizej mediany co
  najmniej 3 pozostalych swiezych ofert tego modelu z tego przebiegu.
- Deduplikacja wzgledem bazy: kandydat, ktorego oferta jest juz znana
  w bazie (`data/lowest-new.json` albo migawki retail/dealer
  w `data/prices.json`) w tej samej lub nizszej cenie, jest oznaczony
  jako juz znany i nie trafia na liste nowych kandydatow. W obrebie
  przebiegu ten sam URL liczy sie raz, z najnizsza cena.

## Automatyzacja GitHub Actions

- Harmonogram: poniedzialek i czwartek 07:23 UTC oraz reczne
  uruchomienie (`workflow_dispatch`, zakladka Actions w repo).
- Limity jak przy scraperze premier: maks. 30 zapytan na przebieg,
  timeout 30 s, przerwa 2 s miedzy zapytaniami, 1 ponowienie tylko
  dla bledow przejsciowych (siec, HTTP 429, 5xx), limit strony 2 MB,
  timeout zadania 10 min.
- Wynik: artefakt `promotion-candidates` z `kandydaci.json`
  i `kandydaci.md` (retencja 90 dni) oraz podsumowanie przebiegu
  w zakladce Actions.
- **Bez automatycznego wdrozenia:** workflow ma tylko
  `permissions: contents: read`, niczego nie commituje ani nie
  pushuje i nie zmienia danych katalogu. Kandydaci czekaja na
  akceptacje Sebastiana; dopiero zaakceptowane promocje trafiaja
  do bazy patchem (aktualizacja `data/lowest-new.json` / migawek cen).
- Blad jednego sklepu (blokada, timeout) trafia do raportu i nie
  wywraca calego przebiegu (`--ci`); `--strict` przywraca kod
  wyjscia 1 przy bledach, np. do recznej diagnostyki.

Reczne uruchomienie lokalnie, tak jak w CI:

```bash
python3 scripts/find_promotions.py --ci --max-requests 30 \
  --output promotion-candidates/kandydaci.json \
  --report-md promotion-candidates/kandydaci.md
```

## Ograniczenia i rozszerzanie

- Zakres to znane oferty pilota najnizszej ceny; nowe modele i sklepy
  dojda wraz z rozszerzaniem `data/lowest-new.json` (zadanie Copilota),
  bez zmian w skrypcie.
- Cena z tekstu strony to najnizsza kwota w zl co najmniej 10 zl;
  przy sklepach z ratami lub cenami akcesoriow w tresci moze to byc
  kwota inna niz cena zegarka, dlatego zrodlo ceny jest przy
  kandydacie, a akceptacja jest reczna.
- Rozszerzanie: podniesc `--max-requests` w workflow albo dodac
  harmonogram, jesli rotacja ma byc szybsza; kazdy nowy parser strony
  sklepu z testem w `tests/test_find_promotions.py`.
