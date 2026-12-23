from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from scripts import upload_brand_images


class FakeResponse:
    def __init__(
        self,
        payload: dict | None = None,
        *,
        content: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.payload = payload
        self.content = content
        self.headers = headers or {}
        self.status_code = 200
        self.text = ""

    def raise_for_status(self) -> None:
        return None

    def close(self) -> None:
        return None

    def json(self) -> dict:
        if self.payload is None:
            raise ValueError("No JSON payload")
        return self.payload


class UploadBrandImagesTests(unittest.TestCase):
    def test_wikimedia_429_retries_after_retry_after_header(self) -> None:
        class FakeClock:
            now = 0.0
            waits: list[float] = []

            def monotonic(self) -> float:
                return self.now

            def sleep(self, seconds: float) -> None:
                self.waits.append(seconds)
                self.now += seconds

        clock = FakeClock()
        limited = FakeResponse(headers={"Retry-After": "3"})
        limited.status_code = 429
        success = FakeResponse({"success": 1})
        session = upload_brand_images.ThrottledSession(delay=0)
        with (
            patch.object(time, "monotonic", side_effect=clock.monotonic),
            patch.object(time, "sleep", side_effect=clock.sleep),
            patch("requests.Session.request", side_effect=[limited, success]) as request,
        ):
            response = session.get("https://www.wikidata.org/w/api.php")

        self.assertIs(response, success)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(clock.waits, [3])

    def test_wikimedia_429_uses_exponential_backoff_when_header_is_absent(self) -> None:
        class FakeClock:
            now = 0.0
            waits: list[float] = []

            def monotonic(self) -> float:
                return self.now

            def sleep(self, seconds: float) -> None:
                self.waits.append(seconds)
                self.now += seconds

        clock = FakeClock()
        limited_responses = [FakeResponse() for _ in range(5)]
        for response in limited_responses:
            response.status_code = 429
        session = upload_brand_images.ThrottledSession(delay=0)
        with (
            patch.object(time, "monotonic", side_effect=clock.monotonic),
            patch.object(time, "sleep", side_effect=clock.sleep),
            patch(
                "requests.Session.request",
                side_effect=limited_responses,
            ) as request,
        ):
            with self.assertRaises(upload_brand_images.WikimediaRateLimitError):
                session.get("https://en.wikipedia.org/w/api.php")

        self.assertEqual(request.call_count, 5)
        self.assertEqual(clock.waits, [1, 2, 4, 8])

    def test_website_cache_is_persisted_and_used_on_next_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "official_websites.json"
            cache: dict[str, str] = {}
            with patch.object(
                upload_brand_images,
                "find_official_website",
                return_value="https://acme.example",
            ) as lookup:
                website = upload_brand_images.get_or_find_official_website(
                    "Acme",
                    "",
                    Mock(),
                    cache,
                    cache_path,
                )
            self.assertEqual(website, "https://acme.example")
            lookup.assert_called_once()

            loaded_cache = upload_brand_images.load_website_cache(cache_path)
            with patch.object(
                upload_brand_images,
                "find_official_website",
                side_effect=AssertionError("network lookup should be skipped"),
            ):
                cached_website = upload_brand_images.get_or_find_official_website(
                    "Acme",
                    "",
                    Mock(),
                    loaded_cache,
                    cache_path,
                )

        self.assertEqual(cached_website, "https://acme.example")

    def test_wikidata_search_accepts_matching_alias_and_returns_p856(self) -> None:
        class Session:
            def get(self, url: str, params: dict | None = None, **kwargs: object) -> FakeResponse:
                if params and params.get("action") == "wbsearchentities":
                    return FakeResponse(
                        {"search": [{"id": "Q1", "label": "Acme Horology"}]}
                    )
                return FakeResponse(
                    {
                        "entities": {
                            "Q1": {
                                "labels": {"en": {"value": "Acme Horology"}},
                                "aliases": {"en": [{"value": "Acme"}]},
                                "descriptions": {
                                    "en": {"value": "Swiss watchmaker"}
                                },
                                "claims": {
                                    "P856": [
                                        {
                                            "mainsnak": {
                                                "datavalue": {
                                                    "value": "https://acme.example"
                                                }
                                            }
                                        }
                                    ]
                                },
                            }
                        }
                    }
                )

        website = upload_brand_images.find_official_website("Acme", Session())

        self.assertEqual(website, "https://acme.example")

    def test_wikipedia_infobox_is_used_when_wikidata_has_no_candidates(self) -> None:
        class Session:
            def get(self, url: str, params: dict | None = None, **kwargs: object) -> FakeResponse:
                if "wikidata.org" in url:
                    return FakeResponse({"search": []})
                if params and params.get("action") == "query":
                    return FakeResponse(
                        {
                            "query": {
                                "search": [
                                    {
                                        "title": "Unrelated Company",
                                        "snippet": "watch manufacturer",
                                    },
                                    {"title": "Acme Watch Company"},
                                ]
                            }
                        }
                    )
                website = (
                    "https://unrelated.example"
                    if params and params.get("page") == "Unrelated Company"
                    else "https://acme.example"
                )
                return FakeResponse(
                    {
                        "parse": {
                            "text": {
                                "*": (
                                    '<table class="infobox"><tr><th>Website</th>'
                                    f'<td><a href="{website}">Official</a>'
                                    "</td></tr></table>"
                                )
                            }
                        }
                    }
                )

        website = upload_brand_images.find_official_website("Acme", Session())

        self.assertEqual(website, "https://acme.example")

    def test_imagekit_verification_error_persists_actual_image_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            brands_file = root / "brands.json"
            manifest_file = root / "manifest.csv"
            brands_file.write_text(
                json.dumps({"brands": [{"id": "acme", "name": "Acme"}]}),
                encoding="utf-8",
            )
            with manifest_file.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file, fieldnames=["id", "brand", "source_url", "status"]
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "acme",
                        "brand": "Acme",
                        "source_url": "https://acme.example/logo.png",
                    }
                )

            error = upload_brand_images.ImageKitOperationError(
                "Unexpected image format",
                api_response={"status_code": 200, "content_type": "image/png"},
                width=275,
                height=125,
                image_format="PNG",
            )
            with (
                patch.dict(os.environ, {"IMAGEKIT_PRIVATE_KEY": "test-key"}),
                patch(
                    "sys.argv",
                    [
                        "upload_brand_images.py",
                        "--brands",
                        str(brands_file),
                        "--manifest",
                        str(manifest_file),
                        "--sleep",
                        "0",
                    ],
                ),
                patch.object(upload_brand_images, "download_image", return_value=b"raw"),
                patch.object(upload_brand_images, "to_square_webp", return_value=b"webp"),
                patch.object(
                    upload_brand_images,
                    "upload_to_imagekit",
                    return_value={
                        "fileId": "file-1",
                        "url": "https://cdn.example/image",
                    },
                ),
                patch.object(
                    upload_brand_images, "verify_remote_image", side_effect=error
                ),
            ):
                self.assertEqual(upload_brand_images.main(), 1)

            with manifest_file.open(encoding="utf-8", newline="") as file:
                saved = next(csv.DictReader(file))
            details = json.loads(saved["imagekit_response"])

        self.assertEqual(saved["status"], "error")
        self.assertEqual(
            (saved["width"], saved["height"], saved["format"]),
            ("275", "125", "PNG"),
        )
        self.assertEqual(details["upload"]["fileId"], "file-1")
        self.assertEqual(
            details["verification"]["content_type"],
            "image/png",
        )

    def test_exhausted_wikimedia_429_is_saved_as_error_not_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            brands_file = root / "brands.json"
            manifest_file = root / "manifest.csv"
            cache_file = root / "official_websites.json"
            brands_file.write_text(
                json.dumps({"brands": [{"id": "acme", "name": "Acme"}]}),
                encoding="utf-8",
            )
            with manifest_file.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file, fieldnames=["id", "brand", "source_url", "status"]
                )
                writer.writeheader()
                writer.writerow({"id": "acme", "brand": "Acme"})

            rate_limit = upload_brand_images.WikimediaRateLimitError(
                "Wikimedia HTTP 429"
            )
            with (
                patch.dict(os.environ, {"IMAGEKIT_PRIVATE_KEY": "test-key"}),
                patch(
                    "sys.argv",
                    [
                        "upload_brand_images.py",
                        "--brands",
                        str(brands_file),
                        "--manifest",
                        str(manifest_file),
                        "--website-cache",
                        str(cache_file),
                        "--sleep",
                        "0",
                    ],
                ),
                patch.object(
                    upload_brand_images,
                    "get_or_find_official_website",
                    side_effect=rate_limit,
                ),
            ):
                self.assertEqual(upload_brand_images.main(), 1)

            with manifest_file.open(encoding="utf-8", newline="") as file:
                saved = next(csv.DictReader(file))

        self.assertEqual(saved["status"], "error")
        self.assertIn("429", saved["error"])

    def test_remote_image_verification_reports_actual_format_and_size(self) -> None:
        image_buffer = io.BytesIO()
        Image.new("RGB", (275, 125), "red").save(image_buffer, format="PNG")
        response = FakeResponse(
            content=image_buffer.getvalue(),
            headers={"Content-Type": "image/png"},
        )
        session = Mock(get=Mock(return_value=response))

        with self.assertRaises(upload_brand_images.ImageKitOperationError) as raised:
            upload_brand_images.verify_remote_image(
                "https://cdn.example/image",
                session,
            )

        self.assertEqual(
            (raised.exception.width, raised.exception.height, raised.exception.image_format),
            (275, 125, "PNG"),
        )

    def test_remote_image_verification_accepts_supported_formats_at_target_size(self) -> None:
        for image_format in ("JPEG", "PNG", "WEBP"):
            with self.subTest(image_format=image_format):
                image_buffer = io.BytesIO()
                Image.new("RGB", (400, 400), "red").save(
                    image_buffer,
                    format=image_format,
                )
                response = FakeResponse(content=image_buffer.getvalue())
                session = Mock(get=Mock(return_value=response))

                actual = upload_brand_images.verify_remote_image(
                    "https://cdn.example/image",
                    session,
                )

                self.assertEqual(
                    actual,
                    {"width": 400, "height": 400, "format": image_format},
                )


if __name__ == "__main__":
    unittest.main()
