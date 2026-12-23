from __future__ import annotations

import unittest

from scripts import watch_imports


class WatchImportsTests(unittest.TestCase):
    def test_normalized_brand_and_reference_reject_definite_duplicate(self) -> None:
        existing = [
            {
                "id": "nomos-tangente",
                "brand": "NOMOS Glashütte",
                "model": "Tangente",
                "ref": "A-123.45",
            }
        ]
        candidate = {
            "id": "imported-tangente",
            "brand": "Nomos Glashutte",
            "model": "Other display name",
            "ref": "a 12345",
        }

        result = watch_imports.classify_import_record(candidate, existing)

        self.assertEqual(result["status"], "rejected_duplicate")
        self.assertEqual(result["reason"], "brand_and_reference_match")
        self.assertEqual(result["matchIds"], ["nomos-tangente"])

    def test_no_reference_uses_brand_model_color_and_dimensions(self) -> None:
        existing = [
            {
                "id": "field-existing",
                "brand": "Example",
                "model": "Field-38",
                "color": "Black",
                "diameterMm": 38,
                "thicknessMm": 10,
            }
        ]
        candidate = {
            "id": "field-imported",
            "brand": "EXAMPLE",
            "model": "Field 38",
            "color": "black",
            "caseDiameterMm": 38,
            "thicknessMm": 10.0,
        }

        result = watch_imports.classify_import_record(candidate, existing)

        self.assertEqual(result["status"], "rejected_duplicate")
        self.assertEqual(
            result["reason"], "brand_model_color_dimensions_match"
        )

    def test_staging_rejects_duplicate_reference_without_merging(self) -> None:
        existing = [
            {
                "id": "existing-watch",
                "brand": "Example",
                "model": "Model A",
                "ref": "A-100",
            }
        ]
        incoming = {
            "id": "incoming-watch",
            "brand": "EXAMPLE",
            "model": "Model A revised",
            "ref": "a100",
            "color": "blue",
        }

        staging = watch_imports.stage_import_records(
            [incoming], existing, "supplier.json"
        )

        self.assertEqual(len(staging["records"]), 1)
        self.assertEqual(
            staging["records"][0]["_staging"]["status"], "rejected_duplicate"
        )
        self.assertEqual(staging["records"][0]["id"], "incoming-watch")
        self.assertEqual(staging["records"][0]["model"], "Model A revised")

    def test_incomplete_or_conflicting_match_requires_review(self) -> None:
        existing = [
            {
                "id": "field-existing",
                "brand": "Example",
                "model": "Field 38",
                "color": "black",
                "diameterMm": 38,
            }
        ]
        candidate = {
            "id": "field-imported",
            "brand": "Example",
            "model": "Field-38",
            "color": "black",
            "diameterMm": 38,
            "thicknessMm": 10,
        }

        result = watch_imports.classify_import_record(candidate, existing)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["matchIds"], ["field-existing"])

    def test_staging_keeps_watch_fields_and_records_source(self) -> None:
        candidate = {
            "id": "new-watch",
            "brand": "Example",
            "model": "New Model",
            "color": "blue",
            "customField": "kept",
        }

        staging = watch_imports.stage_import_records(
            [candidate], [], "supplier-feed.json", staged_at="2026-12-23T00:00:00+00:00"
        )
        staged = staging["records"][0]

        self.assertEqual(staged["id"], candidate["id"])
        self.assertEqual(staged["customField"], "kept")
        self.assertEqual(
            staged["_staging"]["source"]["file"], "supplier-feed.json"
        )
        self.assertEqual(staged["_staging"]["status"], "pending")

    def test_needs_review_requires_explicit_approval(self) -> None:
        existing = [
            {
                "id": "old-watch",
                "brand": "Example",
                "model": "Field 38",
                "color": "black",
                "diameterMm": 38,
            }
        ]
        staging = watch_imports.stage_import_records(
            [
                {
                    "id": "review-watch",
                    "brand": "Example",
                    "model": "Field-38",
                    "color": "black",
                    "diameterMm": 38,
                    "thicknessMm": 10,
                    "sourceUrl": "https://feed.example/watch",
                }
            ],
            existing,
            "supplier-feed.json",
        )
        accepted_document = {"schemaVersion": 1, "records": []}

        accepted, updated_staging, summary = watch_imports.accept_staged_records(
            staging, existing, accepted_document
        )

        self.assertEqual(summary["acceptedIds"], [])
        self.assertEqual(summary["needsReviewIds"], ["review-watch"])
        self.assertEqual(accepted["records"], [])

        accepted, updated_staging, summary = watch_imports.accept_staged_records(
            updated_staging,
            existing,
            accepted,
            approve_ids={"review-watch"},
        )

        self.assertEqual(summary["acceptedIds"], ["review-watch"])
        self.assertEqual(accepted["records"][0]["watch"]["sourceUrl"], "https://feed.example/watch")
        self.assertEqual(
            accepted["records"][0]["source"],
            {"file": "supplier-feed.json", "stagedAt": staging["source"]["stagedAt"]},
        )
        self.assertEqual(
            updated_staging["records"][0]["_staging"]["status"], "accepted"
        )


if __name__ == "__main__":
    unittest.main()