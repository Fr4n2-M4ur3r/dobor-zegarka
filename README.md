# dobor-zegarka

## Wersjonowanie zasobów i lokalny CSS

Zasoby frontu i katalogu są wersjonowane parametrem `?v=` i serwowane
cache-first przez service workera. Przy każdej zmianie katalogu lub frontu
podbij wersję we wszystkich miejscach naraz: `CACHE_NAME` w `sw.js`,
`ASSET_VERSION` w `app.js`, `CATALOG_VERSION` w `catalog-loader.js`
oraz parametry `?v=` w `index.html` i liście `ASSETS` w `sw.js`.

Style Tailwinda są zbudowane lokalnie do `styles.css` (bez CDN).
Po dodaniu nowych klas w `index.html`/`app.js` regeneruj:

```bash
npx tailwindcss@3.4.17 -c tailwind.config.js -i styles.src.css -o styles.css --minify
```

## Zdjęcia producentów w ImageKit

Skrypt `scripts/upload_brand_images.py` tworzy przy pierwszym uruchomieniu
`manifest.csv` z producentami z `data/brands.json`. Dla każdej marki przeszukuje
Wikidata z wariantami nazwy i aliasami, weryfikuje producenta zegarków i pobiera
oficjalną stronę z P856. Jeśli Wikidata nie zawiera strony, sprawdza infobox
artykułu Wikipedii. Następnie próbuje kolejno obraz `og:image`, zdjęcia z JSON-LD
i `twitter:image` ze strony.
Kolumnę `source_url` można wypełnić ręcznie, aby nadpisać automatycznie znalezione
zdjęcie. Ustaw klucz prywatny ImageKit i uruchom:

```bash
python -m pip install -r requirements.txt
export IMAGEKIT_PRIVATE_KEY="..."
python scripts/upload_brand_images.py
```

Skrypt kadruje zdjęcia do kwadratu 400x400, zapisuje je jako WebP i wysyła
do folderu `/brands` w ImageKit. Jedno uruchomienie przetwarza maksymalnie
50 wpisów; ukończone pozycje w manifeście są pomijane, a błędne można ponowić
po kolejnym uruchomieniu. Nieznalezione źródła otrzymują status `missing`;
błędy wysyłania lub weryfikacji ImageKit otrzymują status `error`, a manifest
zachowuje odpowiedź API oraz faktyczny format i wymiary, jeśli udało się je odczytać.
Weryfikacja pliku z ImageKit akceptuje JPEG, PNG i WebP, jeśli obraz ma rozmiar 400x400.
Błędy 429 z Wikimedia są ponawiane z rosnącym opóźnieniem i obsługą `Retry-After`;
po wyczerpaniu prób wpis dostaje status `error` do ponowienia przy kolejnym uruchomieniu.
Oficjalne strony są zapisywane w cache `~/.cache/dobor-zegarka/official_websites.json`
(można zmienić ścieżkę przez `--website-cache`). Wikimedia dostaje opisowy User-Agent,
a między jej zapytaniami jest co najmniej sekunda przerwy; dla pozostałych żądań
domyślna przerwa wynosi 0,35 s.
Opcje można sprawdzić przez `--help`.

## Zdjęcia konkretnych modeli

`scripts/suggest_overrides.py --wikimedia` wyszukuje kandydatów według marki i
modelu, ale do `candidateImageUrl` wybiera wyłącznie obrazy, których metadane
zawierają dokładną referencję. Pozostali kandydaci są tylko materiałem do
przeglądu; system nigdy nie zatwierdza ich automatycznie. Każdy obraz otrzymuje
`imageReviewStatus: "needs_review"` — sprawdź ręcznie referencję, cały zegarek
od frontu, wyśrodkowanie, jasne tło i preferuj zdjęcie producenta. Aby dopuścić
zdjęcie do `media_overrides.json`, zmień status na `"approved"` w pliku sugestii
i uruchom `scripts/suggest_overrides.py --apply-suggestions`.

`scripts/sync_watches_thumbnails.py` oznacza brak zatwierdzonego zdjęcia jako
`needs_review`. Przy przygotowaniu miniatury zachowuje proporcje, centruje obraz
na białym kwadracie 400x400 i nie rozciąga zegarka. Czyta zatwierdzone `imageUrl`
z rekordów `watches.json`; domyślny wynik zapisuje do
`data/watches_thumbnails_manifest.csv`, osobno od `manifest.csv` używanego do zdjęć marek.

## Batchowy import katalogu zegarków

Import rekordów do katalogu generowanego odbywa się przez jeden pipeline; nie
scala on nowych danych bezpośrednio do `watches.json`.

1. Przygotuj batch w stagingu z CSV lub JSON. `--batch-size` ogranicza liczbę
	wybranych rekordów, a wybór przechodzi rotacyjnie po markach. Rekordy z
	zaakceptowanych lub wcześniejszych stagingów są pomijane po ID, źródłowym
	URL-u albo znormalizowanej marce i referencji.

```bash
python scripts/build_watch_catalog.py \
  --stage-import /ścieżka/references.csv \
  --input-format timepiecepedia-csv \
  --source "https://github.com/timepiecepedia/timepiecepedia-data/blob/main/references.csv" \
  --batch-size 500 \
  --staging-file data/generated-watch-catalog/timepiecepedia-batch-001.json
```

Format `timepiecepedia-csv` mapuje markę, rodzinę/model, referencję, kaliber,
materiał, średnicę, wodoszczelność, rok i źródłowy URL; kolumna zdjęć jest
pomijana. Inne CSV mogą użyć standardowych nazw pól lub jawnego mapowania przez
`--field-map-file` (JSON: pole docelowe na nazwę kolumny źródłowej). Źródłem może
być lokalna ścieżka albo URL HTTP(S). `--input-format auto` rozpoznaje JSON i
CSV.

2. Sprawdź statusy i raport stagingu. `pending` nie jest jeszcze importem;
	duplikaty są odrzucane, a `needs_review` wymaga jawnego zatwierdzenia po ID.
3. Zaakceptuj tylko `pending`, automatycznie uzupełniając rejestr marek i
	przebudowując indeks oraz paczki po maksymalnie 500 rekordów:

```bash
python scripts/build_watch_catalog.py \
  --accept-staged \
  --staging-file data/generated-watch-catalog/timepiecepedia-batch-001.json
```

Jawne zatwierdzenie wybranych pozycji `needs_review` wymaga powtarzanych opcji
`--approve-id ID`. Samo `--accept-staged` nie akceptuje rekordów do przeglądu.
Pełne workflow `Watch catalog batch import` udostępnia te same operacje `stage`,
`accept` i `rebuild` z parametrami źródła, formatu, rozmiaru batcha i ścieżki
stagingu. `scripts/merge_watches.py` jest aliasem zgodności do tego samego CLI;
nie zapisuje do `watches.json`.
