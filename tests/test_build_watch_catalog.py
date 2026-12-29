from __future__ import annotations

import json
import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import build_watch_catalog


ROOT_DIR = Path(__file__).resolve().parent.parent


class BuildWatchCatalogTests(unittest.TestCase):
    def test_real_dataset_preserves_all_ids_in_chunks(self) -> None:
        watches = json.loads((ROOT_DIR / "watches.json").read_text(encoding="utf-8"))
        brands = json.loads(
            (ROOT_DIR / "data/brands.json").read_text(encoding="utf-8")
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "catalog"
            export = build_watch_catalog.build_export(watches, brands)
            build_watch_catalog.write_export(export, output_dir)

            index = json.loads(
                (output_dir / "search-index.json").read_text(encoding="utf-8")
            )
            chunked_watches = []
            for chunk in index["chunks"]:
                chunked_watches.extend(
                    json.loads((output_dir / chunk["file"]).read_text(encoding="utf-8"))
                )
            report = json.loads(
                (output_dir / "validation-report.json").read_text(encoding="utf-8")
            )

        expected_ids = [watch["id"] for watch in watches]
        self.assertEqual(len(expected_ids), len(watches))
        self.assertEqual([watch["id"] for watch in chunked_watches], expected_ids)
        self.assertEqual([item["id"] for item in index["items"]], expected_ids)
        self.assertEqual([chunk["count"] for chunk in index["chunks"]], [500, len(watches) - 500])
        self.assertTrue(all(chunk["count"] <= 500 for chunk in index["chunks"]))
        self.assertTrue(
            {"desc", "priceUpdatedAt", "lugToLugMm", "lugToLugEstimatedMm"}
            <= set(index["items"][0])
        )
        self.assertEqual(report["uniqueWatchIdCount"], len(watches))
        self.assertEqual(report["brandCount"], len(brands["brands"]))
        self.assertFalse(
            any(issue["code"] == "brand_count_mismatch" for issue in report["errors"])
        )
        self.assertFalse(
            any(issue["code"] == "unmatched_brand" for issue in report["errors"])
        )

    def test_similar_models_keep_separate_ids_and_report_candidate(self) -> None:
        watches = [
            {
                "id": "watch-black",
                "brand": "Example",
                "model": "Field 38",
                "color": "black",
            },
            {
                "id": "watch-blue",
                "brand": "Example",
                "model": "Field-38",
                "color": "blue",
            },
        ]
        brands = {"count": 1, "brands": [{"id": "example", "name": "Example"}]}

        export = build_watch_catalog.build_export(watches, brands)

        self.assertEqual(
            [item["id"] for item in export["index"]["items"]],
            ["watch-black", "watch-blue"],
        )
        self.assertEqual(
            [record["id"] for record in export["chunks"][0]["records"]],
            ["watch-black", "watch-blue"],
        )
        duplicate_warnings = [
            issue
            for issue in export["report"]["warnings"]
            if issue["code"] == "possible_duplicate_group"
        ]
        self.assertEqual(len(duplicate_warnings), 1)
        self.assertEqual(
            duplicate_warnings[0]["watchIds"], ["watch-black", "watch-blue"]
        )

    def test_report_contains_validation_errors_without_dropping_records(self) -> None:
        watches = [
            {"id": "duplicate-id", "brand": "Unknown", "model": "One"},
            {"id": "duplicate-id", "brand": "Example", "model": "Two"},
        ]
        brands = {"count": 2, "brands": [{"id": "example", "name": "Example"}]}

        export = build_watch_catalog.build_export(watches, brands)
        error_codes = {issue["code"] for issue in export["report"]["errors"]}

        self.assertIn("brand_count_mismatch", error_codes)
        self.assertIn("unmatched_brand", error_codes)
        self.assertIn("duplicate_watch_id", error_codes)
        self.assertEqual(export["report"]["watchCount"], 2)
        self.assertEqual(len(export["index"]["items"]), 2)
        self.assertEqual(len(export["chunks"][0]["records"]), 2)

    def test_chunk_size_cannot_exceed_500(self) -> None:
        with self.assertRaises(ValueError):
            build_watch_catalog.build_export(
                [], {"count": 0, "brands": []}, chunk_size=501
            )

    def test_import_acceptance_regenerates_additional_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watches_path = root / "watches.json"
            brands_path = root / "brands.json"
            import_path = root / "supplier-feed.json"
            output_dir = root / "catalog"
            base_watches = [
                {
                    "id": f"example-{index:03d}",
                    "brand": "Example",
                    "model": f"Model {index:03d}",
                    "ref": f"REF-{index:03d}",
                    "diameterMm": 38,
                    "thicknessMm": 10,
                }
                for index in range(500)
            ]
            new_watch = {
                "id": "example-new",
                "brand": "Example",
                "model": "New Model",
                "ref": "REF-NEW",
                "diameterMm": 39,
                "thicknessMm": 10,
                "supplierNote": "source payload preserved",
            }
            watches_path.write_text(json.dumps(base_watches), encoding="utf-8")
            original_source = watches_path.read_bytes()
            brands_path.write_text(
                json.dumps({"count": 1, "brands": [{"id": "example", "name": "Example"}]}),
                encoding="utf-8",
            )
            import_path.write_text(json.dumps([new_watch]), encoding="utf-8")

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches",
                    str(watches_path),
                    "--brands",
                    str(brands_path),
                    "--output-dir",
                    str(output_dir),
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)
            self.assertTrue((output_dir / "watches-001.json").exists())
            self.assertFalse((output_dir / "watches-002.json").exists())

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches",
                    str(watches_path),
                    "--brands",
                    str(brands_path),
                    "--output-dir",
                    str(output_dir),
                    "--stage-import",
                    str(import_path),
                    "--source",
                    "supplier-feed",
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)

            staging = json.loads(
                (output_dir / "staged-imports.json").read_text(encoding="utf-8")
            )
            self.assertEqual(staging["records"][0]["_staging"]["status"], "pending")
            self.assertEqual(
                staging["records"][0]["_staging"]["source"]["file"],
                "supplier-feed",
            )

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches",
                    str(watches_path),
                    "--brands",
                    str(brands_path),
                    "--output-dir",
                    str(output_dir),
                    "--accept-staged",
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)

            index = json.loads(
                (output_dir / "search-index.json").read_text(encoding="utf-8")
            )
            chunks = [
                json.loads((output_dir / chunk["file"]).read_text(encoding="utf-8"))
                for chunk in index["chunks"]
            ]
            report = json.loads(
                (output_dir / "validation-report.json").read_text(encoding="utf-8")
            )
            accepted = json.loads(
                (output_dir / "accepted-imports.json").read_text(encoding="utf-8")
            )

            self.assertEqual([len(chunk) for chunk in chunks], [500, 1])
            self.assertEqual(
                [item["id"] for item in index["items"]],
                [watch["id"] for watch in base_watches] + ["example-new"],
            )
            self.assertEqual(report["importAcceptance"]["acceptedIds"], ["example-new"])
            self.assertEqual(
                accepted["records"][0]["source"]["file"], "supplier-feed"
            )
            self.assertEqual(watches_path.read_bytes(), original_source)

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches",
                    str(watches_path),
                    "--brands",
                    str(brands_path),
                    "--output-dir",
                    str(output_dir),
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)
            regenerated = json.loads(
                (output_dir / "search-index.json").read_text(encoding="utf-8")
            )
            self.assertEqual(regenerated["watchCount"], 501)
            self.assertEqual(watches_path.read_bytes(), original_source)

    def test_timepiecepedia_csv_batch_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watches_path = root / "watches.json"
            brands_path = root / "brands.json"
            source_path = root / "references.csv"
            output_dir = root / "catalog"
            staging_path = output_dir / "timepiecepedia-batch.json"
            base_watches = [
                {
                    "id": "example-old",
                    "brand": "Example",
                    "model": "Existing Model",
                    "ref": "OLD-1",
                    "diameterMm": 38,
                    "thicknessMm": 10,
                }
            ]
            watches_path.write_text(json.dumps(base_watches), encoding="utf-8")
            original_source = watches_path.read_bytes()
            brands_path.write_text(
                json.dumps({"count": 1, "brands": [{"id": "example", "name": "Example"}]}),
                encoding="utf-8",
            )
            with source_path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "brand", "family", "reference", "name", "movement",
                        "material", "diameter_mm", "water_resistance",
                        "year_produced", "image_url", "url",
                    ],
                )
                writer.writeheader()
                writer.writerows(
                    [
                        {
                            "brand": "NewBrand",
                            "family": "Alpha Family",
                            "reference": "N-1",
                            "name": "Alpha One",
                            "movement": "Caliber A1",
                            "material": "Steel",
                            "diameter_mm": "39.00",
                            "water_resistance": "100.00 m",
                            "year_produced": "2024",
                            "image_url": "https://images.example/do-not-import.jpg",
                            "url": "https://source.example/newbrand/n-1",
                        },
                        {
                            "brand": "Example",
                            "family": "Existing Family",
                            "reference": "OLD-1",
                            "name": "Duplicate of Existing",
                            "movement": "Caliber E1",
                            "material": "Steel",
                            "diameter_mm": "38.00",
                            "water_resistance": "50.00 m",
                            "year_produced": "2020",
                            "image_url": "https://images.example/duplicate.jpg",
                            "url": "https://source.example/example/old-1",
                        },
                        {
                            "brand": "OtherBrand",
                            "family": "Beta Family",
                            "reference": "O-1",
                            "name": "Beta One",
                            "movement": "Caliber B1",
                            "material": "Titanium",
                            "diameter_mm": "40.00",
                            "water_resistance": "200.00 m",
                            "year_produced": "2023",
                            "image_url": "https://images.example/do-not-import-2.jpg",
                            "url": "https://source.example/otherbrand/o-1",
                        },
                        {
                            "brand": "NewBrand",
                            "family": "Alpha Family",
                            "reference": "N-2",
                            "name": "Alpha Two",
                            "movement": "Caliber A2",
                            "material": "Steel",
                            "diameter_mm": "40.00",
                            "water_resistance": "100.00 m",
                            "year_produced": "2025",
                            "image_url": "https://images.example/do-not-import-3.jpg",
                            "url": "https://source.example/newbrand/n-2",
                        },
                    ]
                )

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches", str(watches_path),
                    "--brands", str(brands_path),
                    "--output-dir", str(output_dir),
                    "--stage-import", str(source_path),
                    "--input-format", "timepiecepedia-csv",
                    "--batch-size", "3",
                    "--source", "timepiecepedia-test-feed",
                    "--staging-file", str(staging_path),
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)

            staged = json.loads(staging_path.read_text(encoding="utf-8"))
            self.assertEqual(staged["batch"]["selectedRecordCount"], 3)
            self.assertEqual(staged["batch"]["skippedPreviouslyProcessed"], 0)
            self.assertEqual(
                [record["_staging"]["status"] for record in staged["records"]].count("pending"),
                2,
            )
            duplicate = next(
                record for record in staged["records"]
                if record["_staging"]["status"] == "rejected_duplicate"
            )
            self.assertEqual(duplicate["_staging"]["reason"], "brand_and_reference_match")
            for record in staged["records"]:
                self.assertNotIn("imageUrl", record)
                self.assertNotIn("image_url", record)
                self.assertNotIn("desc", record)
                self.assertTrue(record["sourceUrl"].startswith("https://source.example/"))
            self.assertTrue(all(record.get("caliberType") for record in staged["records"]))

            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches", str(watches_path),
                    "--brands", str(brands_path),
                    "--output-dir", str(output_dir),
                    "--chunk-size", "2",
                    "--accept-staged",
                    "--staging-file", str(staging_path),
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)

            updated_brands = json.loads(brands_path.read_text(encoding="utf-8"))
            accepted = json.loads(
                (output_dir / "accepted-imports.json").read_text(encoding="utf-8")
            )
            index = json.loads(
                (output_dir / "search-index.json").read_text(encoding="utf-8")
            )
            self.assertEqual(updated_brands["count"], len(updated_brands["brands"]))
            self.assertEqual(updated_brands["count"], 3)
            self.assertEqual(len(accepted["records"]), 2)
            self.assertEqual(index["watchCount"], 3)
            self.assertEqual([chunk["count"] for chunk in index["chunks"]], [2, 1])
            self.assertEqual(watches_path.read_bytes(), original_source)
            self.assertTrue(
                all("imageUrl" not in record["watch"] for record in accepted["records"])
            )

            second_staging_path = output_dir / "timepiecepedia-batch-002.json"
            with patch(
                "sys.argv",
                [
                    "build_watch_catalog.py",
                    "--watches", str(watches_path),
                    "--brands", str(brands_path),
                    "--output-dir", str(output_dir),
                    "--stage-import", str(source_path),
                    "--input-format", "timepiecepedia-csv",
                    "--batch-size", "10",
                    "--source", "timepiecepedia-test-feed",
                    "--staging-file", str(second_staging_path),
                ],
            ):
                self.assertEqual(build_watch_catalog.main(), 0)
            second_staging = json.loads(second_staging_path.read_text(encoding="utf-8"))
            self.assertEqual(second_staging["batch"]["skippedPreviouslyProcessed"], 3)
            self.assertEqual(second_staging["batch"]["selectedRecordCount"], 1)
            self.assertEqual(second_staging["records"][0]["ref"], "N-2")


if __name__ == "__main__":
    unittest.main()