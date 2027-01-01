# Pilot scrapera premier (5 marek)

Skrypt: `scripts/scrape_premieres.py` (tylko biblioteka standardowa Pythona).

## Pierwsza rozszerzona paczka marek

Po pilocie dodano kolejne 5 celów: Horage, Christopher Ward, Yema,
Zelos i Formex. Wszystkie są adresami stron producentów lub ich oficjalnych
sklepow, a scraper nadal ogranicza przebieg do 10 zapytań (pilot + paczka),
ponawia tylko błędy przejściowe i nie wdraża kandydatów do katalogu.

## Co robi

- Pobiera strony produktow producentow 5 marek pilota: Farer, Traska,
  Baltic, Brew, Tsao Baltimore. Kazda marka ma osobny adres produktu
  producenta w `PILOT_TARGETS`; `--url` + `--brand` obsluguje dowolna strone.
- Wyciaga, w kolejnosci zaufania: JSON-LD `Product` (nazwa, SKU/ref,
  cena, waluta, dostepnosc), meta `og:price`, cene z tekstu strony oraz
  specyfikacje regexami (srednica, grubosc, lug-to-lug, WR).
- Status VAT (`included`/`excluded`) ustawia tylko, gdy strona pisze
  o tym wprost; w przeciwnym razie pola nie ma — bez zgadywania.
- Deduplikuje kandydatow wzgledem `watches.json` po marce + nazwie/ref
  (`inCatalog`) i wypisuje raport JSON z lista `fieldsFound` oraz bledami
  pobrania. **Niczego nie wdraza automatycznie** — kandydaci ida do
  recznej akceptacji, jak w `docs/premiery-logika.md`.

## Uzycie

```bash
python3 scripts/scrape_premieres.py --output kandydaci.json
python3 scripts/scrape_premieres.py --url https://eur.farer.com/products/endeavour-iv --brand Farer
```

## Skutecznosc pilota (2026-12-31)

- Parser zweryfikowany testami jednostkowymi
  (`tests/test_scrape_premieres.py`, 4 testy) na fixture'ach w formatach
  Shopify JSON-LD i meta og:price: nazwa, ref, cena, waluta, srednica,
  WR i status VAT wyciagane poprawnie; brak wzmianki o VAT = brak pola.
- Ograniczenia znane z pilota recznego: strony producentow roznia sie
  ukladem (Shopify, WooCommerce, Squarespace, wlasne sklepy), czesc cen
  zalezy od lokalizacji/VAT, a warianty, kategoria, kolor i pasek nadal
  wymagaja decyzji czlowieka. Dlatego scraper przygotowuje kandydatow,
  a nie gotowe rekordy katalogu.
- Rozszerzanie: dopisac marke do `PILOT_TARGETS` i, jesli jej strona nie
  ma JSON-LD ani og:price, osobny parser; kazdy nowy parser z testem.

## Automatyzacja GitHub Actions (2026-12-31)

Workflow: `.github/workflows/premiere-candidates.yml`.

- Harmonogram: poniedzialek 07:17 UTC oraz reczne uruchomienie
  (`workflow_dispatch`, zakladka Actions w repo).
- Zakres: 5 marek pilota (Farer, Traska, Baltic, Brew, Tsao Baltimore),
  maks. 5 zapytan na przebieg, timeout 30 s, przerwa 2 s miedzy
  zapytaniami, 1 ponowienie tylko dla bledow przejsciowych
  (siec, HTTP 429, 5xx), limit strony 2 MB.
- Deduplikacja wzgledem calej bazy: `watches.json` oraz
  `data/generated-watch-catalog/accepted-imports.json`.
- Wynik: artefakt `premiere-candidates` z `kandydaci.json`
  i `kandydaci.md` (retencja 90 dni) oraz podsumowanie przebiegu
  w zakladce Actions. Raport pokazuje liczbe nowych kandydatow,
  kandydatow juz w katalogu i bledow pobrania.
- **Bez automatycznego wdrozenia:** workflow ma tylko
  `permissions: contents: read`, niczego nie commituje ani nie pushuje
  i nie zmienia danych katalogu. Kandydaci czekaja na akceptacje
  Sebastiana; dopiero zaakceptowane modele trafiaja do bazy patchem,
  jak w `docs/premiery-logika.md`.
- Blad jednej marki (blokada, timeout) trafia do raportu i nie wywraca
  calego przebiegu (`--ci`); `--strict` przywraca kod wyjscia 1 przy
  bledach, np. do recznej diagnostyki.

Reczne uruchomienie lokalnie, tak jak w CI:

```bash
python3 scripts/scrape_premieres.py --ci --max-requests 5 \
  --output premiere-candidates/kandydaci.json \
  --report-md premiere-candidates/kandydaci.md
```

Rozszerzanie automatyzacji: dopisac marke do `PILOT_TARGETS`,
podniesc `--max-requests` w workflow o te sama liczbe i dodac test
parsera, jesli strona marki nie ma JSON-LD ani og:price.
