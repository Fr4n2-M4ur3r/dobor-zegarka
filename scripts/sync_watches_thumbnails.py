import argparse
import csv
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageOps


IMAGEKIT_UPLOAD_URL = "https://upload.imagekit.io/api/v1/files/upload"
TARGET_SIZE = (400, 400)
REMOTE_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
DEFAULT_FOLDER = "/watches_thumbnails"


def slugify_id(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip().lower())
    return cleaned.strip("-") or "watch"


def load_watches_json(path: Path) -> List[Dict[str, Any]]:
    raw = path.read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Ratunek dla urwanego pliku JSON (np. kończącego się na `{"id":`)
        last_obj_end = raw.rfind("}")
        if last_obj_end == -1:
            raise
        trimmed = raw[: last_obj_end + 1].rstrip()
        if not trimmed.endswith("]"):
            trimmed = trimmed.rstrip(",") + "\n]"
        data = json.loads(trimmed)
        print(
            "[WARN] watches.json był niekompletny; wczytano rekordy do ostatniego zamkniętego obiektu.",
            file=sys.stderr,
        )

    if isinstance(data, dict):
        for key in ("watches", "items", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        raise ValueError("Nieoczekiwana struktura watches.json.")
    if not isinstance(data, list):
        raise ValueError("watches.json musi zawierać tablicę obiektów.")
    return data


def load_manifest(path: Path) -> Dict[str, Dict[str, str]]:
    manifest: Dict[str, Dict[str, str]] = {}
    if not path.exists():
        return manifest

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            watch_id = (row.get("id") or "").strip()
            if watch_id:
                manifest[watch_id] = row
    return manifest


def append_manifest_row(path: Path, row: Dict[str, str]) -> None:
    fieldnames = [
        "id",
        "status",
        "source_url",
        "imagekit_file_id",
        "imagekit_url",
        "width",
        "height",
        "format",
        "error",
    ]
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def extract_source_url(watch: Dict[str, Any]) -> Optional[str]:
    for key in (
        "imageUrl",
        "image_url",
        "image",
        "thumbnail_url",
        "photo_url",
        "src",
        "url",
    ):
        val = watch.get(key)
        if isinstance(val, str) and val.strip().startswith(("http://", "https://")):
            return val.strip()
    return None


def download_image(url: str, session: requests.Session, timeout: int = 20) -> bytes:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    resp = session.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    content_type = (resp.headers.get("Content-Type") or "").lower()
    if "text/html" in content_type or len(resp.content) < 512:
        raise ValueError(f"Odpowiedź nie wygląda na obraz ({content_type}, {len(resp.content)} B).")
    return resp.content


def to_centered_webp_400(raw_bytes: bytes) -> Tuple[bytes, int, int, str]:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            composited = Image.alpha_composite(background, rgba).convert("RGB")
        else:
            composited = img.convert("RGB")

        # Lekki margines (np. 8% z każdej strony), żeby koperta nie dotykała krawędzi
        inner_box = (int(TARGET_SIZE[0] * 0.84), int(TARGET_SIZE[1] * 0.84))
        fitted = ImageOps.contain(composited, inner_box, method=Image.Resampling.LANCZOS)

        canvas = Image.new("RGB", TARGET_SIZE, (255, 255, 255))
        offset_x = (TARGET_SIZE[0] - fitted.width) // 2
        offset_y = (TARGET_SIZE[1] - fitted.height) // 2
        canvas.paste(fitted, (offset_x, offset_y))

        out = io.BytesIO()
        canvas.save(out, format="WEBP", quality=88, method=6)
        webp_bytes = out.getvalue()

    # Lokalna weryfikacja wygenerowanego WebP
    with Image.open(io.BytesIO(webp_bytes)) as check:
        check.verify()
        w, h = check.size
        fmt = (check.format or "").upper()

    if (w, h) != TARGET_SIZE or fmt != "WEBP":
        raise ValueError(f"Nieprawidłowy wynik konwersji: {w}x{h}, {fmt}")

    return webp_bytes, w, h, fmt


def upload_to_imagekit(
    webp_bytes: bytes,
    file_name: str,
    folder: str,
    private_key: str,
    session: requests.Session,
    timeout: int = 30,
) -> Dict[str, Any]:
    files = {
        "file": (file_name, io.BytesIO(webp_bytes), "image/webp"),
    }
    data = {
        "fileName": file_name,
        "folder": folder,
        "useUniqueFileName": "false",
        "overwriteFile": "true",
        "overwriteAITags": "false",
        "overwriteTags": "false",
        "overwriteCustomMetadata": "false",
    }
    resp = session.post(
        IMAGEKIT_UPLOAD_URL,
        auth=(private_key, ""),
        files=files,
        data=data,
        timeout=timeout,
    )
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("fileId") or not payload.get("url"):
        raise ValueError(f"Niepełna odpowiedź ImageKit: {payload}")
    return payload


def verify_remote_image(
    url: str,
    session: requests.Session,
    timeout: int = 15,
) -> Tuple[int, int, str]:
    resp = session.get(url, timeout=timeout)
    resp.raise_for_status()
    with Image.open(io.BytesIO(resp.content)) as img:
        actual = (img.width, img.height, (img.format or "").upper())
    if actual[:2] != TARGET_SIZE or actual[2] not in REMOTE_IMAGE_FORMATS:
        raise ValueError(
            f"Weryfikacja ImageKit nie przeszła: otrzymano "
            f"{actual[2]} {actual[0]}x{actual[1]}, oczekiwano JPEG, PNG lub WEBP 400x400."
        )
    return actual


def main() -> None:
    parser = argparse.ArgumentParser(description="Wsadowy upload miniatur zegarków do ImageKit.io")
    parser.add_argument("--input", default="watches.json", help="Ścieżka do watches.json")
    parser.add_argument(
        "--manifest",
        default="data/watches_thumbnails_manifest.csv",
        help="Ścieżka do manifestu miniatur",
    )
    parser.add_argument("--limit", type=int, default=50, help="Liczba modeli w paczce (domyślnie 50)")
    parser.add_argument("--folder", default=DEFAULT_FOLDER, help="Folder docelowy w ImageKit")
    parser.add_argument("--sleep", type=float, default=0.35, help="Pauza między rekordami (sek.)")
    parser.add_argument(
        "--skip-missing",
        action="store_true",
        help="Pomijaj rekordy oznaczone w manifeście jako missing lub needs_review",
    )
    args = parser.parse_args()

    private_key = os.environ.get("IMAGEKIT_PRIVATE_KEY", "").strip()
    if not private_key:
        print("[ERROR] Brak zmiennej środowiskowej IMAGEKIT_PRIVATE_KEY.", file=sys.stderr)
        sys.exit(1)

    watches = load_watches_json(Path(args.input))
    manifest_path = Path(args.manifest)
    manifest = load_manifest(manifest_path)

    processed = 0
    done_count = 0
    missing_count = 0
    review_count = 0

    with requests.Session() as session:
        for watch in watches:
            if processed >= args.limit:
                break

            watch_id = str(watch.get("id") or "").strip()
            if not watch_id:
                continue

            prev = manifest.get(watch_id)
            if prev and prev.get("status") == "done":
                continue
            if prev and args.skip_missing and prev.get("status") in {"missing", "needs_review"}:
                continue

            processed += 1
            slug = slugify_id(watch_id)
            file_name = f"{slug}.webp"
            source_url = extract_source_url(watch)

            print(f"[{processed}/{args.limit}] {watch_id} -> {args.folder}/{file_name}")

            if not source_url:
                row = {
                    "id": watch_id,
                    "status": "needs_review",
                    "source_url": "",
                    "imagekit_file_id": "",
                    "imagekit_url": "",
                    "width": "",
                    "height": "",
                    "format": "",
                    "error": "Brak zatwierdzonego zdjęcia dokładnego modelu.",
                }
                append_manifest_row(manifest_path, row)
                manifest[watch_id] = row
                review_count += 1
                continue

            try:
                raw_bytes = download_image(source_url, session=session)
                webp_bytes, _, _, _ = to_centered_webp_400(raw_bytes)
                uploaded = upload_to_imagekit(
                    webp_bytes=webp_bytes,
                    file_name=file_name,
                    folder=args.folder,
                    private_key=private_key,
                    session=session,
                )
                remote_url = str(uploaded["url"])
                w, h, fmt = verify_remote_image(remote_url, session=session)

                row = {
                    "id": watch_id,
                    "status": "done",
                    "source_url": source_url,
                    "imagekit_file_id": str(uploaded["fileId"]),
                    "imagekit_url": remote_url,
                    "width": str(w),
                    "height": str(h),
                    "format": fmt,
                    "error": "",
                }
                append_manifest_row(manifest_path, row)
                manifest[watch_id] = row
                done_count += 1
            except Exception as exc:
                row = {
                    "id": watch_id,
                    "status": "missing",
                    "source_url": source_url,
                    "imagekit_file_id": "",
                    "imagekit_url": "",
                    "width": "",
                    "height": "",
                    "format": "",
                    "error": str(exc)[:300],
                }
                append_manifest_row(manifest_path, row)
                manifest[watch_id] = row
                missing_count += 1
                print(f"  [MISSING] {watch_id}: {exc}", file=sys.stderr)

            if args.sleep > 0:
                time.sleep(args.sleep)

    print(
        f"Gotowe. Przetworzono w tej paczce: {processed} | done: {done_count} | "
        f"needs_review: {review_count} | missing: {missing_count}"
    )


if __name__ == "__main__":
    main()
