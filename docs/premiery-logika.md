# Zaciąganie premierowych modeli marek — logika pilota (2026-12-31)

Pilot: 20 grudniowych premier 2026, patch `premiery.txt`, baza origin/main cache v94,
katalog 6573 → 6593 modeli, marki 286 → 297 (11 nowych), migawki cen 2663 → 2682
(19 cen producentów; A. Lange & Söhne Odysseus Platinum ma cenę na zapytanie,
więc `priceStatus: not_published` i brak migawki).

## Źródła
- Kandydatów wybieramy z grudniowych zestawień premier (prasa zegarkowa, agregatory
  premier), ale **dane i ceny wpisujemy wyłącznie ze stron producentów**.
- Model bez oficjalnej strony producenta (np. kolaboracja retailerowa Squale 2001
  Burgundy) nie wchodzi do paczki; ląduje na liście rozjazdów.
- Data premiery: preferujemy komunikat producenta z datą grudniową; gdy strona
  producenta daty nie podaje, grudniowy kontekst musi wynikać z zestawienia premier
  i jest odnotowany w rozjazdach. Modele spoza grudnia (premiery listopadowe,
  styczniowe, hands-ony starszych modeli) odrzucamy.

## Dobór marek
- Mieszanka marek obecnych w katalogu i nowych; nowe marki dopisujemy do
  `data/brands.json` (id = slug nazwy).
- Jeden wariant na model (kolor/pasek) — ten z najniższą ceną producenta, chyba że
  wariant jest istotą premiery; pozostałe warianty na liście rozjazdów.
- Bez zdjęć modeli — typograficzne placeholdery jak w całym katalogu.

## Deduplikacja
- Przed dodaniem sprawdzamy cały wygenerowany katalog (6573 rekordy) po marce,
  nazwie modelu i referencji; żaden z 20 modeli nie występował wcześniej.
- Brak numerycznej referencji u producenta = w polu `ref` nazwa modelu
  (jak przy Clemence/Arken), odnotowane w rozjazdach.

## Pola i ceny
- Komplet pól dostępnych u producenta: kategoria, mechanizm, kaliber, kolor,
  pasek, średnica, grubość, lug-to-lug, WR, materiał koperty, opis, `sourceUrl`,
  `productionYear: 2026`. Pola niepodane przez producenta zostają puste —
  nie zgadujemy (np. lug-to-lug Nezumi/Ball/Lange, kaliber Furlan Marri).
- Sprzeczne dane producenta (lug-to-lug CiRCULA 32 vs 32,5 mm) = pole puste
  + wpis w rozjazdach.
- Cena: migawka w `data/prices.json` ze źródłem „[Marka] (producent)”, URL-em
  i datą sprawdzenia; status VAT w notatce migawki — cena bez VAT oznaczona
  wprost, VAT zależny od kraju też. Przeliczenie na PLN kursem NBP z
  `data/rates.json` (tabela 252/A/NBP/2026 z 2026-12-30).
- Nowa waluta pilota: NZD (Draken) — dopisana do `data/rates.json`
  (2,2402 zł, tabela 252/A/NBP/2026) i do `CODES` w `scripts/update_rates.py`,
  żeby cotygodniowa aktualizacja kursów jej nie usuwała.
- Cena preorderowa/launch oznaczona w notatce wraz z ceną regularną, jeśli
  producent ją podaje (Tusenö, Ball).

## Koszt pilota
- Research: 25 kandydatów zweryfikowanych u producentów w 6 paczkach,
  5 odrzuconych (retailer-only, premiera poza grudniem, brak strony producenta),
  20 dodanych. Najdroższy etap to weryfikacja dat i statusu VAT, nie sam wpis.
- Skalowanie: paczki po 20 modeli miesięcznie są realistyczne; przy większej
  skali najpierw automatyczna lista kandydatów z zestawień premier, potem
  ręczna weryfikacja u producentów tylko dla wybranych.
