# Automatyzacja median cen uzywanych

Skrypt: `scripts/find_used_medians.py` (tylko biblioteka standardowa Pythona).
Workflow: `.github/workflows/used-median-candidates.yml`.

Cel: zbieranie ofert uzywanych ma robic GitHub, a nie Cezary, zeby
nie nadwyrezac jego limitu. Cezary i Sebastian wchodza dopiero przy
akceptacji kandydatow. Logika jak w pilocie median z 2026-12-30
(100 modeli: 21 z mediana, 51 za malo ofert, 28 brak ofert).

## Co robi

- Bierze modele z wygenerowanego katalogu, ktorych jeszcze nie ma
  w `data/used-medians.json`, z referencja i stanem uzywanym.
  Kolejnosc: najpierw modele kuratorowane (`watches.json`), potem
  tansze wedlug znanej ceny katalogowej - takie najczesciej maja
  oferte uzywana.
- Paczka na przebieg: budzet 30 zapytan, jedno zapytanie na zrodlo
  na model (Chrono24, eBay, OLX), czyli 10 modeli. Paczka rotuje
  co 3 dni, wiec przebiegi niedzielne i czwartkowe ida po kolejnych
  modelach; `--chunk N` wymusza konkretna paczke.
- Zrodla i filtry stanu: Chrono24 z `usedOrNew=used`, eBay tylko
  Kup Teraz i stan uzywany (`LH_BIN=1`, `LH_ItemCondition=3000`),
  OLX z filtrem stanu "uzywane" i wymaganym oznaczeniem "Uzywane"
  przy ofercie.
- Weryfikacja oferty, bez zgadywania: dokladna referencja w tytule
  albo adresie oferty; odpadaja czesci, uszkodzone, same paski,
  tarcze i koperty oraz samo pudelko. Kazda oferta ma cene, walute,
  URL jako dowod i date migawki. Deduplikacja po URL, takze wzgledem
  ofert juz zapisanych w `data/used-medians.json`.
- Waluty przeliczane kursami NBP z `data/rates.json`; waluta bez
  kursu = oferta odrzucona. Data kursu trafia do raportu.
- Obliczenia jak w pilocie: co najmniej 5 ofert daje mediane
  i typowy zakres srodkowych 50% ofert (`medianPln`, `q1Pln`,
  `q3Pln`), z data, liczba ofert i zrodlami; 1-4 oferty to
  `too_few` bez pojedynczej ceny; 0 ofert po sprawdzeniu to `none`.
  Model nigdy nie sprawdzony zostaje przy "cena nie zostala podana".
- Kandydat zawiera wpis w formacie `data/used-medians.json`
  (tablica `medians`), gotowy do dopisania po akceptacji Sebastiana,
  takze dla `too_few` i `none`, zeby kolejka szla dalej.

## Uczciwie o ograniczeniach

- Chrono24 i eBay blokuja zapytania skryptu: proba z 2027-01-01
  dala HTTP 403 z obu zrodel (tak samo blokowaly Copilota). Parsery
  obu zrodel sa w skrypcie i maja testy na fixture'ach, wiec jesli
  blokada zniknie, oferty zaczna wpadac bez zmian w kodzie. Do tego
  czasu realnie dziala OLX, wiec uzysk median bedzie niski: to
  uzupelnianie w tle (20 modeli tygodniowo), nie masowe zbieranie.
- Model, dla ktorego wszystkie zrodla padly (np. 403), NIE dostaje
  wpisu `none` - trafia do sekcji "Niesprawdzone" i zostaje
  w kolejce. `none` znaczy tylko: co najmniej jedno zrodlo
  odpowiedzalo i nie bylo ofert dokladnej referencji.
- Ceny z wynikow wyszukiwania moga sie zmienic albo oferta moze
  zniknac; mediana z co najmniej 5 ofert ogranicza wplyw
  pojedynczych ogloszen, a kazda oferta ma URL do sprawdzenia
  przy akceptacji.

## Harmonogram i limity

- Workflow: niedziela i czwartek 07:41 UTC oraz recznie
  (`workflow_dispatch`), zeby nie kolidowac z premierami,
  promocjami, najnizsza cena i brakami.
- `permissions: contents: read` - workflow niczego nie commituje,
  nie pushuje ani nie wdraza do katalogu.
- Maks. 30 zapytan na przebieg, timeout 30 s, przerwa 2 s miedzy
  zapytaniami, 1 ponowienie tylko dla bledow przejsciowych
  (siec, HTTP 429, 5xx), limit strony 2 MB. Blad jednego zrodla
  nie wywraca przebiegu.
- Wynik: artefakt `used-median-candidates` (`kandydaci.json`
  i `kandydaci.md`), retencja 90 dni, podsumowanie w step summary.
