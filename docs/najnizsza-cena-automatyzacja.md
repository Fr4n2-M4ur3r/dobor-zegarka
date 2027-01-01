# Automatyzacja najnizszej ceny nowego

Skrypt: `scripts/find_lowest_new.py` (tylko biblioteka standardowa Pythona).
Workflow: `.github/workflows/lowest-new-candidates.yml`.

Cel: zbieranie cen nowych zegarkow z polskich sklepow ma robic GitHub,
a nie Cezary, zeby nie nadwyrezac jego limitu. Cezary i Sebastian
wchodza dopiero przy akceptacji kandydatow.

## Co robi

- Bierze modele z wygenerowanego katalogu, ktorych jeszcze nie ma
  w `data/lowest-new.json` (pilot: 100 modeli sprawdzonych,
  58 z oferta). Pomija vintage, modele tylko uzywane i bez referencji.
  Kolejnosc: najpierw modele kuratorowane (`watches.json`), potem
  tansze wedlug znanej ceny katalogowej - takie najczesciej maja
  oferte w polskich sklepach.
- Paczka na przebieg: budzet 30 zapytan, na model 2 wyszukiwania
  w sklepach, a strony ofert weryfikowane z pozostalego budzetu
  (najpierw pierwsza oferta kazdego modelu, potem drugie), czyli
  10 modeli. Paczka rotuje co 3 dni, wiec przebiegi wtorkowe
  i piatkowe ida po kolejnych modelach; `--chunk N` wymusza
  konkretna paczke.
- Odkrywanie ofert: wyszukiwarki sklepow z pilota najnizszej ceny
  (Westwatches.pl, Zegarki.pl, Tayma.pl, CrazyTime.pl, Zegarownia.pl,
  Zegarmistrz.com; szablony adresow w skrypcie, sprawdzone 2027-01-01).
  Para sklepow rotuje co paczke, wiec kolejne przebiegi pytaja inne
  sklepy, a kandydaci z roznych przebiegow lacza sie przy akceptacji
  w najnizsza cene. Z wynikow wyszukiwarki sklepu zostaja tylko
  adresy produktow zawierajace referencje (w URL albo tekscie linku),
  maks. jedna oferta na sklep. Wyszukiwarka internetowa nie jest
  uzywana: blokowala zapytania skryptu w probie z 2027-01-01.
- Weryfikacja oferty na stronie sklepu, bez zgadywania: cena
  wylacznie z JSON-LD `Product.offers.price` (Offer.price) przy
  zgodnym SKU/MPN albo referencji w nazwie produktu. Oferty
  niedostepne (OutOfStock/SoldOut/Discontinued) sa odrzucane,
  BackOrder i PreOrder zostaja, tak jak w pilocie. Waluty inne
  niz PLN przeliczane kursami NBP z `data/rates.json`; waluta
  bez kursu = oferta odrzucona. Brak JSON-LD albo niezgodne SKU
  trafiaja do sekcji "Niezweryfikowane", nie do kandydatow.
- Deduplikacja wzgledem bazy: oferta juz znana (`data/lowest-new.json`
  albo migawki retail/dealer w `data/prices.json`) w tej samej lub
  nizszej cenie nie jest nowym kandydatem; spadek ceny ponizej
  znanej jest. W obrebie przebiegu ten sam URL liczy sie raz,
  z najnizsza cena.
- Kandydat zawiera wpis w formacie `data/lowest-new.json`
  (`watchId`, `ref`, `checkedAt`, `offers`) gotowy do dopisania
  po akceptacji oraz liste sprawdzonych modeli bez oferty - te
  mozna dopisac jako sprawdzone (`offers: []`), zeby kolejka
  szla dalej i modele sie nie powtarzaly.

## Automatyzacja GitHub Actions

- Harmonogram: wtorek i piatek 07:29 UTC oraz reczne uruchomienie
  (`workflow_dispatch`, zakladka Actions w repo). Inne dni niz
  promocje (poniedzialek i czwartek) i premiery (poniedzialek),
  zeby przebiegi nie obciazaly sklepow naraz.
- Limity jak przy promocjach: maks. 30 zapytan na przebieg,
  timeout 30 s, przerwa 2 s miedzy zapytaniami, 1 ponowienie tylko
  dla bledow przejsciowych (siec, HTTP 429, 5xx), limit strony 2 MB,
  timeout zadania 10 min.
- Wynik: artefakt `lowest-new-candidates` z `kandydaci.json`
  i `kandydaci.md` (retencja 90 dni) oraz podsumowanie przebiegu
  w zakladce Actions.
- **Bez automatycznego wdrozenia:** workflow ma tylko
  `permissions: contents: read`, niczego nie commituje ani nie
  pushuje i nie zmienia danych katalogu. Kandydaci czekaja na
  akceptacje Sebastiana; dopiero zaakceptowane wpisy trafiaja
  do `data/lowest-new.json` patchem.
- Blad jednego sklepu albo wyszukiwarki (blokada, timeout) trafia
  do raportu i nie wywraca calego przebiegu (`--ci`); `--strict`
  przywraca kod wyjscia 1 przy bledach, np. do recznej diagnostyki.

Reczne uruchomienie lokalnie, tak jak w CI:

```bash
python3 scripts/find_lowest_new.py --ci --max-requests 30 \
  --output lowest-new-candidates/kandydaci.json \
  --report-md lowest-new-candidates/kandydaci.md
```

## Ograniczenia i rozszerzanie

- Tempo jest swiadomie wolne: 10 modeli na przebieg, 20 tygodniowo,
  przy ok. 6150 modelach jeszcze niesprawdzonych (481 kuratorowanych
  na poczatku kolejki). To uzupelnienie bazy w tle, nie masowe
  zbieranie; szybsze tempo = podniesienie `--max-requests`
  w workflow albo dodatkowy dzien harmonogramu, decyzja Sebastiana.
- Wyszukiwarka sklepu moze nie zwrocic oferty, ktora sklep faktycznie
  ma, albo zwrocic strone kategorii zamiast produktu - dlatego kazda
  oferta jest weryfikowana na stronie sklepu, a brak wyniku jest
  raportowany jako "bez oferty", nie jako brak w sklepach w ogole.
  Jeden przebieg pyta tylko pare sklepow, wiec "najnizsza" z jednego
  przebiegu to najnizsza sposrod zweryfikowanych ofert tej pary;
  pelny obraz daje dopiero kilka przebiegow i akceptacja.
- Cena tylko z JSON-LD: sklep bez danych strukturalnych nie da
  kandydata, nawet jesli cena jest widoczna w tekscie. To celowe -
  pilot pokazal, ze cena z tekstu lapie kwoty typu "do 200 zl"
  zamiast ceny zegarka.
- Rozszerzanie: nowy sklep = szablon wyszukiwarki w `SHOP_SEARCH`
  w skrypcie, z testem w `tests/test_find_lowest_new.py`. Sklepy
  z pilota bez szablonu (m.in. Zegarek.net, najwiekszy w pilocie)
  nie sa jeszcze pytane, bo ich wyszukiwarka nie ma prostego
  adresu zapytania.
