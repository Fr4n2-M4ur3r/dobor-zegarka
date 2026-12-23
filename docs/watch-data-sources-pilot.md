# Źródła danych do pilotażowego importu 100 zegarków

**Stan weryfikacji:** 2026-12-23  
**Zakres:** dokumentacja, karty datasetów, licencje i dostępność źródeł. Nie pobierano rekordów produktów ani zdjęć.

## Wniosek

Nie znalazłem publicznego, otwarcie licencjonowanego źródła, które jednocześnie gwarantuje dla 100 konkretnych wariantów: markę i referencję, parametry techniczne, zdjęcie dokładnego wariantu oraz prawo do ponownego użycia tych danych i zdjęć.

**Najlepszy kandydat na źródło pilota:** ustrukturyzowany feed produktowy od jednego autoryzowanego sprzedawcy wielomarkowego, przekazany na podstawie umowy lub pisemnej zgody obejmującej dane i zdjęcia. To jedyna oceniona ścieżka, która może połączyć szeroki wybór marek, SKU/referencję, parametry i legalne użycie zdjęć w jednym źródle. Nie znalazłem publicznego feedu, który można uznać za gotowy do importu; dostępność i prawa trzeba potwierdzić bezpośrednio u dostawcy przed pobraniem próby.

Jeżeli pilotaż musi korzystać wyłącznie z publicznych, otwarcie licencjonowanych danych, rekomendacja jest negatywna: Wikidata ma dobrą licencję, lecz nie gwarantuje kompletności referencji i specyfikacji zegarków; sprawdzone datasety obrazowe nie deklarują licencji.

## Porównanie źródeł

| Źródło | Referencja i wariant | Parametry techniczne | Zdjęcia | Dostęp i licencja | Ocena |
| --- | --- | --- | --- | --- | --- |
| [Oficjalny katalog Tissot](https://www.tissotwatches.com/en-us/collection.html) | Katalog producenta jest punktem odniesienia dla modeli i referencji; obecność pól trzeba sprawdzić dla każdego produktu. | Karty produktów zwykle są właściwym miejscem do weryfikacji wymiarów i mechanizmu; nie zakładać, że każdy model ma te same pola. | Zdjęcia producenta pokazują konkretny wariant, ale nie są przez to otwarcie licencjonowane. | [Warunki Tissot](https://www.tissotwatches.com/en-us/terms-of-use.html), sekcja 4.1: treści są chronione, a kopiowanie i data mining/roboty są ograniczone; dopuszczenie do przeglądania nie jest licencją na hurtowe pobieranie lub publikację. | Najlepszy autorytatywny punkt ręcznej weryfikacji, nie źródło automatycznego importu bez zgody. |
| Katalog/feed autoryzowanego sprzedawcy | Feed może zawierać SKU, numer producenta/referencję i wariant; trzeba potwierdzić, że referencja oznacza dokładną konfigurację kolor/rozmiar, a nie tylko rodzinę. | Dostępność średnicy, grubości, WR, mechanizmu i kalibru zależy od sprzedawcy i marki. Wymaga próbki schematu. | Często dostępny jest URL zdjęcia produktu; sprzedawca musi potwierdzić zgodność zdjęcia z referencją i prawo do użycia w tej aplikacji. | Zwykle dostęp przez feed partnerski/afiliacyjny lub umowę. Nie ma jednej wspólnej licencji dla wszystkich sklepów; autoryzację sprzedawcy należy sprawdzić w oficjalnym locatorze danej marki, a prawa do feedu i zdjęć uzyskać na piśmie. | **Rekomendowany kanał importu**, warunkowo po uzyskaniu feedu i praw. |
| [eBay Browse API](https://developer.ebay.com/api-docs/buy/browse/overview.html) | Dane dotyczą ofert sprzedawców; referencja i item specifics zależą od tego, co wpisał sprzedawca. To nie kanoniczny katalog wariantów. | Tytuł, atrybuty i specyfikacje mogą być niepełne lub niespójne między ofertami. | Oferta może zawierać zdjęcia zegarka, ale fotografia może przedstawiać egzemplarz/listing, nie zatwierdzone zdjęcie dokładnej referencji. | Wymaga dostępu deweloperskiego; użycie danych podlega [umowie API eBay](https://developer.ebay.com/join/api-license-agreement), a nie otwartej licencji datasetu. Dokumentacja była niedostępna dla automatycznego odczytu w tym środowisku (HTTP 403), więc przed użyciem trzeba sprawdzić aktualne warunki i limity w portalu. | Przydatne do wyszukiwania ofert lub podpowiedzi, nie jako główne źródło kanonicznych rekordów. |
| [Wikidata SPARQL](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service) | Referencje i identyfikatory mogą występować jako stwierdzenia encji, ale nie ma gwarancji pokrycia konkretnego wariantu. | Dane są otwarte, lecz specyfikacje zegarkowe, takie jak średnica, grubość, kaliber i WR, nie są gwarantowanym kompletem pól. | Pole obrazu może wskazywać plik Commons, ale zgodność pliku z konkretną referencją wymaga ręcznej weryfikacji. | [Dane strukturalne Wikidata są CC0](https://www.wikidata.org/wiki/Wikidata:Licensing). Licencja danych nie obejmuje automatycznie zewnętrznych obrazów. | Dobre źródło pomocnicze dla nazw/identyfikatorów; niewystarczające samodzielnie na 100 kompletnych modeli. |
| [Wikimedia Commons API](https://www.mediawiki.org/wiki/API:Imageinfo) | Commons nie jest katalogiem modeli ani wiarygodnym źródłem referencji. | Brak spójnego schematu zegarkowych parametrów. | Można znaleźć zdjęcia dokładnych modeli, ale ich identyfikacja nie jest gwarantowana. | [Licencje Commons](https://commons.wikimedia.org/wiki/Commons:Licensing) są przypisane do poszczególnych plików. Trzeba sprawdzić licencję, autora, wymagane oznaczenie i zgodność licencji z użyciem; samo pobranie przez API nie daje praw. | Źródło zdjęć tylko po ręcznym dopasowaniu modelu i kontroli licencji. |
| [Hugging Face: watches_all_brands](https://huggingface.co/datasets/rjaiswal/watches_all_brands) | Publiczne metadane opisują pola tylko jako `text` i `image`; nie potwierdzają osobnego pola referencji. | Nie ma zadeklarowanego schematu pól typu średnica, grubość, WR czy kaliber. Dataset ma 846 przykładów w metadanych. | Wskazany jest obraz, ale brak potwierdzenia praw do zdjęć i dopasowania do dokładnego wariantu. | W metadanych API nie znaleziono pola ani taga licencji; README nie dostarcza wystarczającej informacji o prawach. | Nie importować bez potwierdzenia licencji i pochodzenia od autora. |
| [Hugging Face: watches-dataset](https://huggingface.co/datasets/rjaiswal/watches-dataset) | Tylko `text` i `image`; brak potwierdzonego pola referencji. | Brak jawnego schematu parametrów. Metadane wskazują 186 przykładów. | Obrazy obecne, lecz brak licencji i gwarancji identyfikacji wariantu. | Brak pola/tagu licencji; karta datasetu zawiera informację „More Information needed”. | Nie kwalifikuje się do pilota bez wyjaśnienia praw i schematu. |
| [Hugging Face: watches_chrono24](https://huggingface.co/datasets/noxneural/watches_chrono24) | Niedostępny publicznie do odczytu zawartości; dokładne pole referencji niezweryfikowane. | Niezweryfikowane. | Nazwa datasetu sugeruje treści związane z ofertami, ale nie potwierdza zdjęć dokładnego modelu ani praw do nich. | Metadane wskazują `gated: manual`; nie znaleziono tagu licencji. README wymaga uwierzytelnionego dostępu. Nie pobierano zawartości. | Wykluczyć z publicznego pilota bez dostępu i pisemnej licencji. |
| [API Ninjas](https://api-ninjas.com/api) | Nie potwierdzono endpointu Watches. | Niepotwierdzone. | Niepotwierdzone. | Sprawdzony adres `/api/watches` zwracał HTTP 404 (2026-12-23); nie traktować jako publicznego API zegarków bez aktualnej dokumentacji. | Nie kwalifikuje się na podstawie dostępnych dowodów. |
| [WatchBase](https://watchbase.com/) / [EveryWatch](https://everywatch.com/) | Potencjalne katalogi branżowe; nie potwierdziłem publicznego endpointu ani otwartej licencji. | Wymaga demonstracji próbki i weryfikacji pól. | Prawa do zdjęć wymagają osobnego potwierdzenia. | WatchBase zwrócił HTTP 403 przy sprawdzaniu strony; EveryWatch odpowiada, ale publiczna dokumentacja API/licencji nie została potwierdzona. Traktować jako dostawców wymagających kontaktu i umowy, nie jako publiczny dataset/API. | Możliwy zakup danych, lecz nie kwalifikuje się jako zweryfikowane publiczne źródło. |

**Uwaga o Kaggle:** licencja jest określana osobno dla każdego datasetu. Sama obecność pliku na Kaggle nie oznacza licencji otwartej ani prawa do wtórnego użycia zdjęć. W tym przeglądzie nie znaleziono konkretnego datasetu Kaggle, który jednocześnie deklarowałby zgodną licencję i pola referencji/specyfikacji.

## Rekomendacja i warunki pilota

Poprosić jednego autoryzowanego sprzedawcę wielomarkowego o **feed produktowy dla 100 wariantów**, najlepiej CSV/JSON/XML wraz z identyfikatorem produktu i pochodzeniem każdego pola. Feed powinien być źródłem importu; katalog producenta służyłby do kontroli referencji i specyfikacji, nie do automatycznego kopiowania jego treści.

Przed przyjęciem próby należy uzyskać:

1. Potwierdzenie, że feed zawiera referencję producenta dla wariantu, nie tylko rodzinę lub SKU sklepu.
2. Próbkę pól: brand, model, ref, kolor, średnica, grubość, L2L (z oznaczeniem źródła/estymacji), WR, mechanizm/kaliber i cena z walutą/datą.
3. Osobne potwierdzenie prawa do przechowywania i wyświetlania zdjęć, w tym miniatur, oraz czy URL może być cache’owany/lokalnie przetwarzany.
4. Warunki aktualizacji, retencji i usuwania wycofanych produktów; informację, czy wolno zachować dane po zakończeniu umowy.
5. Zestaw 10 testowych rekordów z URL-em źródłowym, zanim zostanie przekazane pełne 100.

Próbkę należy najpierw wprowadzić do istniejącego stagingu jako `source`, porównać po znormalizowanej marce i referencji, a dopiero przy braku referencji użyć marki/modelu/koloru/wymiarów. Warianty bez jednoznacznej referencji i zdjęcia dokładnego modelu powinny pozostać `needs_review`; nie kopiować zdjęć z producenta ani marketplace’u bez wyraźnej zgody/licencji.

## Podstawa i ograniczenia

- Sprawdzono strony licencyjne Wikidata i Commons, katalog i warunki Tissot oraz publiczne metadane API Hugging Face.
- Metadane datasetów nie są dowodem poprawności rekordów. Nie otwierano plików Parquet, nie wykonywano zapytań zwracających produkty i nie pobierano zdjęć.
- Dostępność strony, API i treści może się zmienić; przed importem trzeba ponownie sprawdzić warunki oraz prawa do każdego źródła.
- To ocena techniczna źródeł, nie porada prawna.