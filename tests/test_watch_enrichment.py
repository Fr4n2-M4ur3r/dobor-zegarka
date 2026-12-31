from __future__ import annotations

import unittest

from scripts.watch_enrichment import enrich_watch_record, enrich_watches


class WatchEnrichmentTests(unittest.TestCase):
    def test_imported_record_gets_canonical_fields_with_provenance(self) -> None:
        record = {
            "id": "timepiecepedia-example",
            "brand": "Example",
            "model": "Prospex Divers Blue / Bracelet",
            "ref": "EX-1",
            "caliberType": "Seiko caliber 4R36 Hours, Minutes, Seconds | Date, Day",
            "caseMaterial": "Stainless Steel",
            "diameterMm": 42,
            "waterResistanceM": 200,
            "productionYear": "2024",
            "collectionFamily": "Prospex Divers",
        }

        enriched = enrich_watch_record(record)

        self.assertEqual(enriched["movement"], "automatyczny")
        self.assertEqual(enriched["category"], "diver")
        self.assertEqual(enriched["color"], "niebieski")
        self.assertEqual(enriched["strap"], "bransoleta")
        self.assertFalse(enriched["isVintage"])
        self.assertIn("Model z kolekcji Prospex Divers", enriched["desc"])
        self.assertEqual(
            enriched["dataProvenance"]["movement"]["source"], "derived"
        )
        self.assertGreater(enriched["dataCompleteness"], 50)
        self.assertNotIn("movement", record)

    def test_existing_curated_fields_are_not_overwritten(self) -> None:
        record = {
            "id": "curated",
            "brand": "Example",
            "model": "Blue Chronograph",
            "category": "gada",
            "movement": "kwarc",
            "color": "czarny",
            "desc": "Opis redakcyjny.",
        }

        enriched = enrich_watch_record(record)

        self.assertEqual(enriched["category"], "gada")
        self.assertEqual(enriched["movement"], "kwarc")
        self.assertEqual(enriched["color"], "czarny")
        self.assertEqual(enriched["desc"], "Opis redakcyjny.")

    def test_legacy_movement_and_category_values_are_canonicalized(self) -> None:
        enriched = enrich_watch_record(
            {
                "id": "legacy",
                "brand": "Example",
                "model": "Legacy",
                "category": "sport",
                "movement": "solarny",
            }
        )

        self.assertEqual(enriched["category"], "sportowy")
        self.assertEqual(enriched["movement"], "kwarc_solarny")

    def test_material_color_is_not_used_as_dial_color(self) -> None:
        enriched = enrich_watch_record(
            {
                "id": "material-color",
                "brand": "Example",
                "model": "Odysseus Honey Gold / Brown / Bracelet",
                "collectionFamily": "Odysseus",
            }
        )

        self.assertEqual(enriched["color"], "brazowy")
        self.assertEqual(enriched["strap"], "bransoleta")

    def test_unknown_movement_and_price_are_not_invented(self) -> None:
        enriched = enrich_watch_record(
            {
                "id": "unknown",
                "brand": "Example",
                "model": "Mystery",
                "caliberType": "Example caliber X1 Hours, Minutes",
            }
        )

        self.assertNotIn("movement", enriched)
        self.assertNotIn("pricePln", enriched)

    def test_report_counts_coverage_before_and_after(self) -> None:
        _, report = enrich_watches(
            [
                {
                    "id": "one",
                    "brand": "Casio",
                    "model": "G-Shock Black",
                    "collectionFamily": "G-Shock",
                },
                {"id": "two", "brand": "Example", "model": "Plain"},
            ]
        )

        self.assertEqual(report["fieldCoverageBefore"]["movement"]["count"], 0)
        self.assertEqual(report["fieldCoverageAfter"]["movement"]["count"], 1)
        self.assertEqual(report["derivedFieldCounts"]["movement"], 1)


if __name__ == "__main__":
    unittest.main()


class WatchMovementSecondStageTests(unittest.TestCase):
    def test_curated_caliber_families_fill_movement(self) -> None:
        examples = {
            "Grand Seiko caliber 9R65 Hours, Minutes, Seconds": "automatyczny",
            "Grand Seiko caliber 9F82 Hours, Minutes, Seconds": "kwarc",
            "ETA caliber 2801-2 Hours, Minutes, Seconds": "mechaniczny",
            "Hamilton caliber H-10 Hours, Minutes, Seconds": "automatyczny",
            "Piaget caliber 430P Hours, Minutes": "mechaniczny",
            "Omega caliber 1456 Hours, Minutes": "kwarc",
        }
        for caliber, expected in examples.items():
            with self.subTest(caliber=caliber):
                enriched = enrich_watch_record(
                    {
                        "id": "example",
                        "brand": "Example",
                        "model": "Example",
                        "caliberType": caliber,
                    }
                )
                self.assertEqual(enriched["movement"], expected)


class WatchCategoryStrapColorRuleTests(unittest.TestCase):
    """Keyword rules for category/strap/colour: fill only when unambiguous."""

    def enrich(self, **record):
        return enrich_watch_record({"id": "example", "brand": "Example", **record})

    def test_category_keywords_in_collection_and_model(self) -> None:
        examples = {
            ("ProPilot", "Big Crown ProPilot Calibre 111"): "pilot",
            ("Klassik", "Klassik 36 Stainless Steel / Silver"): "garniturowy",
            ("Terrasport", "Terrasport I Black"): "sportowy",
            ("Sport", "Orlik 38 Black"): "sportowy",
            ("Escale", "Escale Worldtime Blue"): "gmt",
            ("Rotonde", "Rotonde Second Time Zone Day / Night"): "gmt",
            ("Military", "Military 42 Black"): "field",
            ("Chronographs", "Chronographs Steel"): "chronograf",
            ("Dive", "Dive Watch 300"): "diver",
            ("Art Deco", "Art Deco Oval Silver"): "garniturowy",
            ("Historiques", "Historiques American 1921 Silver"): "garniturowy",
        }
        for (collection, model), expected in examples.items():
            with self.subTest(model=model):
                enriched = self.enrich(collectionFamily=collection, model=model)
                self.assertEqual(enriched["category"], expected)
                self.assertEqual(
                    enriched["dataProvenance"]["category"]["source"], "derived"
                )

    def test_category_from_polish_description(self) -> None:
        enriched = self.enrich(
            model="Model X", desc="Klasyczny zegarek garniturowy z datownikiem."
        )
        self.assertEqual(enriched["category"], "garniturowy")
        self.assertEqual(enriched["dataProvenance"]["category"]["basis"], "desc")

    def test_adjustable_additional_hand_is_gmt_fixed_is_not(self) -> None:
        enriched = self.enrich(
            model="Model X",
            caliberType="Example caliber 1 Hours, Minutes, Additional 24 Hour Hand (adjustable)",
        )
        self.assertEqual(enriched["category"], "gmt")

        fixed = self.enrich(
            model="Model X",
            caliberType="Example caliber 1 Hours, Minutes, Additional 24 Hour Hand (fixed)",
        )
        self.assertNotIn("category", fixed)

    def test_ambiguous_category_words_do_not_fill(self) -> None:
        # "Diversity" is not a diver, "Chronometer" is not a chronograph
        # and "Sporty Elegant" names two styles.  Known collections
        # (Bubble, Metro, Globemaster, X-Series) got explicit rules in
        # QA2 and are covered by test_qa2_collection_category_rules.
        for collection, model in (
            ("Sporty Elegant Line", "DK 105 Blue"),
            ("Diversity Line", "X Diversity Series Blue"),
            ("Chronometer Line", "Chronometer Silver"),
        ):
            with self.subTest(model=model):
                enriched = self.enrich(collectionFamily=collection, model=model)
                self.assertNotIn("category", enriched)

    def test_military_strap_segment_is_not_field_category(self) -> None:
        enriched = self.enrich(
            collectionFamily="Avenger",
            model="Avenger Stainless Steel / Volcano Black / Military / Pin",
            waterResistanceM=300,
        )
        self.assertEqual(enriched["category"], "diver")
        self.assertEqual(enriched["strap"], "pasek")

    def test_strap_segment_and_material_keywords(self) -> None:
        examples = {
            "Datejust 36 Domed / Jubilee / Silver": "bransoleta",
            "Datejust 36 Domed / Oyster / Pink": "bransoleta",
            "Super Antarctic Black / Stainless Steel / Beads of Rice": "bransoleta",
            "Super Antarctic Black / Stainless Steel / Flat Link": "bransoleta",
            "Essence Automatic Black / Croco": "skora",
            "Geosphere Stainless Steel / Black / Bund": "skora",
            "Chronomaster Black / Tropic": "guma",
            "F77 Stainless Steel / Aventurine / Velcro": "pasek",
            "Clifton Club Stainless Steel / White / Sailcloth": "pasek",
            "Essence Leggera Cool Grey / Nylon": "pasek",
            "Model Black FKM Strap": "guma",
            "Model Cordovan Strap": "skora",
        }
        for model, expected in examples.items():
            with self.subTest(model=model):
                self.assertEqual(self.enrich(model=model)["strap"], expected)

    def test_strap_from_polish_description(self) -> None:
        examples = {
            "Zegarek na skórzanym pasku.": "skora",
            "Stalowa bransoleta z mikroregulacją.": "bransoleta",
            "Pasek gumowy, wodoodporny.": "guma",
            "Pasek materiałowy w zestawie.": "pasek",
            "Pasek NATO w zestawie.": "nato",
        }
        for desc, expected in examples.items():
            with self.subTest(desc=desc):
                enriched = self.enrich(model="Model X", desc=desc)
                self.assertEqual(enriched["strap"], expected)
                self.assertEqual(enriched["dataProvenance"]["strap"]["basis"], "desc")

    def test_ambiguous_strap_signals_do_not_fill(self) -> None:
        for model in (
            "Model Calf NATO",  # leather or NATO?
            "Model / Black / Leather Rubber",  # two materials
            "Oyster Perpetual 36 Blue",  # Oyster is the model line here
            "Legacy Machine Golden Jubilee",  # anniversary, not a bracelet
            "Model Tropical Black",  # tropical dial, not a tropic strap
            "Model Year of the Horse",  # no strap material named
        ):
            with self.subTest(model=model):
                self.assertNotIn("strap", self.enrich(model=model))

    def test_color_from_dial_segment(self) -> None:
        examples = {
            "Master Ultra Thin Pink Gold / Eggshell / Alligator": "bezowy",
            "Calatrava White Gold / Bordeaux": "burgundowy",
            "Navy Watch Navy / Stainless Steel / Creme": "bezowy",
            "Navy Watch Valencia / Stainless Steel / White": "bialy",
            "Militare Stainless Steel / Bronze / Leather": "brazowy",
            "Big Bang King Gold / Ceramic / Black": "czarny",
            "Chronograph Stainless Steel / Salmon / Black Matte": "rozowy",
        }
        for model, expected in examples.items():
            with self.subTest(model=model):
                self.assertEqual(self.enrich(model=model)["color"], expected)

    def test_color_from_explicit_dial_phrase(self) -> None:
        self.assertEqual(
            self.enrich(model="Model X", desc="Czarna tarcza z datownikiem.")["color"],
            "czarny",
        )
        self.assertEqual(
            self.enrich(model="Model X", desc="Tarcza: niebieska, pasek gumowy.")["color"],
            "niebieski",
        )
        self.assertEqual(self.enrich(model="Model Green Dial")["color"], "zielony")

    def test_ambiguous_color_signals_do_not_fill(self) -> None:
        for model in (
            "Model Black Blue",  # two colours, no dial segment
            "Model White Gold / Diamond",  # case material, not dial colour
            "Model Bronze",  # case material in the first segment
            "Model Silver Numerals / Black Strap",  # numerals/strap colour
            "Model Skeleton Titanium",  # no colour named
        ):
            with self.subTest(model=model):
                self.assertNotIn("color", self.enrich(model=model))

    def test_hublot_king_gold_skeleton_is_gold_by_manual_decision(self) -> None:
        enriched = enrich_watch_record(
            {
                "id": "timepiecepedia-hublot-411-ox-1180-rx",
                "brand": "Hublot",
                "model": "Big Bang Unico 45 King Gold / Black",
                "ref": "411.OX.1180.RX",
                "color": "czarny",
            }
        )
        self.assertEqual(enriched["color"], "zloty")
        self.assertEqual(
            enriched["dataProvenance"]["color"]["basis"], "manualDecision"
        )

    def test_curated_values_still_win_over_new_rules(self) -> None:
        enriched = self.enrich(
            collectionFamily="ProPilot",
            model="Big Crown ProPilot / Jubilee / Eggshell",
            category="gada",
            strap="skora",
            color="czarny",
        )
        self.assertEqual(enriched["category"], "gada")
        self.assertEqual(enriched["strap"], "skora")
        self.assertEqual(enriched["color"], "czarny")

    def test_complication_tags_from_name_collection_category_and_ref(self) -> None:
        enriched = self.enrich(
            collectionFamily="Grand Complications",
            model="Sky Moon Tourbillon Perpetual Calendar",
        )
        self.assertEqual(
            enriched["complications"],
            ["tourbillon", "grand-complication", "perpetual-calendar"],
        )
        self.assertEqual(
            enriched["dataProvenance"]["complications"]["source"], "derived"
        )

        compressor = self.enrich(
            brand="Longines", model="Heritage Diver", ref="L3.774.4.50.0"
        )
        self.assertIn("compressor", compressor["complications"])

        chrono = self.enrich(model="Rallygraf Panda", category="chronograf")
        self.assertIn("chronograph", chrono["complications"])

    def test_finish_styles_are_not_complications(self) -> None:
        enriched = self.enrich(model="Classic Skeleton Open Heart Day-Date")
        self.assertNotIn("complications", enriched)
        self.assertEqual(enriched["finishStyles"], ["skeleton", "open-heart"])
        self.assertEqual(
            enriched["dataProvenance"]["finishStyles"]["source"], "derived"
        )

        guilloche = self.enrich(
            model="Le Locle Powermatic 80",
            desc="Klasyczny garniturowiec z giloszowaną tarczą.",
        )
        self.assertEqual(guilloche["finishStyles"], ["guilloche"])

        named = self.enrich(model="Type 1 Guilloché")
        self.assertEqual(named["finishStyles"], ["guilloche"])

    def test_complication_tags_do_not_guess_from_description(self) -> None:
        enriched = self.enrich(
            model="Classic Automatic",
            desc="Mechanizm z 40-godzinną rezerwą chodu i alarmem w telefonie.",
        )
        self.assertNotIn("complications", enriched)

    def test_qa2_collection_category_rules(self) -> None:
        self.assertEqual(
            self.enrich(brand="NOMOS Glashütte", collectionFamily="Metro", model="Metro 38")["category"],
            "garniturowy",
        )
        self.assertEqual(
            self.enrich(brand="Mido", collectionFamily="Commander", model="Commander Big Date")["category"],
            "gada",
        )
        self.assertEqual(
            self.enrich(brand="MB&F", collectionFamily="Horological Machines", model="HM9")["category"],
            "luksusowy",
        )

    def test_qa2_strap_from_ref_and_collection(self) -> None:
        self.assertEqual(
            self.enrich(brand="Longines", model="Master Collection", ref="L2.843.4.93.2")["strap"],
            "skora",
        )
        self.assertEqual(
            self.enrich(brand="Hublot", model="Big Bang Unico", ref="411.NX.1170.RX")["strap"],
            "guma",
        )
        self.assertEqual(
            self.enrich(brand="Casio", collectionFamily="G-Shock 6900", model="DW-6900")["strap"],
            "guma",
        )
        self.assertEqual(
            self.enrich(model="Classic / Silver / Pin")["strap"],
            "pasek",
        )

    def test_qa2_dial_material_is_not_case_material_in_description(self) -> None:
        enriched = self.enrich(
            brand="Bvlgari", collectionFamily="Octo", model="Octo",
            caseMaterial="Mother of Pearl", diameterMm=40,
        )
        self.assertIn("tarcza: masa perłowa", enriched["desc"].lower())
        self.assertNotIn("koperta: masa perłowa", enriched["desc"].lower())

        compound = self.enrich(
            model="Classic", caseMaterial="Ceramic, Stainless Steel", diameterMm=41,
        )
        self.assertIn("koperta: ceramika, stal nierdzewna", compound["desc"].lower())

        gold = self.enrich(model="Classic", caseMaterial="18K White Gold", diameterMm=36)
        self.assertIn("koperta: białe złoto 18 karatów", gold["desc"].lower())

    def test_toolwatch_category_from_unambiguous_collections(self) -> None:
        cases = [
            ({"brand": "Damasko", "model": "DS30 Olive", "category": "gada"}, "toolwatch"),
            ({"brand": "Sinn", "model": "556 I", "category": "gada"}, "toolwatch"),
            ({"brand": "Sinn", "collectionFamily": "Diving Watches", "model": "Diving Watch U1"}, "toolwatch"),
            ({"brand": "Hamilton", "model": "Khaki Field Mechanical 38mm", "category": "gada"}, "toolwatch"),
            ({"brand": "Seiko", "model": "5 Sports Field SRPG27"}, "toolwatch"),
            ({"brand": "Citizen", "model": "Promaster Diver BN0150-28E"}, "toolwatch"),
            ({"brand": "Casio", "collectionFamily": "Mudmaster", "model": "G-Shock Mudmaster"}, "toolwatch"),
            ({"brand": "Victorinox", "collectionFamily": "I.N.O.X.", "model": "I.N.O.X. Black"}, "toolwatch"),
            ({"brand": "Timex", "model": "Expedition Scout 40mm"}, "toolwatch"),
            ({"brand": "Marathon", "model": "GSAR"}, "toolwatch"),
        ]
        for record, expected in cases:
            enriched = self.enrich(**record)
            self.assertEqual(enriched["category"], expected, record)
            self.assertIn("toolwatch", enriched["dataProvenance"]["category"]["basis"])

    def test_toolwatch_does_not_guess_from_diver_or_sport_alone(self) -> None:
        self.assertEqual(
            self.enrich(brand="Sinn", collectionFamily="Classic Timepieces", model="1736 Classic")["category"],
            "garniturowy",
        )
        self.assertEqual(
            self.enrich(brand="Seiko", collectionFamily="Prospex Divers", model="Prospex Diver")["category"],
            "diver",
        )
        self.assertEqual(
            self.enrich(brand="Hamilton", collectionFamily="Jazzmaster", model="Jazzmaster Viewmatic", category="garniturowy")["category"],
            "garniturowy",
        )

    def test_seiko_5_sports_without_field_is_gada(self) -> None:
        # Sebastian's decision 2026-12-30: Seiko 5 Sports is GADA,
        # the Field variant stays a toolwatch.
        enriched = self.enrich(
            brand="Seiko",
            collectionFamily="5 Sports",
            model="5 Sports Sports Style SRPD51K1",
            category="sportowy",
        )
        self.assertEqual(enriched["category"], "gada")
        self.assertIn(
            "gada-manualDecision",
            enriched["dataProvenance"]["category"]["basis"],
        )
        self.assertEqual(
            self.enrich(brand="Seiko", model="5 Sports Field SRPG27")["category"],
            "toolwatch",
        )

    def test_trio_gap_rules(self) -> None:
        self.assertEqual(
            self.enrich(brand="A. Lange & Söhne", collectionFamily="Lange 1", model="Lange 1")["category"],
            "garniturowy",
        )
        self.assertEqual(
            self.enrich(brand="Patek Philippe", collectionFamily="Aquanaut", model="Aquanaut")["category"],
            "gada",
        )
        self.assertEqual(
            self.enrich(brand="Nivada Grenchen", collectionFamily="F77", model="F77")["category"],
            "diver",
        )
        self.assertEqual(
            self.enrich(brand="Swatch", collectionFamily="Sistem 51", model="Sistem51")["strap"],
            "pasek",
        )
        self.assertEqual(
            self.enrich(brand="Unimatic", collectionFamily="Modello Uno", model="Modello Uno")["strap"],
            "pasek",
        )
        self.assertEqual(
            self.enrich(brand="Hamilton", model="Jazzmaster Quartz 32 Stainless Steel / Rose / Bracelet")["color"],
            "rozowy",
        )

    def test_strap_ref_codes_and_collections_kursy(self) -> None:
        cases = [
            # Swatch Group: trzecia grupa ref, tez format zwarty.
            ({"brand": "Certina", "model": "DS Podium", "ref": "C0014271105700"}, "bransoleta"),
            ({"brand": "Tissot", "model": "Seastar", "ref": "T066.427.17.057.01"}, "guma"),
            ({"brand": "Certina", "model": "DS Pilot", "ref": "C024.617.16.042.00"}, "pasek"),
            ({"brand": "Breguet", "model": "Tourbillon", "ref": "3795BR/1E/9WU"}, "skora"),
            ({"brand": "Parmigiani Fleurier", "model": "Tonda", "ref": "PFC222-1200100-HA3141"}, "skora"),
            ({"brand": "TAG Heuer", "model": "Aquaracer", "ref": "CAN1012.BA0821"}, "bransoleta"),
            ({"brand": "Frederique Constant", "model": "Moonphase", "ref": "FC-712MN4H6"}, "pasek"),
            ({"brand": "A. Lange & Söhne", "model": "Saxonia", "ref": "105.021"}, "skora"),
            ({"brand": "Omega", "collectionFamily": "Constellation", "model": "Constellation", "ref": "111.10.36.20.52.001"}, "bransoleta"),
            ({"brand": "NOMOS Glashütte", "collectionFamily": "Tangente", "model": "Tangente"}, "pasek"),
            ({"brand": "Patek Philippe", "collectionFamily": "Aquanaut", "model": "Aquanaut"}, "guma"),
            ({"brand": "MB&F", "collectionFamily": "Legacy Machines", "model": "Legacy Machine"}, "pasek"),
        ]
        for kwargs, expected in cases:
            with self.subTest(**kwargs):
                self.assertEqual(self.enrich(**kwargs)["strap"], expected)

    def test_casual_category_merges_into_gada(self) -> None:
        self.assertEqual(self.enrich(category="codzienny")["category"], "gada")
        self.assertEqual(self.enrich(category="everyday")["category"], "gada")
        self.assertEqual(
            self.enrich(brand="Casio", model="Digital F-91")["category"], "gada"
        )

    def test_skeleton_accent_colour_is_not_dial_colour(self) -> None:
        enriched = self.enrich(
            brand="Bell & Ross",
            model="BR 05 Stainless Steel / Skeleton Blue / Strap",
            color="niebieski",
        )
        self.assertIn("skeleton", enriched["finishStyles"])
        self.assertNotIn("color", enriched)
        schwarz = self.enrich(
            id="timepiecepedia-schwarz-etienne-wcf22tse03ss01aa",
            brand="Schwarz Etienne",
            model="La Chaux-de-Fonds Petite Seconde Retrograde Tourbillon White Gold / Turquoise Lapis Lazuli",
            caseMaterial="Lapis Lazuli",
        )
        self.assertEqual(schwarz["color"], "srebrny")
        self.assertIn("skeleton", schwarz["finishStyles"])

    def test_strap_ref_codes_swiezosc(self) -> None:
        cases = [
            # Hamilton: szosta cyfra po H, 1 = bransoleta, inne = pasek.
            ({"brand": "Hamilton", "model": "Jazzmaster Auto Chrono", "ref": "H32586111"}, "bransoleta"),
            ({"brand": "Hamilton", "model": "Jazzmaster Open Heart", "ref": "H32215730"}, "pasek"),
            # Zenith: sufiks .M bransoleta, .R guma, .C pasek.
            ({"brand": "Zenith", "model": "El Primero Stratos", "ref": "03.2061.405/21.M2060"}, "bransoleta"),
            ({"brand": "Zenith", "model": "El Primero Stratos", "ref": "03.2066.405/69.R515"}, "guma"),
            ({"brand": "Zenith", "model": "Pilot Type 20", "ref": "03.1930.681/21.C723"}, "pasek"),
            # Vacheron Constantin Overseas: /1xxX- i /B01A- bransoleta,
            # /0xxX- i /2xxX- pasek.
            ({"brand": "Vacheron Constantin", "collectionFamily": "Overseas",
              "model": "Overseas Date", "ref": "4500V/110A-B483"}, "bransoleta"),
            ({"brand": "Vacheron Constantin", "collectionFamily": "Overseas",
              "model": "Overseas Automatic", "ref": "47040/B01A-9093"}, "bransoleta"),
            ({"brand": "Vacheron Constantin", "collectionFamily": "Overseas",
              "model": "Overseas Quartz", "ref": "1205V/000R-B592"}, "pasek"),
            ({"brand": "Vacheron Constantin", "collectionFamily": "Overseas",
              "model": "Overseas Chronograph", "ref": "5520V/210A-B481"}, "pasek"),
            # Marka z kropka: "H. Moser & Cie." (bez kropki klucze byly martwe).
            ({"brand": "H. Moser & Cie.", "collectionFamily": "Endeavour",
              "model": "Endeavour Centre Seconds"}, "skora"),
            ({"brand": "H. Moser & Cie.", "collectionFamily": "Pioneer",
              "model": "Pioneer Centre Seconds"}, "pasek"),
            ({"brand": "H. Moser & Cie.", "collectionFamily": "Streamliner",
              "model": "Streamliner Centre Seconds"}, "bransoleta"),
            ({"brand": "H. Moser & Cie.", "collectionFamily": "Streamliner",
              "model": "Streamliner Undefeated"}, "pasek"),
            # Marki nigdy na bransolecie i poprawiona nazwa Van der Gang.
            ({"brand": "Bremont", "collectionFamily": "Solo", "model": "Solo 43"}, "pasek"),
            ({"brand": "Van der Gang Watches", "collectionFamily": "Gents",
              "model": "Gents"}, "skora"),
            # Kolekcje z analizy brakow.
            ({"brand": "Montblanc", "collectionFamily": "Heritage",
              "model": "Heritage Spirit"}, "pasek"),
            ({"brand": "Piaget", "collectionFamily": "Polo", "model": "Polo 40"}, "skora"),
            ({"brand": "Steinhart", "collectionFamily": "Diver",
              "model": "Ocean One"}, "bransoleta"),
        ]
        for kwargs, expected in cases:
            with self.subTest(**kwargs):
                self.assertEqual(self.enrich(**kwargs)["strap"], expected)

    def test_color_ref_codes_and_tokens_swiezosc(self) -> None:
        cases = [
            # Orient: ostatnia litera ref koduje kolor tarczy.
            ({"brand": "Orient", "collectionFamily": "Mako", "model": "Mako II",
              "ref": "FAA02001B"}, "czarny"),
            ({"brand": "Orient", "collectionFamily": "Bambino", "model": "Version 4",
              "ref": "FAC08004D0"}, "niebieski"),
            ({"brand": "Orient", "collectionFamily": "Bambino", "model": "Small Seconds",
              "ref": "RA-AP0002S"}, "bialy"),
            # Maurice Lacroix: kod tarczy 430 czarny, 110 srebrny.
            ({"brand": "Maurice Lacroix", "collectionFamily": "Aikon",
              "model": "Aikon Automatic 39", "ref": "AI6008-SS002-430-1"}, "czarny"),
            ({"brand": "Maurice Lacroix", "collectionFamily": "Eliros",
              "model": "Eliros Date", "ref": "EL1118-SS001-110-1"}, "srebrny"),
            ({"brand": "San Martin", "collectionFamily": "Dive Watches",
              "model": "Vintage Submariner Homage", "ref": "SN004-G"}, "czarny"),
            ({"brand": "Steeldive", "collectionFamily": "Dress Collection",
              "model": "Bauhaus", "ref": "SD1986"}, "bialy"),
            ({"brand": "Romain Jerome", "collectionFamily": "Moon-DNA",
              "model": "Moon Orbiter GMT", "ref": "RJ.M.AU.030.01"}, "czarny"),
            ({"brand": "Piaget", "collectionFamily": "Polo",
              "model": "Polo 40 White Gold Full Diamond", "ref": "G0A36226"}, "srebrny"),
            ({"brand": "Breguet", "collectionFamily": "Classique Complications",
              "model": "Tourbillon Messidor Rose Gold", "ref": "5335BR/42/9W6"}, "srebrny"),
            ({"brand": "Credor", "collectionFamily": "Eichi", "model": "Eichi II",
              "ref": "GBLT997"}, "bialy"),
        ]
        for kwargs, expected in cases:
            with self.subTest(**kwargs):
                self.assertEqual(self.enrich(**kwargs)["color"], expected)
        # Kod 330 Maurice Lacroix jest niejednoznaczny i zostaje pusty.
        self.assertNotIn(
            "color",
            self.enrich(
                brand="Maurice Lacroix", collectionFamily="Aikon",
                model="Aikon Chronograph", ref="AI1018-SS001-330-1",
            ),
        )

    def test_skeleton_colour_from_code_is_not_dial_colour(self) -> None:
        # Kod tarczy Bregueta daje srebrny, ale skeleton nie ma koloru
        # tarczy z akcentu/kodu; manualny zloty Hublot zostaje.
        enriched = self.enrich(
            brand="Breguet",
            collectionFamily="Classique Complications",
            model="Tourbillon Perpetual Calendar Skeleton 3795 Rose Gold / Silver",
            ref="3795BR/1E/9WU",
        )
        self.assertIn("skeleton", enriched["finishStyles"])
        self.assertNotIn("color", enriched)
        hublot = self.enrich(
            id="timepiecepedia-hublot-411-ox-1180-rx",
            brand="Hublot",
            collectionFamily="Big Bang",
            model="Big Bang Unico King Gold Skeleton Black",
            ref="411.OX.1180.RX",
        )
        self.assertEqual(hublot["color"], "zloty")

    def test_collection_categories_swiezosc(self) -> None:
        cases = [
            ({"brand": "Dietrich", "collectionFamily": "OT", "model": "OT-6"}, "sportowy"),
            ({"brand": "Ressence", "collectionFamily": "Type 5", "model": "Type 5 Black"}, "diver"),
            ({"brand": "Seiko", "collectionFamily": "Mechanical",
              "model": "Mechanical Stainless Steel / Blue / Bracelet"}, "gada"),
            ({"brand": "Hublot", "collectionFamily": "Big Bang",
              "model": "Big Bang Meca-10 Nicky Jam Ceramic"}, "sportowy"),
            ({"brand": "Roger W. Smith", "collectionFamily": "Series",
              "model": "First Production Series"}, "garniturowy"),
            ({"brand": "Panerai", "collectionFamily": "Luminor",
              "model": "Luminor Diamond set"}, "diver"),
            # Tokeny: cocktail wygrywa z kolekcja Mechanical (gada).
            ({"brand": "Seiko", "collectionFamily": "Mechanical",
              "model": "Cocktail Time Ishigaki Shinobu"}, "garniturowy"),
            ({"brand": "Bremont", "collectionFamily": "Special & Limited",
              "model": "Wright Flyer Rose Gold"}, "chronograf"),
            ({"brand": "Rolex", "collectionFamily": "Milgauss", "model": "Milgauss Black"}, "gada"),
        ]
        for kwargs, expected in cases:
            with self.subTest(**kwargs):
                self.assertEqual(self.enrich(**kwargs)["category"], expected)
