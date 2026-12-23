from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from scripts import sync_watches_thumbnails


class SyncWatchThumbnailsTests(unittest.TestCase):
    def test_extract_source_url_reads_image_url_from_overrides(self) -> None:
        image_url = "https://images.example/watch.jpg"

        self.assertEqual(
            sync_watches_thumbnails.extract_source_url({"imageUrl": image_url}),
            image_url,
        )

    def test_thumbnail_padding_preserves_aspect_ratio_and_white_background(self) -> None:
        source = io.BytesIO()
        Image.new("RGB", (200, 100), (220, 20, 20)).save(source, format="PNG")

        webp_bytes, width, height, image_format = (
            sync_watches_thumbnails.to_centered_webp_400(source.getvalue())
        )

        with Image.open(io.BytesIO(webp_bytes)) as result:
            rgb = result.convert("RGB")
            red_columns = [
                x
                for x in range(rgb.width)
                if rgb.getpixel((x, 200))[0] > 170
                and rgb.getpixel((x, 200))[1] < 80
            ]
            red_rows = [
                y
                for y in range(rgb.height)
                if rgb.getpixel((200, y))[0] > 170
                and rgb.getpixel((200, y))[1] < 80
            ]
            self.assertEqual(rgb.size, (400, 400))
            self.assertGreater(rgb.getpixel((10, 10))[0], 240)

        self.assertEqual((width, height, image_format), (400, 400, "WEBP"))
        self.assertAlmostEqual(len(red_columns) / len(red_rows), 2.0, delta=0.1)

    def test_missing_approved_image_is_marked_needs_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "watches.json"
            manifest_path = root / "manifest.csv"
            input_path.write_text(
                json.dumps([{"id": "watch-1", "brand": "Acme", "model": "A-123"}]),
                encoding="utf-8",
            )
            with (
                patch.dict(os.environ, {"IMAGEKIT_PRIVATE_KEY": "test-key"}),
                patch(
                    "sys.argv",
                    [
                        "sync_watches_thumbnails.py",
                        "--input",
                        str(input_path),
                        "--manifest",
                        str(manifest_path),
                        "--limit",
                        "1",
                        "--sleep",
                        "0",
                    ],
                ),
            ):
                sync_watches_thumbnails.main()

            with manifest_path.open(encoding="utf-8", newline="") as file:
                row = next(csv.DictReader(file))

        self.assertEqual(row["status"], "needs_review")
        self.assertIn("Brak zatwierdzonego", row["error"])


if __name__ == "__main__":
    unittest.main()
