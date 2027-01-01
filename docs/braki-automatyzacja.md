# Automatyzacja braków koloru i paska

Workflow `missing-fields-candidates.yml` w środę i sobotę o 07:37 UTC
(oraz ręcznie przez `workflow_dispatch`) sprawdza kolejną paczkę modeli
z brakiem koloru tarczy i/lub paska. Wynik to artefakt
`missing-fields-candidates` (`kandydaci.json` + `kandydaci.md`, retencja
90 dni) do ręcznej akceptacji Sebastiana. Workflow ma tylko
`permissions: contents: read`: niczego nie commituje, nie pushuje ani
nie wdraża do katalogu.

## Jak działa skrypt

`scripts/find_missing_fields.py` (tylko biblioteka standardowa):

- Kolejka: modele z wygenerowanego katalogu z brakiem `color` i/lub
  `strap`, z referencją i znanym linkiem źródłowym. Modele skeleton bez
  koloru tarczy są pomijane — brak jest tam celowy. Najpierw modele ze
  stroną producenta/dealera zapisaną w migawkach cen, potem pozostałe
  strony źródłowe rekordów.
- Paczka: maks. 30 zapytań na przebieg, rotacja co 3 dni, timeout 30 s,
  przerwa 2 s, 1 ponowienie dla błędów przejściowych (429/5xx/sieć),
  limit strony 2 MB.
- Weryfikacja bez zgadywania: referencja modelu musi wystąpić na
  stronie, a wartość pochodzi wyłącznie z jawnego pola — JSON-LD
  `Product.color` / `Product.material` albo etykiety typu
  „Dial colour: …”, „Strap: …”, „Kolor tarczy: …”, „Pasek: …”.
  Nazwa modelu i zdjęcie nie są źródłem wartości.
- Wartości są mapowane na słownik katalogu (kolor: czarny, niebieski,
  …; pasek: skora, bransoleta, guma, nato, pasek). Niemapowalne wartości
  nie stają się kandydatami.
- Deduplikacja: jeden kandydat na model i pole; pola już uzupełnione
  w katalogu nie wracają do kolejki.

## Ograniczenia

Większość modeli z brakami to importy, których jedyny zapisany link to
strona źródłowa rekordu, a nie strona producenta — uzysk będzie niski
i to uzupełnianie w tle, nie masowe zbieranie. Kandydat zawsze pokazuje
dowód (cytowane pole) i adres źródła, żeby akceptacja była szybka.
