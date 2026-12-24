from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import suggest_overrides


class SuggestOverridesTests(unittest.TestCase):
    def test_suggestions_keep_exact_candidates_in_needs_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watches_path = root / "watches.json"
            suggestions_path = root / "suggestions.json"
            overrides_path = root / "overrides.json"
            overrides_path.write_text("{}", encoding="utf-8")
            watches_path.write_text(
                json.dumps(
                    [
                        {
                            "id": "casio-f91w",
                            "brand": "Casio",
                            "model": "F-91W-1YER",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            with (
                patch(
                    "sys.argv",
                    [
                        "suggest_overrides.py",
                        "--watches",
                        str(watches_path),
                        "--suggestions",
                        str(suggestions_path),
                        "--overrides", str(overrides_path),
                        "--wikimedia",
                        "--sources",
                        "commons",
                        "--limit",
                        "1",
                    ],
                ),
                patch.object(
                    suggest_overrides,
                    "collect_candidates",
                    return_value=(
                        "https://images.example/F-91W-1YER.jpg",
                        "commons:exact-ref",
                        [{"referenceMatch": True}],
                        [],
                    ),
                ),
            ):
                self.assertEqual(suggest_overrides.main(), 0)
            entry = json.loads(suggestions_path.read_text(encoding="utf-8"))[
                "casio-f91w"
            ]

        self.assertEqual(entry["imageReviewStatus"], "needs_review")
        self.assertEqual(
            entry["candidateImageUrl"],
            "https://images.example/F-91W-1YER.jpg",
        )
        self.assertIn("Potwierdź ręcznie", entry["imageReviewReason"])

    def test_candidate_selection_requires_exact_model_reference(self) -> None:
        candidates = [
            {
                "source": "commons",
                "query": "Casio F-91W-1YER watch",
                "url": "https://images.example/nearby-model.jpg",
                "title": "Casio F-91W-1ER",
                "description": "Product photo",
            },
            {
                "source": "commons",
                "query": "Casio F-91W-1YER watch",
                "url": "https://images.example/exact-model.jpg",
                "title": "Casio F-91W-1YER",
                "description": "Official product photo",
            },
        ]
        with patch.object(suggest_overrides, "search_commons", return_value=candidates):
            image_url, _, results, _ = suggest_overrides.collect_candidates(
                "Casio",
                "F-91W-1YER",
                ["commons"],
                "test-agent",
            )

        self.assertEqual(image_url, "https://images.example/exact-model.jpg")
        self.assertEqual(
            [candidate["referenceMatch"] for candidate in results],
            [True, False],
        )

    def test_candidate_without_exact_reference_is_not_selected(self) -> None:
        candidate = {
            "source": "commons",
            "query": "Casio F-91W-1YER watch",
            "url": "https://images.example/nearby-model.jpg",
            "title": "Casio F-91W-1ER",
            "description": "Product photo",
        }
        with patch.object(suggest_overrides, "search_commons", return_value=[candidate]):
            image_url, _, results, _ = suggest_overrides.collect_candidates(
                "Casio",
                "F-91W-1YER",
                ["commons"],
                "test-agent",
            )

        self.assertIsNone(image_url)
        self.assertFalse(results[0]["referenceMatch"])

    def test_case_size_alone_does_not_count_as_model_reference(self) -> None:
        candidate = {
            "title": "Acme 38mm Field",
            "description": "",
            "url": "https://images.example/acme-38mm.jpg",
        }

        self.assertFalse(
            suggest_overrides._contains_exact_reference("Acme Field 38mm", candidate)
        )

    def test_apply_suggestions_requires_explicit_image_review_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            suggestions_path = Path(temp_dir) / "suggestions.json"
            overrides_path = Path(temp_dir) / "overrides.json"
            suggestion = {
                "watch-1": {
                    "approved": True,
                    "candidateImageUrl": "https://images.example/watch.jpg",
                    "imageReviewStatus": "needs_review",
                }
            }
            suggestions_path.write_text(json.dumps(suggestion), encoding="utf-8")
            overrides_path.write_text("{}", encoding="utf-8")

            suggest_overrides.apply_suggestions(
                suggestions_path,
                overrides_path,
                include_estimated_l2l=False,
                overwrite_existing=False,
                dry_run=False,
            )
            unapplied = json.loads(overrides_path.read_text(encoding="utf-8"))
            self.assertNotIn("watch-1", unapplied)

            suggestion["watch-1"]["imageReviewStatus"] = "approved"
            suggestions_path.write_text(json.dumps(suggestion), encoding="utf-8")
            suggest_overrides.apply_suggestions(
                suggestions_path,
                overrides_path,
                include_estimated_l2l=False,
                overwrite_existing=False,
                dry_run=False,
            )
            applied = json.loads(overrides_path.read_text(encoding="utf-8"))

        self.assertEqual(
            applied["watch-1"]["imageUrl"],
            "https://images.example/watch.jpg",
        )


if __name__ == "__main__":
    unittest.main()
