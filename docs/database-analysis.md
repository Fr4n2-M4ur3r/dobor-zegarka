# Analiza danych i propozycja schematu bazy zegarków

## Zakres i podsumowanie

Analiza obejmuje `watches.json` oraz `data/brands.json`. Zbiory zawierają 918 rekordów zegarków i 158 rekordów marek. Pole `count` w pliku marek deklaruje 157, więc jest nieaktualne względem długości tablicy.

Nie znaleziono powtórzonych identyfikatorów zegarków. Wykryto 37 grup rekordów o takiej samej znormalizowanej nazwie marki i modelu. Są to kandydaci do weryfikacji, nie potwierdzone duplikaty: część grup zawiera różne kolory lub warianty, a numeru referencyjnego brakuje w 751 rekordach.

## Proponowany schemat

Rekord zegarka powinien reprezentować konkretny wariant produktu, a nie tylko ogólną rodzinę modelu. Pozwoli to zachować różnice koloru, referencji, wymiarów i ceny bez sztucznego scalania.

### `brand`

- `id` — stabilny klucz główny, np. obecny slug
- `name` — kanoniczna nazwa wyświetlana, unikalna
- `aliases` — alternatywne pisownie, przechowywane osobno albo w tabeli aliasów
- `is_microbrand` — klasyfikacja marki, jeśli ma być wspólna dla jej zegarków

### `watch`

- `id` — stabilny klucz główny; zachować obecne ID jako klucze migracyjne
- `brand_id` — klucz obcy do `brand`
- `model_name` i `ref` — referencja nullable; unikalność referencji rozważać w obrębie marki, tylko gdy jest znana
- `category`, `movement`, `caliber_type`
- `color`, `strap`
- `is_vintage`, `description`
- `case_diameter_mm`, `thickness_mm`, `lug_to_lug_mm`, `water_resistance_m`
- metadane pomiaru lug-to-lug, np. `measurement_source` i `is_estimated`

`diameterMm` i `caseDiameterMm` należy sprowadzić do jednego pola po rozstrzygnięciu konfliktu danych. Wartości szacowane powinny zachować informację o źródle i estymacji, zamiast być nierozróżnialne od pomiarów.

### `watch_supported_condition`

Relacja wiele-do-wielu dla dopuszczalnych opcji `nowy` i `uzywany`, jeśli obecne `condition` opisuje warianty, które użytkownik może wybrać. Stan konkretnej sztuki zegarka powinien należeć do oferty, a nie do definicji modelu. `vintage` powinno pozostać osobnym atrybutem lub tagiem, nie stanem produktu.

### `price_snapshot`

- `watch_id`, `currency`, `amount`
- `price_type` — kontrolowany słownik, np. MSRP, market, street
- opcjonalne `range_min`, `range_max`
- `observed_at` — data aktualizacji

Pozwala to przechowywać historię cen. Obecne `price` i `pricePln` są identyczne we wszystkich 918 rekordach; należy ustalić jednoznaczną semantykę i nie migrować ich jako dwóch niezależnych kwot.

### `watch_image`

- `watch_id`, `url`, `source`, `is_primary`, opcjonalny tekst alternatywny

Osobna tabela pozwoli przypisać wiele zdjęć do wariantu i przechować ich pochodzenie. Kategorie, mechanizmy, typy cen i warunki powinny korzystać ze stabilnych wartości słownikowych, niezależnych od etykiet interfejsu.

## Brakujące pola

Liczby oznaczają rekordy bez wartości w polu, spośród 918 zegarków. Brak `ref` oznacza brak numeru referencyjnego; pola wymiarów mogą mieć alternatywne pole opisane poniżej.

| Pole | Braki | Wypełnione |
| --- | ---: | ---: |
| `caliberType` | 913 | 5 |
| `imageUrl` | 911 | 7 |
| `ref` | 751 | 167 |
| `caseDiameterMm` | 831 | 87 |
| `lugToLugMm` | 894 | 24 |
| `diameterMm` | 72 | 846 |
| `thicknessMm` | 72 | 846 |
| `lugToLugEstimatedMm` | 24 | 894 |
| `lugToLugSource` | 24 | 894 |

Brak wartości w `lugToLugMm` nie zawsze oznacza brak jakiejkolwiek wartości lug-to-lug: w 894 rekordach występuje `lugToLugEstimatedMm`, a `lugToLugSource` oznacza te wartości jako szacowane. Tę różnicę należy zachować podczas migracji.

Pozostałe pola są wypełnione. Wykryto również problemy spójności, które warto rozstrzygnąć przed dodaniem ograniczeń:

- `pricePln` znajduje się poza podanym `priceRange` w 12 rekordach. Przed naprawą trzeba ustalić, czy zakres i cena opisują tę samą metodę wyceny.
- `traska-summiteer-38` ma `diameterMm: 38.5` i `caseDiameterMm: 38`.
- `category` zawiera równolegle `sportowy` (261 rekordów) i `sport` (3), a także wartość `gada` (265), która wymaga weryfikacji.
- W sześciu rekordach `isVintage` jest prawdziwe, choć tablica `condition` zawiera tylko `uzywany`. W trzech rekordach `condition` zawiera `vintage`, co miesza rodzaj zegarka ze stanem.

## Marki

`data/brands.json` deklaruje `count: 157`, ale zawiera 158 marek. ID i nazwy w samym katalogu są unikalne.

Porównanie nazw po normalizacji wielkości liter, znaków diakrytycznych i interpunkcji wskazuje rozbieżność `Xicorr` w zegarkach wobec `Xiccor` w katalogu. Dwie inne marki z katalogu nie występują w `watches.json`. Różnice zapisu, które normalizacja rozwiązuje, nie powinny tworzyć osobnych rekordów marki; docelowo zegarki powinny wskazywać `brand_id`, a aliasy powinny być jawne.

## Kandydaci na duplikaty

Normalizacja marki i modelu wykazała 37 grup o zbieżnych nazwach. Dwanaście z nich nie ma numeru referencyjnego w żadnym rekordzie grupy. Nie scalano ich automatycznie ani nie uznawano samej zgodności nazw za dowód duplikatu.

Wysoki priorytet ręcznej weryfikacji:

| ID rekordów | Powód podejrzenia | Różnice do sprawdzenia |
| --- | --- | --- |
| `sinn-556i`, `sinn-556-i` | Ten sam model, kolor i główne wymiary | Cena różni się o 100 PLN; brak `ref` |
| `muhle-glashutte-29er-big`, `muhle-29er-big` | Ta sama nazwa, kolor i parametry | Cena różni się o 600 PLN; brak `ref` |
| `grand-seiko-sbgw231-new`, `grand-seiko-sbgw231` | Ta sama nazwa, cena i główne parametry | Drugi rekord ma `ref: SBGW231`, pierwszy nie |
| `formex-essence-39`, `formex-essence-39-cosc` | Ta sama nazwa, kolor, wymiary i cena | Referencja `0333.1.6331.100` występuje tylko w jednym rekordzie |
| `atlantic-seabase-quartz`, `atlantic-seabase-60342` | Ta sama nazwa modelu i kolor | Grubość, wodoszczelność i cena są różne; możliwy inny wariant lub błędne dane |

Przykład grupy, której nie należy scalać wyłącznie na podstawie nazwy: `tissot-seastar-1000-pm80` i `tissot-seastar-1000-p80` mają różne kolory. Podobnie część grup Swatch, Hamilton i Rado reprezentuje różne warianty.

## Bezpieczny plan migracji

1. **Zamrozić punkt odniesienia.** Zachować kopie obu JSON-ów, sumy kontrolne, liczbę rekordów i raport walidacji. Oryginały pozostają źródłem rollbacku.
2. **Uzgodnić semantykę.** Rozstrzygnąć znaczenie ceny i zakresu, `condition`, vintage, kategorii, wymiarów oraz estymowanych pomiarów. Nie uzupełniać braków domysłami.
3. **Przygotować mapowanie.** Zbudować tabelę nazw i aliasów marek oraz jawne mapowanie starych pól do nowych. Każdy stary `id` zachować jako klucz migracyjny.
4. **Załadować do stagingu.** Utworzyć bazę równolegle do JSON-ów, zaimportować dane bez nadpisywania źródeł i zapisać błędy importu oraz rekordy wymagające decyzji. Na tym etapie nie scalać podejrzanych par.
5. **Porównać i naprawić jawnie.** Sprawdzić liczebność, kompletność kluczy, referencje obce, słowniki, zakresy cen i wskazane kolizje. Każdą korektę lub scalenie zapisać w audytowalnym mapowaniu `stare_id -> docelowy_id` wraz z uzasadnieniem.
6. **Przetestować zgodność.** Porównać rekord po rekordzie wartości, które powinny pozostać bez zmian; sprawdzić wyszukiwanie i filtrowanie na reprezentatywnych wariantach. Wymagane kontrole: brak utraconych ID, poprawne referencje do marek, brak niezamierzonych zmian cen i wymiarów oraz jawnie sklasyfikowane rekordy konfliktowe.
7. **Przełączyć etapami.** Najpierw uruchomić odczyt próbny lub eksport zgodny z dotychczasowym formatem JSON. Dopiero po porównaniu wyników przełączyć aplikację, monitorować błędy i zachować możliwość szybkiego powrotu do JSON-ów.
8. **Usunąć stare źródło dopiero po okresie stabilizacji.** Zachować kopie i dziennik migracji zgodnie z polityką projektu; nie usuwać oryginałów w ramach samego importu.

Ten dokument opisuje analizę i plan. Nie wprowadza zmian w danych ani kodzie aplikacji.