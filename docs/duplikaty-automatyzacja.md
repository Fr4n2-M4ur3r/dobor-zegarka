# Automatyzacja duplikatow modeli

Skrypt: `scripts/find_duplicates.py` (tylko biblioteka standardowa Pythona).
Workflow: `.github/workflows/duplicate-candidates.yml`.

Cel: wykrywanie duplikatow ma robic GitHub, a nie Cezary ani Copilot,
zeby nie nadwyrezac limitu Muse. Cezary i Sebastian wchodza dopiero
przy decyzji, czy grupe scalic, zostawic jako osobne warianty, czy
poprawic referencje.

## Co robi

- Czyta wygenerowany katalog
  (`data/generated-watch-catalog/watches-*.json`) i grupuje rekordy
  o tej samej znormalizowanej marce i referencji: male litery, bez
  znakow diakrytycznych i interpunkcji, wiec np. `103.079` i `103079`
  trafiaja do jednej grupy.
- Grupa kandydatow to co najmniej dwa rozne `id` tej samej marki
  i referencji. Raport pokazuje dla kazdego rekordu id, model, kolor,
  srednice i cene oraz liste pol, ktorymi rekordy sie roznia - to
  pomaga odroznic prawdziwy duplikat od osobnych wariantow.
- Rekordy bez referencji i z referencja-zastepnikiem (`N/A` itp.)
  sa pomijane i tylko zliczane: zastepnik nie identyfikuje modelu.
  Rekordy z robocza referencja (`refWorkingName`, nazwa modelu zamiast
  kodu producenta) sa oznaczane w raporcie.
- Grupy juz rozstrzygniete decyzja Sebastiana trafiaja do osobnej
  sekcji "Znane i rozstrzygniete" i nie wracaja jako nowi kandydaci.
  Obecnie: Traska Venturer GMT `4217` (zwykly i Meteorite Original -
  2026 edition zostaja osobno, decyzja z 2026-12-31).
- Wynik: artefakt `duplicate-candidates` z `kandydaci.json`
  i `kandydaci.md`, retencja 90 dni, podsumowanie takze w
  `$GITHUB_STEP_SUMMARY`. Przebieg w poniedzialek 07:47 UTC oraz
  recznie przez `workflow_dispatch`.

## Czego nie robi

- Niczego nie scala, nie usuwa i nie zmienia w katalogu; workflow ma
  `permissions: contents: read` i niczego nie commituje ani nie pushuje.
- Nie wykonuje zapytan sieciowych: skan jest lokalny na danych repo,
  wiec nie ma limitow zapytan jak przy automatyzacjach cenowych.
  Jedyny limit to 200 grup w raporcie (nadwyzka jest zliczana
  i oznaczana jako przyciecie listy).
- Nie wykrywa duplikatow o roznych referencjach (np. ten sam model
  pod dwoma kodami producenta) ani bledow w nazwach modeli - to nadal
  wymaga przegladu czlowieka albo osobnej reguly.

## Stan przy wdrozeniu

Przeglad katalogu z 2027-01-01 (6593 modele, 297 marek): zero nowych
kandydatow, jedna znana grupa Traski, 330 rekordow pominietych bez
referencji albo z zastepnikiem. Automatyzacja pilnuje, zeby po
kolejnych importach i premierach duplikaty nie wracaly po cichu.
