#!/usr/bin/env python3
"""
Dodaje pole `waterResistanceM` (w metrach) do bazy watches.json.
Użycie:
  python3 scripts/add_water_resistance.py watches.json
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# Jawne nadpisania dla wybranych modeli / referencji (gdy opis nie podaje WR)
EXPLICIT_WR_M: dict[str, int] = {
    "casio-f91w": 30,
    "casio-a168wa": 30,
    "casio-dw5600e": 200,
    "casio-ga-b2100": 200,
    "casio-gwm5610u": 200,
    "casio-duro-mdv106": 200,
    "casio-efrs108d": 100,
    "casio-ocw-t200s": 100,
    "seiko-snxs79": 30,
    "seiko-snkl41": 30,
    "seiko-srpe53": 100,
    "seiko-srpd55": 100,
    "seiko-ssc813": 100,
    "seiko-presage-srpb43": 50,
    "seiko-skx007-used": 200,
    "orient-bambino-v2": 30,
    "orient-bambino-38": 30,
    "orient-kamasu-green": 200,
    "orient-ray-ii": 200,
    "citizen-tsuyosa-blue": 50,
    "citizen-promaster-bn0150": 200,
    "citizen-garrison-bm8180": 100,
    "citizen-nb1050": 100,
    "timex-weekender-38": 30,
    "timex-marlin-34": 30,
    "timex-q-reissue": 50,
    "swatch-system51": 30,
    "lorus-rh917nx9": 50,
    "bulova-lunar-pilot-43": 50,
    "bulova-hack-field": 30,
    "tissot-prx-quartz": 100,
    "tissot-prx-35-quartz": 100,
    "tissot-le-locle": 30,
    "tissot-visodate-quartz": 30,
    "certina-ds1-quartz": 300,
    "hamilton-khaki-field-quartz": 100,
    "hamilton-khaki-field-mech": 50,
    "lip-himalaya-40": 30,
    "junghans-max-bill-quartz": 30,
    "atlantic-seabase-quartz": 50,
    "doxa-d-light": 30,
    "adriatica-a1246": 50,
    "balticus-gwiezdny-pyl": 100,
    "vratislavia-heritage-chrono": 50,
    "gerlach-orzel": 100,
    "xicorr-fso-m20": 50,
    "blonie-jantar": 50,
    "vostok-amphibia-420": 200,
    "poljot-de-luxe-vintage": 30,
    "baltic-hms002": 30,
    "tissot-gentleman-pm80": 100,
    "tissot-prx-auto": 100,
    "tissot-seastar-1000-pm80": 300,
    "certina-ds-action-diver-38": 300,
    "certina-ds1-big-date": 100,
    "hamilton-khaki-field-auto-38": 100,
    "hamilton-murph-38": 100,
    "hamilton-intra-matic-auto": 50,
    "mido-ocean-star-200c": 200,
    "mido-multifort-tv-big-date": 100,
    "mido-baroncelli-heritage": 30,
    "seiko-alpinist-spb121": 200,
    "seiko-prospex-spb143": 200,
    "seiko-presage-sharp-edged": 100,
    "citizen-series8-831": 100,
    "frederique-constant-slimline-quartz": 30,
    "frederique-constant-classics-index": 50,
    "frederique-constant-highlife-auto": 50,
    "longines-conquest-quartz": 50,
    "longines-hydroconquest-quartz": 300,
    "longines-conquest-auto-39-used": 50,
    "longines-flagship-vintage": 30,
    "oris-big-crown-pointer-date-used": 50,
    "oris-divers-65-used": 100,
    "rado-coupe-classic": 50,
    "raymond-weil-millesime": 50,
    "alpina-alpiner-extreme": 200,
    "doxa-sub-200": 200,
    "glycine-combat-sub-39": 300,
    "squale-1521": 500,
    "nomos-club-campus-38": 100,
    "nomos-tangente-35-used": 30,
    "sinn-556i": 200,
    "sinn-104-st-sa": 200,
    "junghans-max-bill-auto": 30,
    "stowa-flieger-classic-40": 50,
    "laco-augsburg-39": 50,
    "christopher-ward-c63-sealander": 150,
    "christopher-ward-the-twelve": 100,
    "farer-lander-iv": 100,
    "baltic-aquascaphe-classic": 200,
    "traska-commuter-36": 100,
    "serica-5303": 300,
    "formex-essence-39": 100,
    "yema-superman-500": 500,
    "balticus-volans": 100,
    "blonie-zodiak-auto": 50,
    "echo-neutra-averau-39": 100,
    "omega-geneve-vintage": 30,
    "grand-seiko-sbgx261-used": 100,
    "longines-conquest-2023-38": 100,
    "longines-spirit-37": 100,
    "longines-spirit-zulu-39": 100,
    "longines-legend-diver-39": 300,
    "longines-hydroconquest-auto-ceramic": 300,
    "longines-flagship-heritage": 30,
    "oris-aquis-date-cal400": 300,
    "oris-big-crown-pointer-date-new": 50,
    "oris-propilot-x-cal400": 100,
    "tudor-black-bay-36": 100,
    "tudor-black-bay-54": 200,
    "tudor-black-bay-58": 200,
    "tudor-ranger-39": 100,
    "tudor-1926-39": 100,
    "tag-heuer-carrera-39": 100,
    "tag-heuer-aquaracer-200": 200,
    "omega-seamaster-300m-used": 300,
    "omega-aqua-terra-quartz-used": 150,
    "omega-constellation-piepan-vintage": 30,
    "grand-seiko-sbgx261-new": 100,
    "grand-seiko-sbgn027": 200,
    "grand-seiko-sbgw231-used": 30,
    "nomos-orion-38": 30,
    "nomos-tangente-neomatik-39": 50,
    "nomos-club-sport-37": 200,
    "nomos-zurich-worldtimer-used": 30,
    "sinn-856-utc": 200,
    "sinn-356-flieger": 100,
    "sinn-u50": 500,
    "muhle-glashutte-29er-big": 100,
    "damasko-ds30": 100,
    "union-glashutte-noramis": 100,
    "breitling-colt-auto-used": 200,
    "breitling-superocean-heritage-used": 200,
    "frederique-constant-manufacture-slimline": 30,
    "frederique-constant-worldtimer": 50,
    "baume-mercier-clifton-baumatic": 50,
    "maurice-lacroix-aikon-39": 200,
    "rado-captain-cook-42": 300,
    "rado-golden-horse-37": 50,
    "doxa-sub-300t": 1200,
    "bell-ross-br-03-92-used": 100,
    "montblanc-1858-geosphere-used": 100,
    "vulcain-cricket-tradition-39": 50,
    "universal-geneve-polerouter-vintage": 30,
    "kurono-tokyo-classic-used": 50,
    "anordain-model-1": 50,
    "ming-17-09-used": 100,
    "laventure-marine-ii-used": 100,
    "monta-noble-38": 150,
    "rolex-oyster-perpetual-36": 100,
    "rolex-explorer-36": 100,
    "rolex-datejust-36-smooth": 100,
    "rolex-air-king-126900": 100,
    "rolex-submariner-14060-vintage": 300,
    "omega-aqua-terra-38": 150,
    "omega-seamaster-300m": 300,
    "omega-speedmaster-moonwatch": 50,
    "omega-planet-ocean-39-5": 600,
    "omega-deville-tresor": 30,
    "omega-railmaster-40": 150,
    "grand-seiko-sbga211-snowflake": 100,
    "grand-seiko-slga009-white-birch": 100,
    "grand-seiko-sbga413-shunbun": 100,
    "grand-seiko-sbgw231-new": 30,
    "cartier-tank-must-large": 30,
    "cartier-santos-medium": 100,
    "cartier-santos-dumont-large": 30,
    "jlc-reverso-classic-medium": 30,
    "jlc-master-ultra-thin-date-used": 50,
    "jlc-polaris-auto-used": 100,
    "iwc-mark-xx": 100,
    "iwc-portugieser-auto-40": 30,
    "iwc-portofino-auto": 30,
    "iwc-ingenieur-3239-used": 100,
    "zenith-defy-skyline": 100,
    "zenith-chronomaster-original-used": 50,
    "zenith-elite-classic": 50,
    "breitling-navitimer-b01-41": 30,
    "breitling-chronomat-gmt-40": 200,
    "breitling-premier-b09-pistachio": 100,
    "panerai-luminor-marina-1312-used": 300,
    "panerai-luminor-due-38": 30,
    "glashutte-original-sixties": 30,
    "glashutte-original-panomaticlunar-used": 50,
    "glashutte-original-seaq-39-5-used": 200,
    "blancpain-fifty-fathoms-bathyscaphe-used": 300,
    "blancpain-villeret-ultra-plate-used": 30,
    "chopard-alpine-eagle-41-used": 100,
    "chopard-luc-classic-used": 30,
    "girard-perregaux-laureato-38-used": 100,
    "bulgari-octo-finissimo-steel-used": 100,
    "hublot-classic-fusion-42": 50,
    "breguet-classique-5140-5157-used": 30,
    "ulysse-nardin-marine-torpilleur": 50,
    "tudor-pelagos-fxd": 200,
    "tudor-black-bay-chrono": 200,
    "tag-heuer-monaco-calibre-11": 100,
    "franck-muller-casablanca-used": 30,
    "piaget-altiplano-38-used": 30,
    "patek-philippe-calatrava-6119r": 30,
    "patek-philippe-aquanaut-5167a": 120,
    "patek-philippe-nautilus-5711-used": 120,
    "patek-philippe-5227g": 30,
    "patek-philippe-5196j-vintage": 30,
    "ap-royal-oak-15510st": 50,
    "ap-royal-oak-jumbo-16202st": 50,
    "ap-code-1159-steel": 30,
    "ap-royal-oak-offshore-diver": 300,
    "vc-overseas-4500v": 150,
    "vc-patrimony-manual": 30,
    "vc-historiques-222-gold": 50,
    "vc-historiques-american-1921": 30,
    "vc-fiftysix-auto": 30,
    "lange-1-191032": 30,
    "lange-saxonia-thin": 30,
    "lange-1815-up-down": 30,
    "lange-datograph-used": 30,
    "lange-odysseus-steel": 120,
    "rolex-submariner-date-126610ln": 300,
    "rolex-gmt-master-ii-pepsi": 100,
    "rolex-daytona-126500ln": 100,
    "rolex-day-date-36-gold": 100,
    "rolex-yacht-master-40-rhodium": 100,
    "fp-journe-chronometre-bleu-used": 30,
    "h-moser-endeavour-centre-seconds": 30,
    "h-moser-streamliner-centre-seconds": 120,
    "laurent-ferrier-galet-micro-rotor-used": 30,
    "czapek-antarctique-passage-de-drake": 120,
    "parmigiani-tonda-pf-microrotor": 60,
    "de-bethune-db28-used": 30,
    "richard-mille-rm011-used": 50,
    "breguet-tradition-7057-used": 30,
    "breguet-type-xx-2067": 100,
    "blancpain-fifty-fathoms-42": 300,
    "chopard-luc-1860-lucent": 30,
    "jlc-master-ultra-thin-moon-gold": 50,
    "jlc-reverso-tribute-duoface": 30,
    "iwc-big-pilot-43": 100,
    "iwc-ingenieur-40-2023": 100,
    "zenith-chronomaster-sport": 100,
    "cartier-santos-large-gold-steel": 100,
    "omega-speedmaster-snoopy": 50,
    "grand-seiko-sbgy007-omizawatari": 30,
    "grand-seiko-sbgd201-platinum": 100,
    "bulgari-octo-finissimo-chronograph": 100,
    "piaget-polo-skeleton": 30,
    "girard-perregaux-bridges": 30,
    "ulysse-nardin-freak-one": 30,
    "hublot-big-bang-unico-titanium": 50,
}

WR_REGEX = re.compile(r"\bWR\s*(\d{2,4})\s*m\b|\b(\d{2,4})\s*m\b", re.IGNORECASE)


def infer_water_resistance(item: dict) -> int:
    item_id = str(item.get("id", ""))
    if item_id in EXPLICIT_WR_M:
        return EXPLICIT_WR_M[item_id]

    text = f"{item.get('model', '')} {item.get('desc', '')}"
    match = WR_REGEX.search(text)
    if match:
        val = int(match.group(1) or match.group(2))
        if val in {30, 50, 60, 100, 120, 150, 200, 300, 500, 600, 1000, 1200}:
            return val

    category = item.get("category", "")
    if item.get("isVintage"):
        return 30
    if category == "garniturowy":
        return 30
    if category == "sportowy":
        return 200
    return 100


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("watches.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("watches.json musi zawierać tablicę obiektów.")

    updated = 0
    for item in data:
        wr = infer_water_resistance(item)
        if item.get("waterResistanceM") != wr:
            item["waterResistanceM"] = wr
            updated += 1

    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Zaktualizowano {updated}/{len(data)} pozycji w {path}.")


if __name__ == "__main__":
    main()