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
