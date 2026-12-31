#!/usr/bin/env python3
"""Deterministic, provenance-aware enrichment of watch catalog records.

The functions in this module only fill missing canonical fields from data that
is already present in a record (caliber, collection, model name, dimensions,
production year).  They deliberately do not invent prices, thickness or other
facts that cannot be derived safely.  Every derived field is recorded in
``dataProvenance`` so the UI and future imports can distinguish source data
from a rule-based derivation.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any


CANONICAL_MOVEMENTS = {
    "manualny": "mechaniczny",
    "manual": "mechaniczny",
    "hand-wound": "mechaniczny",
    "handwound": "mechaniczny",
    "solarny": "kwarc_solarny",
    "solar": "kwarc_solarny",
    "quartz": "kwarc",
    "automatic": "automatyczny",
}

CANONICAL_CATEGORIES = {
    "sport": "sportowy",
    "sports": "sportowy",
    "dress": "garniturowy",
    "everyday": "gada",
    "codzienny": "gada",
    "tool watch": "toolwatch",
    "tool-watch": "toolwatch",
}

# Brands already marked as microbrands in the curated part of the catalog.
MICROBRANDS = {
    "anordain",
    "autodromo",
    "baltic",
    "balticus",
    "blonie",
    "brew",
    "christopher ward",
    "dan henry",
    "direnzo",
    "echo neutra",
    "farer",
    "formex",
    "furlan marri",
    "g gerlach",
    "halios",
    "henry archer",
    "holthinrichs",
    "kurono tokyo",
    "laventure",
    "lorier",
    "maen",
    "ming",
    "monta",
    "nodus",
    "oak oscar",
    "out of order",
    "rze",
    "sartory billard",
    "serica",
    "spinnaker",
    "sternglas",
    "studio underdog",
    "traska",
    "unimatic",
    "venezianico",
    "vero",
    "vratislavia conceptum",
    "xicorr",
    "yema",
    "zelos",
}

COMPLETENESS_FIELDS = (
    "brand",
    "model",
    "ref",
    "category",
    "movement",
    "color",
    "strap",
    "condition",
    "desc",
    "diameterMm",
    "thicknessMm",
    "waterResistanceM",
    "pricePln",
)


def _fold(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    # Polish ł does not decompose under NFD.
    return re.sub(r"\s+", " ", text.lower().replace("ł", "l")).strip()


def _is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []


def _set_derived(
    record: dict[str, Any],
    field: str,
    value: Any,
    basis: str,
    confidence: str = "high",
) -> bool:
    if value is None or not _is_missing(record.get(field)):
        return False
    record[field] = value
    provenance = record.setdefault("dataProvenance", {})
    if isinstance(provenance, dict):
        provenance[field] = {
            "source": "derived",
            "basis": basis,
            "confidence": confidence,
        }
    return True


def _canonicalize(record: dict[str, Any]) -> None:
    movement = _fold(record.get("movement")).replace(" ", "_")
    if movement in CANONICAL_MOVEMENTS:
        record["movement"] = CANONICAL_MOVEMENTS[movement]
    category = _fold(record.get("category"))
    if category in CANONICAL_CATEGORIES:
        record["category"] = CANONICAL_CATEGORIES[category]


def derive_movement(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return (movement, basis) using only high-confidence caliber signals."""
    brand = _fold(record.get("brand"))
    collection = _fold(record.get("collectionFamily"))
    model = _fold(record.get("model"))
    caliber = _fold(record.get("caliberType"))
    text = " ".join((brand, collection, model, caliber))

    if re.search(r"\b(eco-drive|tough solar|solar)\b", text):
        return "kwarc_solarny", "caliberType/model"
    if re.search(r"\b(quartz|kwarc)\b", caliber):
        return "kwarc", "caliberType"
    if brand in {"casio", "g-shock"} or "g-shock" in text:
        return "kwarc", "brand/collectionFamily"
    if re.search(
        r"\b(ronda|eta (?:caliber )?(?:g10|f0[468]|e01)|"
        r"miyota (?:caliber )?(?:0s|1l|2\d{3}|gl|js|6s)|"
        r"seiko (?:caliber )?(?:7t|v1|4t|6t)|casio caliber|"
        r"time module (?:caliber )?(?:vk|vd)|eta (?:caliber )?980|"
        r"frederique constant (?:caliber )?fc-200)",
        caliber,
    ):
        return "kwarc", "caliberType"

    if re.search(r"\b(manual|hand[- ]wound|handwound)\b", caliber):
        return "mechaniczny", "caliberType"
    if re.search(
        r"(eta (?:caliber )?(?:649[78]|7001)|unitas|peseux 7001|"
        r"sellita (?:caliber )?sw210|nomos.*\balpha\b|\balpha caliber\b|"
        r"seagull st36|\bst36\b|miyota (?:caliber )?8n24|"
        r"la joux-perret (?:caliber )?l121|sellita (?:caliber )?sw261)",
        caliber,
    ):
        return "mechaniczny", "caliberType"

    if re.search(r"\bautomatic\b", caliber):
        return "automatyczny", "caliberType"
    if re.search(
        r"(eta (?:caliber )?(?:2824|283[46]|289[24]|775[013]|c07|a31)|"
        r"valjoux 775|sellita (?:caliber )?sw(?:200|220|240|260|288|300|330|500)|"
        r"miyota (?:caliber )?(?:82|83|90|91)|sistem51|powermatic|co-axial|"
        r"soprod (?:caliber )?p024|la joux-perret (?:caliber )?g100|"
        r"oris (?:caliber )?oris 400|el primero|"
        r"(?:caliber|calibre) (?:nh3[589]|nh7[02]|4r3[569]|6r[13][59]|8l35)|"
        r"time module (?:caliber )?nh|seiko (?:caliber )?(?:4r|6r|8l)|"
        r"rolex (?:caliber )?(?:3135|3235|4130|9001)|"
        r"breitling (?:caliber )?caliber 13|tag heuer (?:caliber )?calibre heuer 0[12]|"
        r"hublot (?:caliber )?hub12|iwc (?:caliber )?80110|"
        r"blancpain (?:caliber )?1315|bvl 138|gp03300|un-118|"
        r"sw ?200|eta (?:caliber )?(?:2893|2671)|sellita (?:caliber )?sw510|"
        r"longines (?:caliber )?l888|nomos.*duw 3001|rolex (?:caliber )?3130|"
        r"cartier (?:caliber )?049|audemars piguet (?:caliber )?ap (?:2121|4302)|"
        r"bell & ross (?:caliber )?br-cal\.302|bremont (?:caliber )?be-\d+ae|"
        r"pequignet (?:caliber )?calibre royal|jaquet droz (?:caliber )?2663|"
        r"corum (?:caliber )?co ?082)",
        caliber,
    ):
        return "automatyczny", "caliberType"

    # Second stage: curated caliber families that occur frequently in the
    # imported catalog.  These are exact maker/code signals, not guesses from
    # price or brand prestige.  Spring Drive is grouped with automatyczny for
    # filtering because it is a self-winding mechanical movement with
    # electronic regulation.
    if re.search(
        r"(eta (?:caliber )?(?:251\.|e49|f03|f04|f06|f08|g10|980)|"
        r"grand seiko (?:caliber )?9f|omega (?:caliber )?(?:1456|1538|4564)|"
        r"patek philippe (?:caliber )?e15|breitling (?:caliber )?caliber 73|"
        r"junghans (?:caliber )?j645|longines (?:caliber )?l343)",
        caliber,
    ):
        return "kwarc", "caliberType"

    if re.search(
        r"(eta (?:caliber )?(?:2801|2804)|sellita (?:caliber )?sw266|"
        r"nomos.*duw (?:4101|4401)|oris (?:caliber )?oris 11[15]|"
        r"mb&f (?:caliber )?lm(?:2| flyingt| perpetual)|"
        r"piaget (?:caliber )?(?:430p|900p|970p)|"
        r"patek philippe (?:caliber )?(?:215|260|410|430)|"
        r"vacheron constantin (?:caliber )?(?:4400|5300|1400)|"
        r"jaeger-lecoultre (?:caliber )?(?:822|925|943|978)|"
        r"a\. lange.*(?:caliber )?l0(?:51|43|91)|"
        r"parmigiani.*(?:caliber )?pf(?:701|110|111)|"
        r"glashutte original (?:caliber )?03-01|"
        r"panerai (?:caliber )?(?:p\.?3000|p\.?2002|p\.?2003|p\.?2004|p\.?2005)|"
        r"bvl 128|omega (?:caliber )?(?:1861|1863|321)|"
        r"zeitwinkel (?:caliber )?zw0102|czapek (?:caliber )?sxh1|"
        r"leroy (?:caliber )?l51[12]|hamilton (?:caliber )?h-50)",
        caliber,
    ):
        return "mechaniczny", "caliberType"

    if re.search(
        r"(eta (?:caliber )?(?:7754|c01\.211|c51|2893|2671|2000)|"
        r"soprod (?:caliber )?a10|la joux-perret (?:caliber )?g101|"
        r"grand seiko (?:caliber )?(?:9s|9r|9sa)|"
        r"hamilton (?:caliber )?h-(?:10|21|22|31|40)|"
        r"frederique constant (?:caliber )?fc-(?:303|310|330|345|360|775|980)|"
        r"rolex (?:caliber )?\d{4}|tudor (?:caliber )?(?:t601|mt\d+)|"
        r"omega (?:caliber )?(?:1120|2500|8500|8900|9300|9900)|"
        r"longines (?:caliber )?l(?:592|619|633|688|704|888)|"
        r"panerai (?:caliber )?(?:op ii|op iii|p\.?9000|p\.?9001|p\.?9010|p\.?9012)|"
        r"iwc (?:caliber )?(?:80111|30110|32110|35111|37524|69380|8541)|"
        r"hublot (?:caliber )?hub(?:1110|1112|1242|1270|1280)|"
        r"bvl (?:191|193|138|150)|"
        r"chopard (?:caliber )?l\.u\.c (?:96\.|01\.|03\.|04\.)|"
        r"carl f\. bucherer (?:caliber )?cfb (?:1970|1972|1950|1969)|"
        r"bell & ross (?:caliber )?br-cal\.(?:301|321|302|303)|"
        r"bremont (?:caliber )?be-\d+(?:-\d+)?ae|"
        r"ball watch (?:caliber )?rr(?:1103|1402|1601|7309)|"
        r"girard-perregaux (?:caliber )?gp(?:01800|03300|3300|3800)|"
        r"breitling (?:caliber )?caliber (?:01|10|13|17|18|20)|"
        r"tag heuer (?:caliber )?calibre (?:02|5|6|7|8|16|17|18)|"
        r"blancpain (?:caliber )?(?:1150|1315|6651|6654|6939)|"
        r"cartier (?:caliber )?(?:049|1847|1904|9611)|"
        r"muhle glashutte (?:caliber )?mu 94|"
        r"norqain (?:caliber )?nn(?:08|09|20)|"
        r"schwarz etienne (?:caliber )?ase 120|"
        r"corum (?:caliber )?co ?(?:082|390|407)|"
        r"alexandre meerson (?:caliber )?am-4705|"
        r"montblanc (?:caliber )?mb (?:24\.|25\.|29\.20)|"
        r"junghans (?:caliber )?j(?:830|880|890)|"
        r"oris (?:caliber )?oris (?:400|713|733|743|761|771|781)|"
        r"parmigiani.*(?:caliber )?pf(?:331|332|333)|"
        r"glashutte original (?:caliber )?(?:36-01|39-11|49-01|100-14)|"
        r"patek philippe (?:caliber )?(?:240|324|330|350|390|595)|"
        r"vacheron constantin (?:caliber )?(?:2460|2450|5100|5200)|"
        r"jaeger-lecoultre (?:caliber )?(?:770|899|900|956|978)|"
        r"piaget (?:caliber )?(?:880p|1200p|1205p|1270p)|"
        r"breguet (?:caliber )?(?:777|581|591|777a))",
        caliber,
    ):
        return "automatyczny", "caliberType"

    if re.search(r"(stp1-11|j800\.1|j643|damasko.*7750|glycine.*gl293|graham.*g1747|iwc.*8842|nomos.*duw 6101|parmigiani.*pf334|baume.*8120|glashutte original.*100-|carl f\. bucherer.*cfb a1011|ressence.*rocs|universal geneve.*ug-(?:110|200|300)|mb&f.*hm10|schwarz etienne.*tse|louis erard.*7001|anonimo.*sw-300|ralph lauren.*rl300|louis vuitton.*lft023)", caliber):
        return "automatyczny", "caliberType"
    if re.search(r"(landeron 21|moritz grossmann.*100\.1|piaget.*830p|fp journe.*1300|a\. lange.*l911|reservoir.*res\.124|frederique constant.*fc-235)", caliber):
        return "mechaniczny", "caliberType"
    # Description signals: complications that only mechanical movements have.
    if re.search(r"(tourbillon|column wheel|power reserve indicator|minute repeater|perpetual calendar|moonphase|equation of time|sonnerie|fusée|fusee)", caliber):
        return "mechaniczny", "caliberType"
    return None, None


_CATEGORY_RULES: tuple[tuple[str, str, str], ...] = (
    # category, confidence, pattern matched against brand+collection+model+caliber
    (
        "gmt",
        "high",
        r"\b(gmt|dual[- ]time|world ?timer|world ?time|travel time|"
        r"second time zone|twin zone|time ?zone|druga strefa czasowa)\b",
    ),
    ("smartwatch", "high", r"\b(smartwatch|smart watch)\b"),
    (
        "chronograf",
        "high",
        r"\b(chronographs?|chronographe|chronograf|speedmaster|daytona|el primero)\b|"
        r"\bchrono\b(?!master)|chronograph",
    ),
    (
        "diver",
        "high",
        r"\b(diver|divers|diving|dive watch|diving watch|zegarek nurkowy|"
        r"nurkowy|fifty fathoms|submariner|seamaster diver|"
        r"aquaracer|superocean|hydroconquest|prospex divers|turtle|samurai|"
        r"skx|marine master|pelagos|black bay|aquis|doxa sub|sinn u(?:1|50)|"
        r"ocean star|promaster dive|ecozilla)\b",
    ),
    (
        "pilot",
        "high",
        r"\b(pilot|propilot|flieger|fliegeruhr|aviator|aviation|big pilot|"
        r"pilot watch|zegarek lotniczy|lotniczy|type 20|mark (?:xviii|xx|20)|"
        r"navitimer|br-0[123])\b",
    ),
    (
        "field",
        "high",
        r"\b(field|khaki field|expedition|alpinist|venture|bertuc+ci|"
        r"mechanical field|field watch|zegarek polowy|polowy)\b",
    ),
    (
        "garniturowy",
        "high",
        r"\b(tangente|saxonia|patrimony|calatrava|classique|tank|reverso|"
        r"portofino|cellini|clifton|master ultra thin|senator|"
        r"ultra thin|dress watch|zegarek garniturowy|garniturowy|"
        r"bambino|max bill)\b",
    ),
    (
        "diver",
        "medium",
        r"\b(super antarctic|captain cook|marine|sub 300|diving watches)\b",
    ),
    (
        "garniturowy",
        "medium",
        r"\b(l\.u\.c|altiplano|classique|excellence|artelier|jazzmaster|"
        r"ballon blue|ballon bleu|grande seconde|tonda|senator|"
        r"master ultra thin|three-hand models|classic)\b",
    ),
    (
        "gada",
        "medium",
        r"\b(octo|laureato|code 11\.59|overseas|royal oak|nautilus|"
        r"essence|conquest|ballon|odysseus)\b",
    ),
    (
        "sportowy",
        "medium",
        r"\b(5 sports|sports|adventure|legacy machines)\b",
    ),
    (
        "gada",
        "medium",
        r"\b(aqua terra|datejust|oyster perpetual|explorer|santos|constellation|"
        r"spirit|the twelve|prx|tsuyosa|presage|seamaster|railmaster|"
        r"khaki automatic|field automatic)\b",
    ),
    ("chronograf","medium",r"\b(chronograph|chrono|tachymeter)\b"),
    ("diver","medium",r"\b(diver|dive watch|submariner|seamaster 300|planet ocean)\b"),
    ("gmt","medium",r"\b(gmt|worldtimer|dual time)\b"),
    ("pilot","medium",r"\b(pilot|flieger|aviator)\b"),
    ("field","medium",r"\b(field|expedition|scout)\b"),
    ("garniturowy","medium",r"\b(classic|dress|elegance|heritage|tradition)\b"),
    ("luksusowy","medium",r"\b(tourbillon|minute repeater|perpetual calendar|grande complication)\b"),
    ("garniturowy","medium",r"\b(moonphase|skeleton|ultra-thin|slim)\b"),
    ("gada","medium",r"\b(automatic|three hand|time only)\b"),
    (
        "gada",
        "medium",
        r"\b(g-shock|digital|weekender|easy reader|swatch|f-91|a168|"
        r"calculator watch)\b",
    ),
    # --- Additional unambiguous keyword rules (appended after the generic
    # rules above so existing derivations keep their priority).  Only words
    # that name the category itself are used; collection names that would
    # need outside knowledge (Bubble, Metro, Globemaster, ...) stay empty.
    (
        "sportowy",
        "medium",
        r"\b(sport|sports watch|sport watch|sporting|terrasport|grand sport|"
        r"racing|zegarek sportowy|sportowy)\b",
    ),
    (
        "garniturowy",
        "medium",
        r"\b(klassik|classics|klassische|traditionnelle|historiques|"
        r"art deco|annual calendar|equation of time)\b",
    ),
    (
        "luksusowy",
        "medium",
        r"\b(grande sonnerie|sonnerie|zegarek luksusowy|luksusowy)\b",
    ),
    ("gada", "medium", r"\bgada\b"),
    (
        "gada",
        "medium",
        r"\b(everyday watch|zegarek codzienny|codzienny)\b",
    ),
    # --- Known collections whose character is unambiguous (QA 2026-12-30).
    # Matched against brand+collection+model+caliber like the rules above,
    # so more specific complication/diver/chrono rules keep priority.
    (
        "garniturowy",
        "medium",
        r"\b(metro|atum|teutonia|quai des bergues|pavonina|twenty~4|"
        r"master collection|endeavour|manero|historiador|vingt-8|"
        r"tudor 1926|1926|ballade|globemaster|baroncelli|pharo|"
        r"single-hand|eins|akkord|detail|type 1|roma)\b",
    ),
    (
        "gada",
        "medium",
        r"\b(commander|polerouter|contemporary|spring drive|ventura|"
        r"polo|bubble|p-series|m-series|instruments|royale titane|"
        r"d-series|x-series|39mm midsize|sledge|navy watches)\b",
    ),
    (
        "luksusowy",
        "medium",
        r"\b(horological machines?|legacy machines|gravity|"
        r"grande complication|imperial tourbillon)\b",
    ),
    (
        "sportowy",
        "medium",
        r"\b(mudmaster|rangeman|frogman|gulfmaster|pro trek|"
        r"ocean star|promaster|seiko 5|5 sports)\b",
    ),
    (
        "field",
        "medium",
        r"\b(khaki|murph|scout|expedition north|alpinist)\b",
    ),
    # --- Kolejne jednoznaczne kolekcje (trio 2026-12-30). Tylko nazwy,
    # ktorych charakter nie budzi watpliwosci; chrono/diver/GMT wyzej
    # zachowuja pierwszenstwo dla wariantow z komplikacja.
    (
        "garniturowy",
        "medium",
        r"\b(lange 1|arkade|rotonde de cartier|le locle|linea|purist|"
        r"kalpa|emperador|royal collection|1966|manometro classic)\b",
    ),
    (
        "gada",
        "medium",
        r"\b(aquanaut|deckwatch|29er|pioneer|iron walker|transocean|"
        r"carrera date|carrera day date|carrera calibre|carrera quartz|"
        r"maestro|pure)\b",
    ),
    ("diver", "medium", r"\b(f77|okeanos)\b"),
    ("sportowy", "medium", r"\b(manometro|ds-2|ds 2)\b"),
    # Tokeny i kolekcje z analizy brakow (trio): po regulach komplikacji,
    # wiec warianty chrono/GMT/diver zachowuja swoja kategorie.
    ("garniturowy", "medium", r"\bopen heart\b"),
    ("luksusowy", "medium", r"\b(carrousel|jumping hours)\b"),
    (
        "garniturowy",
        "medium",
        r"\b(maestro|lundis bleus|chyros|arceau|metiers d'art|"
        r"cle de cartier|ds prime|rue royale|lady hamilton|villeret|"
        r"cabriolet|mirage|kinetik|form|eichi|golden ellipse|boulton|"
        r"master control|paris royal|minimatik|carree|classima|"
        r"disco volante|avantgarde|1815)\b",
    ),
    (
        "gada",
        "medium",
        r"\b(anomaly|turbulent|engineer ii|roswell|oval|hyperchrome|"
        r"duopod|ingenieur|step one|lab 01|type 3|runwell|ripples|"
        r"ds-1|terrascope)\b",
    ),
    ("sportowy", "medium", r"\b(ds podium|autobahn|prs 516|reservoir cars)\b"),
    (
        "luksusowy",
        "medium",
        r"\b(chronometre contemporain|tambour|opus|logical one|j-class|"
        r"freak|ur-110|skull|simplicity|prestige hms)\b",
    ),
    ("field", "medium", r"\b(pure|safari|1858)\b"),
    ("pilot", "medium", r"\b(martin-baker|prospex sky|boeing)\b"),
    ("diver", "medium", r"\bpre-vendome\b"),
    ("chronograf", "medium", r"\b(sea-gull 1963|strela)\b"),
    # Tokeny z analizy brakow kategorii (2026-12-31): nazwy modeli, ktore
    # jednoznacznie okreslaja charakter, a nie lapia ich reguly powyzej.
    ("chronograf", "medium", r"\b(wright flyer|jaguar e-type)\b"),
    ("pilot", "medium", r"\bbremont\b.*\bu-2\b|\bu-2\b.*\bbremont\b"),
    ("gada", "medium", r"\b(milgauss|air-king)\b"),
    ("garniturowy", "medium", r"\b(cocktail|slimline)\b"),
    ("gmt", "medium", r"\bunion pacific\b"),
    ("gada", "medium", r"\btrainmaster\b"),
)


# Kolekcje (i cale marki) o jednoznacznym charakterze, sprawdzane na samym
# koncu derive_category, po regulach komplikacji, wodoszczelnosci i military.
# Klucz to (marka, kolekcja) po _fold; kolekcja None oznacza cala marke.
# Wpisy domykaja braki kategorii z analizy 2026-12-31 (262 -> 0); kolekcja
# ma pierwszenstwo przed marka (np. Harry Winston Ocean to sportowy, choc
# reszta marki jest garniturowa).
_COLLECTION_CATEGORIES: dict[tuple[str, str | None], str] = {
    ("dietrich", "ot"): "sportowy",
    ("universal geneve", "disco mini"): "garniturowy",
    ("universal geneve", "couture"): "garniturowy",
    ("universal geneve", "signature"): "garniturowy",
    ("roger w. smith", None): "garniturowy",
    ("itay noy", None): "garniturowy",
    ("archimede", "1950's"): "garniturowy",
    ("hublot", "big bang"): "sportowy",
    ("perrelet", "turbine"): "sportowy",
    ("muhle glashutte", "robert muhle"): "garniturowy",
    ("muhle glashutte", "lunova"): "garniturowy",
    ("harry winston", "ocean"): "sportowy",
    ("furlan marri", "three hands"): "garniturowy",
    ("armin strom", "manual"): "garniturowy",
    ("seiko", "mechanical"): "gada",
    ("seiko", "recraft"): "gada",
    ("d. dornbluth & sohn", None): "garniturowy",
    ("gronefeld", None): "garniturowy",
    ("kari voutilainen", None): "garniturowy",
    ("panerai", "luminor"): "diver",
    ("panerai", "radiomir"): "diver",
    ("panerai", "mare nostrum"): "chronograf",
    ("sinn", "frankfurt financial district"): "gada",
    ("jaeger-lecoultre", "master"): "garniturowy",
    ("tissot", "pr 100"): "gada",
    ("tissot", "gentleman"): "gada",
    ("tissot", "flamingo"): "garniturowy",
    ("monta", "atlas"): "gmt",
    ("lorier", "neptune"): "diver",
    ("ressence", "type 5"): "diver",
    ("aonic", "automat"): "gada",
    # Pozostale grupy brakow z tej samej analizy, wg charakteru kolekcji.
    ("akrivia", "ak series"): "garniturowy",
    ("alexandre meerson", "altitude premiere"): "garniturowy",
    ("alexandre meerson", "altitude officer"): "garniturowy",
    ("armand nicolet", "m02"): "garniturowy",
    ("arnold & son", "instrument collection"): "luksusowy",
    ("audemars piguet", "millenary"): "garniturowy",
    ("autodromo", "group b"): "chronograf",
    ("avoirdupois", "force majeure"): "garniturowy",
    ("baume & mercier", "hampton"): "garniturowy",
    ("bereve", None): "garniturowy",
    ("blancpain", "l-evolution"): "sportowy",
    ("borealis", "sea dragon"): "diver",
    ("botta-design", "uno"): "garniturowy",
    ("bremont", "america's cup"): "sportowy",
    ("bremont", "jaguar"): "chronograf",
    ("bremont", "solo"): "gada",
    ("bremont", "special & limited"): "sportowy",
    ("breva", None): "luksusowy",
    ("bvlgari", "assioma"): "gada",
    ("bvlgari", "bulgari bulgari"): "gada",
    ("bvlgari", "diagono scuba"): "diver",
    ("cartier", "calibre de cartier"): "gada",
    ("cartier", "ronde de cartier"): "garniturowy",
    ("certina", "ds"): "gada",
    ("certina", "ds queen"): "garniturowy",
    ("christiaan van der klaauw", None): "luksusowy",
    ("chronotheory & co", "av-98"): "garniturowy",
    ("credor", None): "garniturowy",
    ("d. malchert", "schlossberg"): "garniturowy",
    ("de bethune", "db25"): "garniturowy",
    ("eberhard", "scientigraf"): "field",
    ("frederique constant", "junior"): "garniturowy",
    ("garrick", "portsmouth"): "garniturowy",
    ("giuliano mazzuoli", "carrara"): "garniturowy",
    ("giuliano mazzuoli", "trasmissione meccanica"): "sportowy",
    ("grand seiko", "mechanical"): "gada",
    ("greubel forsey", "art piece"): "luksusowy",
    ("herbelin", "equinoxe"): "garniturowy",
    ("hermes", "cape cod"): "garniturowy",
    ("hermes", "clipper"): "sportowy",
    ("hermes", "etrier"): "garniturowy",
    ("h. moser & cie.", "streamliner"): "gada",
    ("jeanrichard", "1681"): "garniturowy",
    ("kikuchi nakagawa", None): "garniturowy",
    ("kobold", "lynx"): "sportowy",
    ("kollokium", "projekt 01"): "sportowy",
    ("lang & heyne", None): "garniturowy",
    ("laurent ferrier", None): "garniturowy",
    ("lebois & co", "venturist"): "gada",
    ("leroy", "osmior range"): "garniturowy",
    ("linde werdelin", "spido"): "sportowy",
    ("longines", "saint imier"): "garniturowy",
    ("lyrique", "etude"): "garniturowy",
    ("lytt labs", "inception prodigy"): "sportowy",
    ("mb&f", "collaborations"): "luksusowy",
    ("maurice lacroix", "aikon"): "gada",
    ("maximilian busser", "legacy machine"): "luksusowy",
    ("milus", "snow star"): "gada",
    ("minase", "divido"): "gada",
    ("montegrappa", "pirates"): "sportowy",
    ("nomos glashutte", "lambda"): "garniturowy",
    ("ophion", "oph 960"): "garniturowy",
    ("orient", "sun and moon"): "garniturowy",
    ("patek philippe", "gondolo"): "garniturowy",
    ("pheidippides watches", "the porthole"): "sportowy",
    ("philippe dufour", None): "garniturowy",
    ("poljot", "alarm"): "gada",
    ("robot watch", "graphic"): "gada",
    ("romain gauthier", None): "garniturowy",
    ("schofield", "signalman"): "gada",
    ("sevenfriday", "v-series"): "sportowy",
    ("shinola", None): "gada",
    ("smith & sons", "everest"): "field",
    ("speake-marin", "cabinet des mysteres"): "luksusowy",
    ("staudt", None): "garniturowy",
    ("sturmanskie", "gagarin"): "gada",
    ("takano", "chateau nouvelle"): "garniturowy",
    ("toledano & chan", "b/1"): "garniturowy",
    ("tutima", "saxon one"): "gada",
    ("urwerk", None): "luksusowy",
    ("van cleef & arpels", "lady arpels"): "garniturowy",
    ("van cleef & arpels", "pont des amoureux"): "garniturowy",
    ("vianney halter", None): "luksusowy",
    ("weiss watch company", "standard issue"): "field",
}


# Toolwatch: a robust, highly legible instrument watch built for work in
# the field (military, rescue, diving or outdoor duty), not merely a
# sporty or diver-styled watch.  The category is assigned only from an
# unambiguous brand/collection/model signal listed below; a generic
# diver/sport category or high water resistance alone never qualifies.
# Because the signal names the collection itself, it also reclassifies a
# stored category (e.g. a curated Sinn 556 filed as gada); complication
# tags and the water-resistance filter keep the chrono/diver character
# discoverable.  Brands whose whole range is tool watches are listed
# even when the current catalog has no records for them yet.
_TOOLWATCH_BRANDS = {
    "marathon",
    "cwc",
    "luminox",
    "traser",
    "elliot brown",
    "vaer",
    "bertucci",
    "resco",
    "mkii",
    "helm",
}


def derive_toolwatch(record: dict[str, Any]) -> str | None:
    """Return the provenance basis when the record is a toolwatch."""
    brand = _fold(record.get("brand"))
    collection = _fold(record.get("collectionFamily"))
    model = _fold(record.get("model"))
    text = " ".join((brand, collection, model))
    if brand in _TOOLWATCH_BRANDS:
        return "brand/toolwatch"
    if brand == "damasko":
        # Hardened-steel instrument range (DS/DA/DK three-handers and
        # DC chronographs); Sebastian considered toolwatch for the DS30.
        return "brand/toolwatch"
    if brand == "sinn" and (
        collection
        in {"diving watches", "instrument watches", "instrument chronographs"}
        or re.search(
            r"\b(556|856|857|104|144|155|356|103|212|240|836|"
            r"u1|u50|u2|u1000|ezm)\b",
            model,
        )
    ):
        # Classic Timepieces and Frankfurt Financial District stay out.
        return "collectionFamily/model/toolwatch"
    if brand == "hamilton" and re.search(
        r"\bkhaki (?:field|aviation)\b|\bmurph\b", text
    ):
        return "collectionFamily/model/toolwatch"
    if brand == "seiko" and re.search(
        r"\balpinist\b|\b5 sports field\b|\bfield srpg", text
    ):
        return "collectionFamily/model/toolwatch"
    if brand == "citizen" and re.search(r"\b(?:promaster|garrison)\b", text):
        return "collectionFamily/model/toolwatch"
    if brand == "casio" and re.search(
        r"g-?shock|mudmaster|rangeman|frogman|gulfmaster|pro trek|"
        r"\bmr-?g\b|\bmt-?g\b",
        text,
    ):
        return "collectionFamily/model/toolwatch"
    if brand == "victorinox" and "i.n.o.x" in text:
        return "collectionFamily/model/toolwatch"
    if brand == "boldr" and re.search(r"\bventure\b", text):
        return "collectionFamily/model/toolwatch"
    if brand == "timex" and "expedition" in text:
        return "collectionFamily/model/toolwatch"
    if brand == "alba" and re.search(r"\bfield\b", text):
        return "collectionFamily/model/toolwatch"
    if brand == "archimede" and re.search(r"\boutdoor\b", text):
        return "collectionFamily/model/toolwatch"
    if re.search(
        r"\b(?:toolwatch|tool watch|military issue|mil-spec|milspec)\b", text
    ):
        return "collectionFamily/model/toolwatch"
    return None


def derive_seiko_5_sports_gada(record: dict[str, Any]) -> str | None:
    """Seiko 5 Sports (non-Field) is GADA by Sebastian's decision.

    2026-12-30, reviewing the toolwatch borderline cases: the remaining
    groups stay as they are (Unimatic unchanged, field is its own
    category, Sinn Classic Timepieces are not toolwatches, Seiko Prospex
    Divers are divers, non-G-Shock Casio unchanged, Damasko stays
    toolwatch, MR-G/MT-G are G-Shock lines, Promaster Navihawk GPS is a
    toolwatch), but Seiko 5 Sports without "field" is GADA -- everyday
    watches that are hard to wear out.  The Field variant stays a
    toolwatch via derive_toolwatch.
    """
    brand = _fold(record.get("brand"))
    collection = _fold(record.get("collectionFamily"))
    model = _fold(record.get("model"))
    text = " ".join((brand, collection, model))
    if brand == "seiko" and re.search(r"\b5 sports\b", text) and not re.search(
        r"\bfield\b", text
    ):
        return "collectionFamily/model/gada-manualDecision"
    return None


# Explicit category words in a free-text description.  Used only when the
# description names exactly one category; a description mentioning two
# (e.g. "diver w stylu garniturowym") is ambiguous and is ignored.
_DESC_CATEGORY_WORDS = {
    "chronograf": "chronograf",
    "chronograph": "chronograf",
    "diver": "diver",
    "nurkowy": "diver",
    "garniturowy": "garniturowy",
    "dress": "garniturowy",
    "pilot": "pilot",
    "flieger": "pilot",
    "lotniczy": "pilot",
    "polowy": "field",
    "field": "field",
    "sportowy": "sportowy",
    "codzienny": "gada",
    "luksusowy": "luksusowy",
    "gmt": "gmt",
    "smartwatch": "smartwatch",
    "gada": "gada",
    "toolwatch": "toolwatch",
}


def _category_from_desc(record: dict[str, Any]) -> str | None:
    desc = _fold(record.get("desc"))
    if not desc:
        return None
    found = {
        _DESC_CATEGORY_WORDS[word]
        for word in re.findall(r"[a-z]+", desc)
        if word in _DESC_CATEGORY_WORDS
    }
    return found.pop() if len(found) == 1 else None


def derive_category(record: dict[str, Any]) -> tuple[str | None, str | None, str]:
    desc_category = _category_from_desc(record)
    if desc_category:
        return desc_category, "desc", "high"
    text = " ".join(
        _fold(record.get(field))
        for field in ("brand", "collectionFamily", "model", "caliberType")
    )
    for category, confidence, pattern in _CATEGORY_RULES:
        if re.search(pattern, text):
            return category, "collectionFamily/model/caliberType", confidence

    water = record.get("waterResistanceM")
    if isinstance(water, (int, float)) and water >= 200:
        return "diver", "waterResistanceM>=200", "medium"

    # An adjustable additional 12/24-hour hand is a second time zone; a
    # fixed 24-hour hand is only a day/night indicator and does not count.
    # Checked after the water-resistance diver rule so a GMT diver stays a
    # diver.
    if re.search(
        r"additional (?:12|24) hour hand \(adjustable\)",
        _fold(record.get("caliberType")),
    ):
        return "gmt", "caliberType", "medium"

    # "Military" names the category only in the collection or the first
    # model segment; as a later slash segment it is a strap type
    # (e.g. "Volcano Black / Military / Pin").
    military_text = " ".join(
        (
            _fold(record.get("collectionFamily")),
            _fold(record.get("model")).split("/")[0],
        )
    )
    if re.search(r"\b(military|military issue|army watch)\b", military_text):
        return "field", "collectionFamily/model", "medium"

    # Znane kolekcje/marki o jednoznacznym charakterze; dopiero po
    # regulach komplikacji, zeby wariant chrono/GMT/diver zachowal
    # swoja kategorie.
    brand = _fold(record.get("brand"))
    collection = _fold(record.get("collectionFamily"))
    category = _COLLECTION_CATEGORIES.get((brand, collection))
    if category is None:
        category = _COLLECTION_CATEGORIES.get((brand, None))
    if category:
        return category, "collectionFamily", "medium"
    return None, None, "high"


# Complication tags: only unambiguous signals from the model name, the
# collection, the category or a known reference family.  Descriptions are
# deliberately not scanned in general (derived descriptions mention e.g.
# power reserve for plain movements), except for an explicit
# "(super-)compressor" case design stated in a curated description.
_COMPLICATION_RULES: tuple[tuple[str, str], ...] = (
    ("tourbillon", r"\btourbillon\b"),
    ("grand-complication", r"\bgrand complications?\b"),
    ("compressor", r"\b(?:super[- ]?)?compressor\b|\blegend diver\b"),
    (
        "perpetual-calendar",
        r"\bperpetual calendar\b|\bquantieme perpetuel\b",
    ),
    ("annual-calendar", r"\bannual calendar\b"),
    ("equation-of-time", r"\bequation of time\b|\bequation du temps\b"),
    ("minute-repeater", r"\bminute repeater\b|\bsonnerie\b"),
    ("flyback", r"\bfly[- ]?back\b"),
    ("retrograde", r"\bretrograde\b"),
    ("world-time", r"\bworld ?time\b|\bworldtimer\b|\bheure universelle\b"),
    ("moonphase", r"\bmoon ?phase\b"),
    ("power-reserve", r"\bpower reserve\b"),
    ("alarm", r"\balarm\b|\breveil\b"),
    ("gmt", r"\bgmt\b"),
    ("chronograph", r"\bchronograph\b|\bchronograf\b"),
)

# Reference families whose case design is a compressor case even when the
# model name does not say so (Longines Legend Diver).
_COMPRESSOR_REF_PREFIXES = ("l3.774", "l3.764")


def derive_complications(
    record: dict[str, Any],
) -> tuple[list[str], str | None]:
    """Return (tags, basis) from unambiguous name/collection/ref signals."""
    text = " ".join(
        _fold(record.get(field)) for field in ("collectionFamily", "model")
    )
    tags = [tag for tag, pattern in _COMPLICATION_RULES if re.search(pattern, text)]
    basis_parts = ["collectionFamily/model"] if tags else []

    category = _fold(record.get("category"))
    for tag, cat in (("chronograph", "chronograf"), ("gmt", "gmt")):
        if category == cat and tag not in tags:
            tags.append(tag)
            basis_parts.append("category")

    ref = _fold(record.get("ref")).replace(" ", "")
    if "compressor" not in tags and ref.startswith(_COMPRESSOR_REF_PREFIXES):
        tags.append("compressor")
        basis_parts.append("ref")

    if "compressor" not in tags and re.search(
        r"\bsuper[- ]?compressor\b", _fold(record.get("desc"))
    ):
        tags.append("compressor")
        basis_parts.append("desc")

    order = [tag for tag, _ in _COMPLICATION_RULES]
    tags.sort(key=order.index)
    return tags, "/".join(basis_parts) or None


# Finish styles are not complications: skeleton/open-heart describe how the
# movement or dial is exposed, guilloche how the dial is decorated.  They are
# shown as separate chips in the detail modal and are not a filter.
# Guilloche is also accepted from the description: curated descriptions state
# it explicitly ("giloszowana tarcza") and derived descriptions never do.
_FINISH_STYLE_RULES: tuple[tuple[str, str], ...] = (
    ("skeleton", r"\bskeleton\b|\bsquelette\b"),
    ("open-heart", r"\bopen heart\b"),
    ("guilloche", r"\bguilloch\w*\b|\bgilosz\w*\b"),
)


def derive_finish_styles(
    record: dict[str, Any],
) -> tuple[list[str], str | None]:
    """Return (styles, basis) from unambiguous name/collection/desc signals."""
    text = " ".join(
        _fold(record.get(field)) for field in ("collectionFamily", "model")
    )
    tags = [tag for tag, pattern in _FINISH_STYLE_RULES if re.search(pattern, text)]
    for tag in _FINISH_STYLE_OVERRIDES_BY_ID.get(str(record.get("id") or ""), []):
        if tag not in tags:
            tags.append(tag)
    basis_parts = ["collectionFamily/model"] if tags else []

    if "guilloche" not in tags and re.search(
        r"\bguilloch\w*\b|\bgilosz\w*\b", _fold(record.get("desc"))
    ):
        tags.append("guilloche")
        basis_parts.append("desc")

    order = [tag for tag, _ in _FINISH_STYLE_RULES]
    tags.sort(key=order.index)
    return tags, "/".join(basis_parts) or None


_COLOR_WORDS = {
    "black": "czarny",
    "blue": "niebieski",
    "white": "bialy",
    "silver": "srebrny",
    "green": "zielony",
    "grey": "szary",
    "gray": "szary",
    "red": "czerwony",
    "gold": "zloty",
    "beige": "bezowy",
    "cream": "bezowy",
    "orange": "pomaranczowy",
    "brown": "brazowy",
    "burgundy": "burgundowy",
    "pink": "rozowy",
    "purple": "fioletowy",
    "yellow": "zolty",
    "turquoise": "turkusowy",
    "salmon": "rozowy",
    "champagne": "zloty",
    "ivory": "bezowy",
    "creme": "bezowy",
    "navy": "niebieski",
    "olive": "zielony",
    "anthracite": "szary",
    # Unambiguous shade / dial-material words mapped onto the UI taxonomy.
    "eggshell": "bezowy",
    "bordeaux": "burgundowy",
    "chocolate": "brazowy",
    "slate": "szary",
    "graphite": "szary",
    "charcoal": "czarny",
    "teal": "turkusowy",
    "mint": "zielony",
    "lavender": "fioletowy",
    "violet": "fioletowy",
    "onyx": "czarny",
    "malachite": "zielony",
    "panda": "bialy",
    "tiffany": "turkusowy",
    "petroleum": "niebieski",
    "sienna": "brazowy",
    "castagna": "brazowy",
    "salmone": "rozowy",
    "opaline": "bialy",
    "taupe": "brazowy",
}

_MATERIAL_COLOR_PHRASES = (
    "white gold",
    "rose gold",
    "yellow gold",
    "pink gold",
    "red gold",
    "black bay",
    "black ceramic",
    "white ceramic",
)


# Polish dial-colour adjectives (folded, so no diacritics) for explicit
# phrases such as "czarna tarcza" / "tarcza: niebieska".
_PL_DIAL_COLORS = {
    "czarny": "czarny", "czarna": "czarny", "czarne": "czarny",
    "niebieski": "niebieski", "niebieska": "niebieski",
    "bialy": "bialy", "biala": "bialy",
    "srebrny": "srebrny", "srebrna": "srebrny",
    "zielony": "zielony", "zielona": "zielony",
    "szary": "szary", "szara": "szary",
    "czerwony": "czerwony", "czerwona": "czerwony",
    "zloty": "zloty", "zlota": "zloty",
    "bezowy": "bezowy", "bezowa": "bezowy",
    "kremowy": "bezowy", "kremowa": "bezowy",
    "pomaranczowy": "pomaranczowy", "pomaranczowa": "pomaranczowy",
    "brazowy": "brazowy", "brazowa": "brazowy",
    "burgundowy": "burgundowy", "burgundowa": "burgundowy",
    "rozowy": "rozowy", "rozowa": "rozowy",
    "fioletowy": "fioletowy", "fioletowa": "fioletowy",
    "zolty": "zolty", "zolta": "zolty",
    "turkusowy": "turkusowy", "turkusowa": "turkusowy",
}

# Slash segments that describe the strap or the case, never the dial.
_NON_DIAL_SEGMENTS = {
    "bracelet", "alligator", "rubber", "leather", "calf", "croco", "strap",
    "milanese", "mesh", "nato", "pin", "folding", "oyster", "jubilee",
    "tropic", "velcro", "sailcloth", "nylon", "canvas", "fabric", "textile",
    "stainless steel", "titanium", "ceramic", "diamond", "diamonds",
    "sapphire", "platinum", "bronze case", "closed case back",
    "open case back", "skeleton", "openworked",
}


def _dial_phrase_color(text: str) -> str | None:
    """Colour from an explicit dial phrase, e.g. "black dial"/"czarna tarcza".

    Returns None when no phrase is present or when phrases disagree.
    """
    found: set[str] = set()
    words = {**_COLOR_WORDS, **_PL_DIAL_COLORS}
    for match in re.finditer(r"\b([a-z]+)\s+(?:dial|tarcza|cyferblat)\b", text):
        color = words.get(match.group(1))
        if color:
            found.add(color)
    for match in re.finditer(r"\b(?:dial|tarcza|cyferblat)\s*[:\-]?\s*([a-z]+)\b", text):
        color = words.get(match.group(1))
        if color:
            found.add(color)
    return found.pop() if len(found) == 1 else None


# Words that make a slash segment describe the strap, so a colour adjective
# in it is the strap colour, not the dial colour ("Black Strap",
# "Yellow-Brown Matte", "Black Racing", "Military").
_STRAP_SEGMENT_WORDS = {
    "strap", "bracelet", "leather", "rubber", "alligator", "calf", "croco",
    "suede", "nubuck", "nato", "mesh", "milanese", "canvas", "fabric",
    "textile", "nylon", "velcro", "sailcloth", "tropic", "matte", "pin",
    "folding", "buckle", "deployant", "bund", "military", "racing",
    "oyster", "jubilee", "cordura", "silicone",
}


def _segment_colors(segment: str) -> list[str]:
    segment = segment.strip()
    if not segment or segment in _NON_DIAL_SEGMENTS:
        return []
    if _STRAP_SEGMENT_WORDS.intersection(re.findall(r"[a-z]+", segment)):
        return []
    for phrase in _MATERIAL_COLOR_PHRASES:
        segment = segment.replace(phrase, " ")
    colors: list[str] = []
    for word in re.findall(r"[a-z]+", segment):
        # "bronze" is a case material in the first segment, but in a slash
        # segment after the case material it names the dial colour.
        color = "brazowy" if word == "bronze" else _COLOR_WORDS.get(word)
        if color and color not in colors:
            colors.append(color)
    if segment.endswith(" index"):
        # "Silver Index" / "Rose Index" to kolor indeksow, nie tarczy.
        return []
    if segment == "rose":
        # Samodzielny segment "Rose" nazywa kolor tarczy; "rose gold"
        # jako material koperty jest usuwany wyzej i tu nie trafia.
        return ["rozowy"]
    if not colors:
        # Dial-material phrases whose colour is unambiguous in a dial
        # segment; an explicit colour word ("Turquoise Lapis Lazuli",
        # "Black Mother of Pearl") takes precedence over the material.
        if "mother of pearl" in segment or re.search(r"\bmop\b", segment):
            colors.append("bialy")
        elif "lapis lazuli" in segment:
            colors.append("niebieski")
    return colors


# Manual colour decisions by record id.  The Hublot below is a King Gold
# skeleton: "Black" in the model name is the strap/case accent, and
# Sebastian decided the dial colour shown in the UI is gold, so the
# generic model-name rule must not turn it black again on rebuild.
_COLOR_OVERRIDES_BY_ID = {
    "timepiecepedia-hublot-411-ox-1180-rx": "zloty",
    # Sebastian (2026-12-30): openworked dial, silver-turquoise; the
    # turquoise lapis lazuli is an accent/stone, not the dial colour.
    "timepiecepedia-schwarz-etienne-wcf22tse03ss01aa": "srebrny",
}

# Manual finish-style decisions: openworked models whose name does not
# literally say "skeleton".
_FINISH_STYLE_OVERRIDES_BY_ID = {
    "timepiecepedia-schwarz-etienne-wcf22tse03ss01aa": ["skeleton"],
}


def _specific_color(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Colour from brand reference codes and unambiguous model tokens.

    Verified on the colour gaps of 2026-12-31.  Skeleton dials still lose
    the colour later in enrich_watch_record (an accent is not a dial
    colour), and manual decisions still win above this block.
    """
    brand = _fold(record.get("brand"))
    collection = _fold(record.get("collectionFamily"))
    model = _fold(record.get("model"))
    ref = re.sub(r"\s*\(aka:.*$", "", str(record.get("ref") or "")).strip()

    if brand == "orient":
        # Ostatnia litera referencji koduje kolor tarczy (cyfry na koncu
        # to wariant paska/rynku): B czarny, D/L niebieski, S/W bialy,
        # E zielony.
        letters = re.findall(r"[A-Za-z]", ref)
        if letters:
            color = {
                "B": "czarny", "D": "niebieski", "L": "niebieski",
                "S": "bialy", "W": "bialy", "E": "zielony",
            }.get(letters[-1].upper())
            if color:
                return color, "ref"
    if brand == "maurice lacroix":
        # Kod tarczy po kodzie koperty/paska: 430/210 czarny,
        # 110/112/130 srebrny. 330 i FP sa niejednoznaczne i zostaja puste.
        match = re.search(r"-(430|210|110|112|130)(?:-|$)", ref)
        if match:
            return ("czarny" if match.group(1) in {"430", "210"} else "srebrny"), "ref"
    if brand in {"san martin", "steeldive"}:
        if "bauhaus" in model:
            return "bialy", "model"
        if re.search(
            r"\b(submariner|turtle|tuna|willard|batman|pepsi|root beer|"
            r"flieger|explorer|diver|gmt)\b",
            model,
        ):
            return "czarny", "model"
    if brand == "romain jerome":
        return "czarny", "brand"
    if brand == "tutima" and (
        collection in {"grand flieger", "military"}
        or "fliegerchronograph" in model
    ):
        return "czarny", "collectionFamily/model"
    if brand == "piaget" and "full diamond" in model:
        return "srebrny", "model"
    if brand == "breguet":
        # Kod tarczy to segment po materiale koperty, np. 5335BR/42/9W6.
        match = re.search(r"/([0-9A-Z]{2})/", ref.upper())
        if match:
            code = match.group(1)
            if code in {"12", "11", "1E", "15", "42", "1S"}:
                return "srebrny", "ref"
            if code == "29":
                return "bialy", "ref"
            if code == "92":
                return "czarny", "ref"
    if brand == "mido":
        if re.search(r"\.05\d\.", ref):
            return "czarny", "ref"
        if ".031." in ref:
            return "srebrny", "ref"
    if brand == "montblanc" and "orbis terrarum" in model:
        return "niebieski", "model"
    if brand == "van cleef & arpels" and re.search(
        r"\b(nuit|midnight|planetarium)\b", f"{collection} {model}"
    ):
        return "niebieski", "collectionFamily/model"
    if brand == "credor" and re.search(r"\b(eichi|signo)\b", model):
        return "bialy", "model"
    if "black ceramic" in model:
        return "czarny", "model"
    if brand == "hublot" and "white ceramic" in model:
        return "bialy", "model"
    if brand == "hublot" and re.search(r"\bcarbon\b", model):
        return "czarny", "model"
    if "scuba dude" in model:
        return "niebieski", "model"
    if re.search(r"\bnacre\b", model):
        return "bialy", "model"
    if re.search(r"\bverde\b", model):
        return "zielony", "model"
    return None, None


def derive_color(record: dict[str, Any]) -> tuple[str | None, str | None]:
    override = _COLOR_OVERRIDES_BY_ID.get(str(record.get("id") or ""))
    if override:
        return override, "manualDecision"
    # Explicit dial phrases in the description or model name win, and only
    # when they agree with each other.
    for field in ("desc", "model", "collectionFamily"):
        color = _dial_phrase_color(_fold(record.get(field)))
        if color:
            return color, field

    color, basis = _specific_color(record)
    if color:
        return color, basis

    # Model names from the import often look like
    # "Odysseus Honey Gold / Brown / Bracelet": segments after a slash tend
    # to describe case material, dial and strap, in that order, while
    # material phrases must not become dial color.
    model = _fold(record.get("model"))
    for phrase in _MATERIAL_COLOR_PHRASES:
        model = model.replace(phrase, " ")
    segments = [segment.strip() for segment in model.split("/") if segment.strip()]

    if len(segments) >= 2:
        # Look only at the slash segments: the first segment may contain a
        # collection/theme word that is not the dial colour (e.g. "Navy
        # Watch Navy / Stainless Steel / Creme" -> creme dial).  Strap and
        # case segments are dropped; what remains must name one colour.
        found: list[str] = []
        for segment in segments[1:]:
            for color in _segment_colors(segment):
                if color not in found:
                    found.append(color)
        if len(found) == 1:
            return found[0], "model"
        if len(found) > 1:
            return None, None
        # No colour in the slash segments: fall through to the whole name.

    # Dial-material phrases in the whole name (explicit colour words above
    # already had their chance in the slash segments).
    for phrase, color in (
        ("midnight planetarium", "niebieski"),
        ("ice bang", "bialy"),
        ("all black", "czarny"),
        ("mother of pearl", "bialy"),
        ("lapis lazuli", "niebieski"),
        ("lapis lazulli", "niebieski"),
        ("aventurine", "niebieski"),
        ("tiger's eye", "brazowy"),
        ("tigers eye", "brazowy"),
    ):
        if phrase in model:
            return color, "model"

    found = []
    for word in re.findall(r"[a-z]+", model):
        color = _COLOR_WORDS.get(word)
        if color and color not in found:
            found.append(color)
    if len(found) == 1:
        return found[0], "model"
    return None, None


# Strap signals, by canonical strap value.  Patterns are matched against the
# folded model name and description.  A record is only filled when exactly
# one specific signal is present; two different materials (e.g. "Calf NATO",
# "Leather Rubber", "3 paski/bransoleta w zestawie") are ambiguous and stay
# empty.  The generic "pasek" (a strap of unspecified material) is used only
# when no specific material is named.
_STRAP_SIGNALS: tuple[tuple[str, str], ...] = (
    ("nato", r"\bnato\b"),
    (
        "bransoleta",
        r"\b(bracelet|mesh|milanese|beads[- ]of[- ]rice|flat[- ]link|"
        r"bonklip|bransolet\w*)\b|"
        r"\b(oyster|jubilee|president) bracelet\b",
    ),
    (
        "skora",
        r"\b(leather|alligator|crocodile|croco|calfskin|calf|suede|nubuck|"
        r"cordovan|skorzan\w*|skory|skora)\b|"
        r"\b(ostrich|lizard|python|stingray|galuchat|sharkskin) strap\b|"
        r"\bbund strap\b",
    ),
    (
        "guma",
        r"\b(rubber|silicone|caoutchouc|fkm|gumow\w*|gumy|guma)\b|"
        r"\btropic strap\b|\b(polyurethane|resin) (?:strap|band)\b",
    ),
    (
        "pasek",
        r"\b(fabric|canvas|textile|cordura|nylon|sailcloth|velcro|perlon|"
        r"kevlar|denim|tweed|materialow\w*|tekstyln\w*|nylonow\w*|"
        r"plocienn\w*)\b",
    ),
)

# Slash segments that name the strap type on their own, e.g.
# "Datejust ... / Jubilee / Silver" or "... / Black / Tropic".  The same
# word in the first segment is a model/collection name ("Oyster Perpetual",
# "Golden Jubilee", "Tropical" dial) and does not count.
_STRAP_SEGMENTS = {
    "oyster": "bransoleta",
    "jubilee": "bransoleta",
    "president": "bransoleta",
    "beads of rice": "bransoleta",
    "flat link": "bransoleta",
    "croco": "skora",
    "bund": "skora",
    "ostrich": "skora",
    "lizard": "skora",
    "python": "skora",
    "tropic": "guma",
    "velcro": "pasek",
    "sailcloth": "pasek",
    "nylon": "pasek",
    "military": "pasek",
    "satin": "pasek",
    "buffalo": "skora",
    "barenia": "skora",
    "fagliano": "skora",
}


# Kolekcje bez wersji na bransolecie (albo bez wersji na pasku), zweryfikowane
# na brakach 2026-12-30. Klucze to (marka, kolekcja) po _fold.
_COLLECTION_STRAPS: dict[tuple[str, str], str] = {
    ("mb&f", "legacy machines"): "pasek",
    ("mb&f", "horological machines"): "pasek",
    ("mb&f", "horological machine"): "pasek",
    ("mb&f", "horological machine x"): "pasek",
    ("mb&f", "collaborations"): "pasek",
    ("nomos glashutte", "tangente"): "pasek",
    ("nomos glashutte", "metro"): "pasek",
    ("nomos glashutte", "autobahn"): "pasek",
    ("nomos glashutte", "minimatik"): "pasek",
    ("nomos glashutte", "lambda"): "pasek",
    ("damasko", "three-hand models"): "pasek",
    ("damasko", "chronographs"): "pasek",
    ("panerai", "luminor"): "pasek",
    ("panerai", "ferrari"): "pasek",
    ("panerai", "pre-vendome"): "pasek",
    ("panerai", "submersible"): "pasek",
    ("panerai", "radiomir"): "pasek",
    ("piaget", "altiplano"): "skora",
    ("patek philippe", "calatrava"): "skora",
    ("patek philippe", "complications"): "skora",
    ("patek philippe", "grand complications"): "skora",
    ("patek philippe", "golden ellipse"): "skora",
    ("patek philippe", "gondolo"): "skora",
    ("patek philippe", "twenty~4"): "bransoleta",
    ("patek philippe", "nautilus"): "bransoleta",
    ("patek philippe", "aquanaut"): "guma",
    ("vacheron constantin", "patrimony"): "skora",
    ("vacheron constantin", "historiques"): "skora",
    ("vacheron constantin", "malte"): "skora",
    ("vacheron constantin", "traditionnelle"): "skora",
    ("vacheron constantin", "metiers d'art"): "skora",
    ("vacheron constantin", "artelier cabinotiers special order"): "skora",
    ("louis erard", "excellence"): "skora",
    ("jaquet droz", "grande seconde"): "skora",
    ("steinhart", "pilot"): "skora",
    ("steinhart", "marine"): "skora",
    ("steinhart", "racing"): "skora",
    ("steinhart", "aviation"): "skora",
    ("steinhart", "military"): "skora",
    ("steinhart", "apollon"): "skora",
    ("iwc", "vintage collection"): "pasek",
    # Marka w katalogu to "H. Moser & Cie." z kropka; bez kropki klucze
    # byly martwe.
    ("h. moser & cie.", "endeavour"): "skora",
    ("h. moser & cie.", "pioneer"): "pasek",
    ("laco", "pilot watches"): "pasek",
    ("laco", "navy watches"): "pasek",
    ("louis vuitton", "escale"): "skora",
    ("sevenfriday", "p-series"): "guma",
    ("sevenfriday", "v-series"): "guma",
    ("sevenfriday", "m-series"): "skora",
    ("czapek", "quai des bergues"): "skora",
    ("montblanc", "villeret"): "skora",
    ("de bethune", "db25"): "skora",
    ("moritz grossmann", "atum"): "skora",
    ("hermes", "arceau"): "pasek",
    ("hermes", "slim d'hermes"): "pasek",
    ("hermes", "etrier"): "pasek",
    ("hermes", "cape cod"): "pasek",
    # Kolekcje z analizy brakow paska (2026-12-31). Generyczne "pasek"
    # tam, gdzie material bywa rozny (skora/guma/tkanina), a wersja na
    # bransolecie, jesli istnieje, ma sygnal w nazwie i wygrywa wczesniej.
    ("montblanc", "heritage"): "pasek",
    ("montblanc", "1858"): "pasek",
    ("montblanc", "4810 collection"): "skora",
    ("piaget", "emperador"): "skora",
    ("piaget", "polo"): "skora",
    ("cartier", "tank"): "pasek",
    ("iwc", "pilot"): "pasek",
    ("steinhart", "diver"): "bransoleta",
    ("baume & mercier", "clifton"): "pasek",
    ("baume & mercier", "capeland"): "pasek",
    ("baume & mercier", "linea"): "bransoleta",
    ("baume & mercier", "hampton"): "bransoleta",
    ("orient", "bambino"): "skora",
    ("orient", "sun and moon"): "skora",
    ("orient", "mako"): "bransoleta",
    ("orient", "ray"): "bransoleta",
    ("orient", "kamasu"): "bransoleta",
    ("f.p. journe", "octa"): "skora",
    ("f.p. journe", "souveraine"): "skora",
    ("speake-marin", "ripples"): "bransoleta",
    ("speake-marin", "j-class"): "skora",
    ("speake-marin", "spirit"): "skora",
    ("speake-marin", "cabinet des mysteres"): "skora",
    ("laurent ferrier", "galet classic"): "skora",
    ("laurent ferrier", "galet micro-rotor"): "skora",
    ("laurent ferrier", "galet square"): "skora",
    ("laurent ferrier", "galet traveller"): "skora",
    ("laurent ferrier", "galet annual calendar"): "skora",
    ("laurent ferrier", "bridge one"): "skora",
    ("laurent ferrier", "grand sport"): "pasek",
    ("ralph lauren", "safari"): "pasek",
    ("ralph lauren", "sporting"): "pasek",
    ("ulysse nardin", "freak"): "pasek",
    ("ulysse nardin", "executive"): "pasek",
    ("ulysse nardin", "diver"): "guma",
    ("seiko", "prospex sky"): "bransoleta",
    ("archimede", "pilot"): "skora",
    ("san martin", "dive watches"): "bransoleta",
    ("san martin", "gmt watches"): "bransoleta",
    ("san martin", "field watches"): "pasek",
    ("san martin", "pilot watches"): "skora",
    ("san martin", "dress watches"): "skora",
    ("steeldive", "dive master"): "bransoleta",
    ("steeldive", "gmt master"): "bransoleta",
    ("steeldive", "tuna"): "bransoleta",
    ("steeldive", "captain willard"): "bransoleta",
    ("steeldive", "dress collection"): "skora",
    ("maurice lacroix", "masterpiece"): "skora",
}

# Marki sprzedawane wylacznie na pasku (material wariantowy albo skorzany).
# Klucze po _fold, zgodne z nazwami marek w katalogu (np. "Van der Gang
# Watches", nie samo "van der gang", ktore bylo martwe).
_BRAND_STRAPS: dict[str, str] = {
    "schwarz etienne": "pasek",
    "sye": "pasek",
    "leroy": "skora",
    "defakto": "pasek",
    "zeitwinkel": "skora",
    "armin strom": "pasek",
    "furlan marri": "skora",
    "arnold & son": "skora",
    "credor": "pasek",
    "van der gang watches": "skora",
    "kari voutilainen": "skora",
    # Marki nigdy na bransolecie (analiza brakow 2026-12-31): generyczne
    # "pasek", bo material bywa rozny. Jawny sygnal bransolety w nazwie
    # modelu nadal wygrywa, bo jest sprawdzany wczesniej.
    "bremont": "pasek",
    "bell & ross": "pasek",
    "universal geneve": "pasek",
    "harry winston": "pasek",
    "bausele": "pasek",
    "eberhard": "pasek",
    "alexandre meerson": "pasek",
    "franck muller": "pasek",
    "giuliano mazzuoli": "pasek",
    "romain jerome": "pasek",
    "van cleef & arpels": "pasek",
    "itay noy": "pasek",
    "deutsche uhrenmanufaktur glashutte": "pasek",
    "ressence": "pasek",
    "akrivia": "pasek",
    "gerald charles": "pasek",
    "excelsior park": "pasek",
    "meistersinger": "pasek",
    "pequignet": "pasek",
    "greubel forsey": "pasek",
    "gronefeld": "pasek",
    "romain gauthier": "pasek",
    "d. dornbluth & sohn": "pasek",
    "roger w. smith": "pasek",
    "vianney halter": "pasek",
    "dietrich": "pasek",
    "perrelet": "pasek",
    "stowa": "pasek",
    "graham": "pasek",
    "reservoir": "pasek",
    "maximilian busser": "pasek",
    "milus": "pasek",
    "damasko": "pasek",
    "lundis bleus": "pasek",
    "pinion": "pasek",
    "staudt": "pasek",
    "jeanrichard": "pasek",
    "urwerk": "pasek",
    "philippe dufour": "pasek",
    "christiaan van der klaauw": "pasek",
    "bereve": "pasek",
    "berneron": "pasek",
    "kikuchi nakagawa": "pasek",
    "ikepod": "pasek",
}


def derive_strap(record: dict[str, Any]) -> tuple[str | None, str | None]:
    signals: dict[str, str] = {}
    for field in ("model", "desc"):
        text = _fold(record.get(field))
        if not text:
            continue
        for strap, pattern in _STRAP_SIGNALS:
            if re.search(pattern, text):
                signals.setdefault(strap, field)
    model = _fold(record.get("model"))
    for segment in [part.strip() for part in model.split("/")[1:]]:
        strap = _STRAP_SEGMENTS.get(segment)
        if strap:
            signals.setdefault(strap, "model")

    if len(signals) == 1:
        strap, basis = next(iter(signals.items()))
        return strap, basis
    if len(signals) > 1:
        return None, None

    # Reference conventions that encode the strap (QA 2026-12-30):
    # Longines refs ending .2 are on a leather strap, .6 on a bracelet;
    # Hublot refs ending .RX are on a rubber strap, .OX/.NX on a bracelet.
    brand = _fold(record.get("brand"))
    ref = str(record.get("ref") or "").strip()
    if brand == "longines" and re.search(r"\.2$", ref):
        return "skora", "ref"
    if brand == "longines" and re.search(r"\.6$", ref):
        return "bransoleta", "ref"
    if brand == "hublot" and re.search(r"\.rx$", ref, re.IGNORECASE):
        return "guma", "ref"
    if brand == "hublot" and re.search(r"\.(ox|nx)$", ref, re.IGNORECASE):
        return "bransoleta", "ref"
    # MoonSwatch is sold on a Velcro strap; G-Shock 6900 on a resin strap.
    if "moonswatch" in model:
        return "pasek", "model"
    # Kolekcje sprzedawane wylacznie na pasku (material wariantowy,
    # wiec generyczne "pasek", nie zgadujemy skora/guma): Swatch Sistem 51
    # i Unimatic Modello Uno/Due nie maja wersji na bransolecie.
    collection = _fold(record.get("collectionFamily"))
    if collection in {"sistem 51", "modello uno", "modello due"}:
        return "pasek", "collectionFamily"
    if _fold(record.get("collectionFamily")).startswith("g-shock"):
        return "guma", "collectionFamily"
    # A pin/folding/deployant slash segment means a strap (material
    # unknown), never a bracelet.
    if any(
        segment in {"pin", "folding", "deployant"}
        for segment in [part.strip() for part in model.split("/")[1:]]
    ):
        return "pasek", "model"

    # Kody referencji kodujace pasek (analiza brakow trio). Ref czyscimy
    # z dopisku "(aka: ...)", ktory psul dopasowania koncowek.
    ref_clean = re.sub(r"\s*\(aka:.*$", "", ref).strip()
    ref_upper = ref_clean.upper()
    segments_ref = [part for part in re.split(r"[./\- ]", ref_upper) if part]
    if brand == "audemars piguet" and ".OO." in ref_upper:
        return "pasek", "ref"
    if brand == "audemars piguet" and re.search(r"\.(ZZ|GG)\.", ref_upper):
        return "bransoleta", "ref"
    if brand == "carl f. bucherer" and re.match(r"00\.\d+\.\d+\.\d+\.(?!21\b)\d+", ref_clean):
        return "skora", "ref"
    if brand == "breguet" and re.search(r"/9\d\d", ref_clean):
        return "skora", "ref"
    if brand == "breguet" and "marine" in model and re.search(r"/5\d\d", ref_clean):
        return "guma", "ref"
    if brand == "junghans" and ref_clean.endswith(".00"):
        return "skora", "ref"
    if brand == "junghans" and ref_clean.endswith(".04"):
        return "bransoleta", "ref"
    # Swatch Group (Tissot/Mido/Certina): trzecia grupa ref to kod
    # koperty+paska, np. T006.407.11.033.03 / C0014271105700.
    # Poprzednia wersja czytala grupe mechanizmu (parts[1]) i mylila sie.
    if brand in {"tissot", "mido", "certina"}:
        match = re.match(r"^[A-Z]\d{3}\.\d{3}\.(\d{2})\.", ref_clean) or re.match(
            r"^[A-Z]\d{6}(\d{2})\d{5}$", ref_clean
        )
        if match:
            code = match.group(1)
            if code in {"11", "21", "22", "33", "44"}:
                return "bransoleta", "ref"
            if code in {"16", "26", "36", "46", "18", "48"}:
                return "pasek", "ref"
            if code in {"17", "37", "47", "97"}:
                return "guma", "ref"
    if brand == "hublot" and any(seg in {"RX", "RT", "VR", "NR"} for seg in segments_ref):
        return "guma", "ref"
    if brand == "hublot" and "LR" in segments_ref:
        return "skora", "ref"
    if brand == "doxa" and re.search(r"\.10\.\d+\.(2\d|31|32)$", ref_clean):
        return "guma", "ref"
    # Marka w katalogu to "Parmigiani Fleurier" (samo "parmigiani" bylo martwe).
    if brand == "parmigiani fleurier":
        if re.search(r"-(HA|XA|HC)\d", ref_upper):
            return "skora", "ref"
        if re.search(r"-(HE|XC)\d", ref_upper):
            return "pasek", "ref"
        if re.search(r"-B\d", ref_upper) or re.search(r"B0\d{4}$", ref_upper):
            return "bransoleta", "ref"
        if re.search(r"-X0\d|X01402$", ref_upper):
            return "guma", "ref"
    if brand == "chopard" and re.search(r"-[19]\d{3}$", ref_clean):
        return "skora", "ref"
    if brand == "chopard" and re.search(r"-6\d{3}$", ref_clean):
        return "bransoleta", "ref"
    if brand == "bell & ross" and ref_upper.endswith("/SCA"):
        return "skora", "ref"
    if brand == "bell & ross" and ref_upper.endswith("/SRB"):
        return "guma", "ref"
    if brand == "bell & ross" and ref_upper.endswith("/SST"):
        return "bransoleta", "ref"
    if brand == "girard-perregaux" and re.search(r"-B[A-Z]\d", ref_upper):
        return "skora", "ref"
    if brand == "girard-perregaux" and re.search(r"-F[A-Z]\d", ref_upper):
        return "guma", "ref"
    if brand == "longines" and re.search(r"\.[2345]$", ref_clean):
        return "skora", "ref"
    if brand == "longines" and re.search(r"\.6$", ref_clean):
        return "bransoleta", "ref"
    if brand == "casio" and re.search(r"\b(mudmaster|rangeman|frogman|gulfmaster|pro trek)\b", model):
        return "guma", "model"
    if "scuba fifty fathoms" in model:
        return "nato", "model"
    if "paracord" in model:
        return "pasek", "model"
    # Material koperty nazwany materialem paska (SevenFriday, Diagono).
    case_material = _fold(record.get("caseMaterial"))
    if "leather" in case_material:
        return "skora", "caseMaterial"
    if re.search(r"\b(silicone|polyurethane|rubber)\b", case_material):
        return "guma", "caseMaterial"

    # Kody referencji kodujace pasek, zweryfikowane na modelach ze znanym
    # paskiem (analiza brakow 2026-12-30, poziom 1).
    if brand == "breguet" and re.search(r"/9[A-Z0-9]{2}(/|$)", ref_clean):
        return "skora", "ref"
    if brand == "jaeger-lecoultre":
        match = re.match(r"^Q?\d{3}\d([1456])", ref_clean)
        if match:
            return ("bransoleta" if match.group(1) == "1" else "pasek"), "ref"
    if brand == "tag heuer":
        if re.search(r"\.B[A-Z]\d", ref_clean) and not re.search(r"\.BT\d", ref_clean):
            return "bransoleta", "ref"
        if re.search(r"\.FC\d", ref_clean):
            return "pasek", "ref"
        if re.search(r"\.(FT|BT)\d", ref_clean):
            return "guma", "ref"
        if re.search(r"\.EB\d", ref_clean):
            return "pasek", "ref"
    if brand == "frederique constant":
        return ("bransoleta" if re.search(r"B[23]?$", ref_clean) else "pasek"), "ref"
    if brand == "oris":
        match = re.search(r"(?:-07|Set)\s+([15])\b", ref_clean)
        if match:
            return ("skora" if match.group(1) == "1" else "pasek"), "ref"
        if ref_clean.endswith("Set LS"):
            return "skora", "ref"
    if brand == "eterna":
        match = re.search(r"\.(02|11|12|13)\d{2}$", ref_clean)
        if match:
            return ("bransoleta" if match.group(1) == "02" else "pasek"), "ref"
    if brand == "rado" and re.match(r"^R\d{8}$", ref_clean):
        if ref_clean[-1] in "23":
            return "bransoleta", "ref"
        if ref_clean[-1] in "56":
            return "pasek", "ref"
    if brand == "blancpain":
        if re.search(r"-(55B|53B|63B)(\s|$)", ref_clean):
            return "skora", "ref"
        if ref_clean.endswith("-52B"):
            return "pasek", "ref"
        if ref_clean.endswith("NABA"):
            return "nato", "ref"
        if ref_clean.endswith("B64A"):
            return "guma", "ref"
    if brand.startswith("a. lange") and re.match(r"^\d{3}\.0", ref_clean):
        return "skora", "ref"
    if brand == "chopard":
        if re.match(r"^16\d{4}-", ref_clean):
            return ("guma" if collection == "classic racing" else "skora"), "ref"
        if re.match(r"^(168|72|68)\d*-", ref_clean):
            return "skora", "ref"
    if brand == "girard-perregaux" and re.search(r"-B[A-Z]{2}[A-Z0-9]$", ref_upper):
        return "skora", "ref"
    if brand == "bell & ross":
        if ref_upper.endswith("SCA") or "/SCA/" in ref_upper:
            return "skora", "ref"
        if ref_upper.endswith("SRB"):
            return "guma", "ref"
        if ref_upper.endswith("SST"):
            return "bransoleta", "ref"
    if brand == "bremont" and ref_clean.startswith("ALT1"):
        return ("bransoleta" if ref_clean.endswith("br") else "pasek"), "ref"
    if brand == "omega" and collection == "constellation":
        return "bransoleta", "collectionFamily"
    if brand == "omega" and collection == "globemaster":
        parts = ref_clean.split(".")
        if len(parts) > 1 and parts[1] in {"23", "33", "53", "93"}:
            return "skora", "ref"
    if brand == "rolex":
        if collection == "cellini":
            return "skora", "collectionFamily"
        if collection in {
            "oyster perpetual 34", "oyster perpetual 36",
            "oyster perpetual 39", "milgauss", "explorer",
            "submariner", "air-king",
        }:
            return "bransoleta", "collectionFamily"
    if brand == "corum" and collection == "bubble":
        return "guma", "collectionFamily"
    if brand == "nivada grenchen" and ref_clean[-2:] in {
        "02", "10", "14", "15", "16", "17", "23", "40", "41"
    }:
        return "skora", "ref"
    if brand == "piaget" and collection == "polo":
        if "polo s" in model:
            return "bransoleta", "model"
        if "fortyfive" in model:
            return "guma", "model"
    if brand == "cartier" and collection in {
        "rotonde de cartier", "cle de cartier",
        "drive de cartier", "ronde de cartier",
    } and re.match(r"^(HPI|W15|W41)", ref_upper):
        return "pasek", "ref"
    if brand == "louis vuitton" and collection == "tambour" and ref_upper.startswith("Q"):
        return "pasek", "ref"
    if brand == "h. moser & cie." and collection == "streamliner":
        # Streamliner jest na zintegrowanej bransolecie; edycja
        # Undefeated jest na pasku.
        if "undefeated" in model:
            return "pasek", "collectionFamily/model"
        return "bransoleta", "collectionFamily"

    # Kody referencji kodujace pasek, zweryfikowane na brakach
    # 2026-12-31. Blok stoi przed kolekcjami, bo kod ref jest
    # dokladniejszy niz charakter kolekcji (np. Ballon Bleu Z4).
    if brand == "hamilton" and re.match(r"^H\d{8}$", ref_clean):
        # Szosta cyfra po H: 1 to bransoleta, inne to pasek.
        return ("bransoleta" if ref_clean[6] == "1" else "pasek"), "ref"
    if brand == "zenith":
        match = re.search(r"\.([MRC])\d+$", ref_upper)
        if match:
            return {"M": "bransoleta", "R": "guma", "C": "pasek"}[match.group(1)], "ref"
    if brand == "girard-perregaux" and collection == "laureato":
        if re.search(r"-\d\dA$", ref_upper):
            return "bransoleta", "ref"
        if re.search(r"-1C[A-Z]$", ref_upper):
            return "pasek", "ref"
    if brand == "vacheron constantin" and collection == "overseas":
        if re.search(r"[-/]1\d\d[A-Z]-", ref_upper) or "/B01A-" in ref_upper:
            return "bransoleta", "ref"
        if re.search(r"[-/][02]\d\d[A-Z]-", ref_upper):
            return "pasek", "ref"
    if brand == "ball watch":
        # Segment po pierwszym myslniku: L skora, S bransoleta, P guma.
        parts = ref_upper.split("-")
        if len(parts) > 1 and parts[1][:1] in {"L", "S", "P"}:
            return {"L": "skora", "S": "bransoleta", "P": "guma"}[parts[1][0]], "ref"
    if brand == "doxa" and re.search(r"\.(2\d|3[12])$", ref_clean):
        return "guma", "ref"
    if brand == "lobner":
        return "guma", "brand"
    if brand == "casio":
        if "G1000D" in ref_upper:
            return "bransoleta", "ref"
        if collection in {"mr-g", "mtg"} or re.search(r"\b(mr-g|mt-g)\b", model):
            return "guma", "collectionFamily/model"
    if brand == "cartier" and collection == "ballon blue de cartier":
        return ("bransoleta" if re.search(r"Z\d$", ref_upper) else "pasek"), "ref"
    if brand == "iwc" and collection == "ingenieur":
        if re.match(r"^(IW3227|IW3228|IW3239|IW1832|666)", ref_upper):
            return "bransoleta", "ref"
        if re.match(r"^IW(3224|3225|3234|3236)", ref_upper):
            return "pasek", "ref"
    if brand == "bvlgari":
        # Kod w dopisku "(aka: ...)": LD skora, VD guma.
        if re.search(r"LD\b", ref.upper()):
            return "skora", "ref"
        if re.search(r"VD\b", ref.upper()):
            return "guma", "ref"
        if "finissimo" in model and "titanium" in model:
            return "bransoleta", "model"
        if "finissimo" in model and "platinum" in model:
            return "skora", "model"
    if brand == "seiko":
        if ref_upper.startswith(
            ("SPB051J1", "SPB053J1", "SLA017J1", "SSC489P1", "SKX007K2", "SKX009K2")
        ):
            return "bransoleta", "ref"
        if ref_upper.startswith("SBBN035"):
            return "guma", "ref"
    if brand == "oris" and collection in {"artelier", "propilot x"}:
        if re.search(r"-\s?Set$", ref_clean):
            return "skora", "ref"
    if brand == "maurice lacroix" and collection == "aikon" and "SS002" in ref_upper:
        return "bransoleta", "ref"
    if brand == "grand seiko" and "platinum" in model:
        return "skora", "model"
    if brand == "archimede" and "fixolex" in model:
        return "bransoleta", "model"
    if brand in {"san martin", "steeldive"} and "explorer" in model:
        return "bransoleta", "model"
    if brand == "breguet" and re.search(r"/(9\d|1S|HM|HO)/", ref_upper):
        return "pasek", "ref"
    if brand == "code41":
        if "ALIG" in ref_upper:
            return "skora", "ref"
        if "-MET-" in ref_upper:
            return "bransoleta", "ref"
        return "pasek", "ref"

    # Kolekcje sprzedawane tylko na pasku albo tylko na bransolecie
    # (poziom 2). Generyczne "pasek" tam, gdzie material bywa rozny.
    strap = _COLLECTION_STRAPS.get((brand, collection))
    if strap:
        return strap, "collectionFamily"
    if brand in _BRAND_STRAPS:
        return _BRAND_STRAPS[brand], "brand"

    # No specific material: a generic strap/band mention still tells us it
    # is a strap rather than a bracelet.
    for field in ("model", "desc"):
        if re.search(r"\b(strap|band|pasek|paska|paskiem)\b", _fold(record.get(field))):
            return "pasek", field
    return None, None


def _production_years(record: dict[str, Any]) -> list[int]:
    return [int(year) for year in re.findall(r"\b(19\d{2}|20\d{2})\b", str(record.get("productionYear") or ""))]


_MATERIAL_PL = {
    "stainless steel": "stal nierdzewna",
    "steel": "stal",
    "titanium": "tytan",
    "white gold": "białe złoto",
    "rose gold": "różowe złoto",
    "pink gold": "różowe złoto",
    "yellow gold": "żółte złoto",
    "red gold": "czerwone złoto",
    "gold": "złoto",
    "18k gold": "złoto 18 karatów",
    "18k white gold": "białe złoto 18 karatów",
    "18k rose gold": "różowe złoto 18 karatów",
    "18k pink gold": "różowe złoto 18 karatów",
    "18k yellow gold": "żółte złoto 18 karatów",
    "king gold": "złoto King",
    "magic gold": "złoto Magic",
    "platinum": "platyna",
    "platinum 950": "platyna 950",
    "ceramic": "ceramika",
    "black ceramic": "czarna ceramika",
    "bioceramic": "bioceramika",
    "bronze": "brąz",
    "brass": "mosiądz",
    "resin": "żywica",
    "plastic": "tworzywo",
    "silver": "srebro",
    "carbon": "karbon",
    "sapphire": "szafir",
    "aluminium": "aluminium",
    "aluminum": "aluminium",
    "diamond": "diament",
    "diamonds": "diamenty",
    "mother of pearl": "masa perłowa",
    "mother-of-pearl": "masa perłowa",
    "enamel": "emalia",
    "aventurine": "awenturyn",
    "lapis lazuli": "lapis lazuli",
    "meteorite": "meteoryt",
    "onyx": "onyks",
    "malachite": "malachit",
}

# Dial materials that source data sometimes stores in caseMaterial; in the
# generated description they belong to the dial, not the case.
_DIAL_MATERIALS = {
    "mother of pearl",
    "mother-of-pearl",
    "enamel",
    "aventurine",
    "lapis lazuli",
    "meteorite",
    "onyx",
    "malachite",
    "tiger's eye",
    "jade",
    "opal",
    "agate",
    "jasper",
    "sodalite",
    "dumortierite",
    "marble",
    "sunstone",
    "bull's eye",
    "coeur de rubis",
    "hermalite specularite",
    "bronzite",
    "ivory",
}


def _translate_material_parts(value: Any) -> tuple[list[str], list[str]]:
    """Split a compound caseMaterial into (case, dial) Polish labels."""
    case_parts: list[str] = []
    dial_parts: list[str] = []
    for part in re.split(r"\s*,\s*|\s*/\s*", str(value or "")):
        part = part.strip()
        if not part:
            continue
        folded = _fold(part)
        label = _MATERIAL_PL.get(folded, part)
        if folded in _DIAL_MATERIALS:
            dial_parts.append(label)
        elif folded == "white gold with mother-of-pearl dial":
            case_parts.append(_MATERIAL_PL["white gold"])
            dial_parts.append(_MATERIAL_PL["mother of pearl"])
        else:
            case_parts.append(label)
    return case_parts, dial_parts


def _format_number(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).replace(".", ",")


def derive_description(record: dict[str, Any]) -> str | None:
    parts: list[str] = []
    collection = str(record.get("collectionFamily") or "").strip()
    if collection:
        parts.append(f"Model z kolekcji {collection}.")
    details: list[str] = []
    if record.get("caseMaterial"):
        case_parts, dial_parts = _translate_material_parts(record.get("caseMaterial"))
        if case_parts:
            details.append(f"koperta: {', '.join(case_parts)}")
        if dial_parts:
            details.append(f"tarcza: {', '.join(dial_parts)}")
    diameter = record.get("diameterMm") or record.get("caseDiameterMm")
    if isinstance(diameter, (int, float)):
        details.append(f"średnica {_format_number(diameter)} mm")
    water = record.get("waterResistanceM")
    if isinstance(water, (int, float)):
        details.append(f"wodoszczelność {_format_number(water)} m")
    if details:
        parts.append(", ".join(details).capitalize() + ".")
    years = _production_years(record)
    if years:
        parts.append(f"Rok produkcji: {record.get('productionYear')}.")
    return " ".join(parts) or None


def completeness_score(record: dict[str, Any]) -> int:
    present = sum(not _is_missing(record.get(field)) for field in COMPLETENESS_FIELDS)
    return round(present / len(COMPLETENESS_FIELDS) * 100)


def enrich_watch_record(record: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(record)
    if isinstance(enriched.get("dataProvenance"), dict):
        enriched["dataProvenance"] = dict(enriched["dataProvenance"])
    _canonicalize(enriched)

    movement, movement_basis = derive_movement(enriched)
    if movement_basis:
        _set_derived(enriched, "movement", movement, movement_basis)

    category, category_basis, category_confidence = derive_category(enriched)
    if category_basis:
        _set_derived(
            enriched, "category", category, category_basis, category_confidence
        )


    color, color_basis = derive_color(enriched)
    if color_basis == "manualDecision" and color:
        # A manual decision wins even over a colour already stored on the
        # record (e.g. derived black from an earlier rebuild).
        enriched["color"] = color
        provenance = enriched.setdefault("dataProvenance", {})
        if isinstance(provenance, dict):
            provenance["color"] = {
                "source": "derived",
                "basis": color_basis,
                "confidence": "high",
            }
    elif color_basis:
        _set_derived(enriched, "color", color, color_basis)

    strap, strap_basis = derive_strap(enriched)
    if strap_basis:
        _set_derived(enriched, "strap", strap, strap_basis)

    # Only true complications stay in "complications"; finish styles
    # (skeleton/open-heart/guilloche) live in "finishStyles" and legacy
    # tags such as day-date are dropped on rebuild.
    complications, complications_basis = derive_complications(enriched)
    allowed_complications = {tag for tag, _ in _COMPLICATION_RULES}
    existing = enriched.get("complications")
    merged = [
        tag
        for tag in (existing if isinstance(existing, list) else [])
        if tag in allowed_complications
    ]
    for tag in complications:
        if tag not in merged:
            merged.append(tag)
    if merged:
        enriched["complications"] = merged
        provenance = enriched.setdefault("dataProvenance", {})
        if isinstance(provenance, dict):
            provenance["complications"] = {
                "source": "derived",
                "basis": complications_basis or "existing",
                "confidence": "high",
            }
    else:
        enriched.pop("complications", None)

    finish_styles, finish_styles_basis = derive_finish_styles(enriched)
    allowed_styles = {tag for tag, _ in _FINISH_STYLE_RULES}
    existing_styles = enriched.get("finishStyles")
    merged_styles = [
        tag
        for tag in (existing_styles if isinstance(existing_styles, list) else [])
        if tag in allowed_styles
    ]
    for tag in finish_styles:
        if tag not in merged_styles:
            merged_styles.append(tag)
    if merged_styles:
        enriched["finishStyles"] = merged_styles
        provenance = enriched.setdefault("dataProvenance", {})
        if isinstance(provenance, dict):
            provenance["finishStyles"] = {
                "source": "derived",
                "basis": finish_styles_basis or "existing",
                "confidence": "high",
            }
    else:
        enriched.pop("finishStyles", None)

    # Skeleton/openworked dials: a colour word in the name usually names
    # an accent, stone or strap (e.g. turquoise lapis lazuli), not a solid
    # dial colour, so it must not become the dial colour.  Manual colour
    # decisions (Hublot gold, Schwarz Etienne silver) still win; other
    # skeletons simply have no dial colour rather than a guessed one.
    if "skeleton" in (enriched.get("finishStyles") or []) and str(
        enriched.get("id") or ""
    ) not in _COLOR_OVERRIDES_BY_ID:
        if enriched.pop("color", None) is not None:
            provenance = enriched.setdefault("dataProvenance", {})
            if isinstance(provenance, dict):
                provenance["color"] = {
                    "source": "derived",
                    "basis": "skeleton-no-dial-colour",
                    "confidence": "high",
                }

# Toolwatch is defined by the collection itself, so an unambiguous
    # signal reclassifies even a stored category; provenance records why.
    # Applied after complication tags so a tool chronograph/GMT keeps
    # its chronograph/GMT tag from the previous category.
    toolwatch_basis = derive_toolwatch(enriched)
    if toolwatch_basis and enriched.get("category") != "toolwatch":
        enriched["category"] = "toolwatch"
        provenance = enriched.setdefault("dataProvenance", {})
        if isinstance(provenance, dict):
            provenance["category"] = {
                "source": "derived",
                "basis": toolwatch_basis,
                "confidence": "high",
            }

    # Sebastian's decision (2026-12-30): Seiko 5 Sports without "field"
    # is GADA, not sportowy/toolwatch.  Field stays toolwatch above.
    gada_basis = derive_seiko_5_sports_gada(enriched)
    if gada_basis and enriched.get("category") != "gada":
        enriched["category"] = "gada"
        provenance = enriched.setdefault("dataProvenance", {})
        if isinstance(provenance, dict):
            provenance["category"] = {
                "source": "derived",
                "basis": gada_basis,
                "confidence": "high",
            }

    years = _production_years(enriched)
    if years:
        if max(years) <= 1995:
            _set_derived(enriched, "isVintage", True, "productionYear")
            _set_derived(
                enriched, "condition", ["uzywany", "vintage"], "productionYear"
            )
        elif min(years) >= 2010:
            _set_derived(enriched, "isVintage", False, "productionYear")

    # Każdy model ma oznaczenie stanu: współczesny można kupić nowy
    # i używany, a vintage wyłącznie używany.
    if enriched.get("isVintage"):
        condition = list(enriched.get("condition") or [])
        for value in ("uzywany", "vintage"):
            if value not in condition:
                condition.append(value)
        if condition != enriched.get("condition"):
            enriched["condition"] = condition
            provenance = enriched.setdefault("dataProvenance", {})
            if isinstance(provenance, dict):
                provenance["condition"] = {
                    "source": "derived",
                    "basis": "isVintage",
                    "confidence": "high",
                }
    elif not enriched.get("condition"):
        _set_derived(
            enriched, "condition", ["nowy", "uzywany"], "defaultCondition"
        )

    brand_key = re.sub(r"[^a-z0-9]+", " ", _fold(enriched.get("brand"))).strip()
    brand_key = brand_key.replace("ł", "l")
    if brand_key in MICROBRANDS:
        _set_derived(enriched, "isMicrobrand", True, "brand")

    description = derive_description(enriched)
    if description:
        _set_derived(enriched, "desc", description, "collectionFamily/caliberType/specs")

    enriched["dataCompleteness"] = completeness_score(enriched)
    return enriched


def enrich_watches(
    watches: list[Any],
) -> tuple[list[Any], dict[str, Any]]:
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    derived: Counter[str] = Counter()
    enriched_watches: list[Any] = []

    for watch in watches:
        if not isinstance(watch, dict):
            enriched_watches.append(watch)
            continue
        for field in COMPLETENESS_FIELDS:
            if not _is_missing(watch.get(field)):
                before[field] += 1
        enriched = enrich_watch_record(watch)
        for field in COMPLETENESS_FIELDS:
            if not _is_missing(enriched.get(field)):
                after[field] += 1
        provenance = enriched.get("dataProvenance")
        if isinstance(provenance, dict):
            for field, entry in provenance.items():
                if isinstance(entry, dict) and entry.get("source") == "derived":
                    # Only count fields that were actually missing before.
                    if _is_missing(watch.get(field)):
                        derived[field] += 1
        enriched_watches.append(enriched)

    total = sum(1 for watch in watches if isinstance(watch, dict))
    report = {
        "watchCount": total,
        "fieldCoverageBefore": {
            field: {"count": before[field], "percent": round(before[field] / total * 100, 1) if total else 0}
            for field in COMPLETENESS_FIELDS
        },
        "fieldCoverageAfter": {
            field: {"count": after[field], "percent": round(after[field] / total * 100, 1) if total else 0}
            for field in COMPLETENESS_FIELDS
        },
        "derivedFieldCounts": dict(sorted(derived.items())),
        "categoryCounts": dict(
            sorted(
                Counter(
                    str(watch.get("category"))
                    for watch in enriched_watches
                    if isinstance(watch, dict) and watch.get("category")
                ).items()
            )
        ),
        "movementCounts": dict(
            sorted(
                Counter(
                    str(watch.get("movement"))
                    for watch in enriched_watches
                    if isinstance(watch, dict) and watch.get("movement")
                ).items()
            )
        ),
    }
    return enriched_watches, report
