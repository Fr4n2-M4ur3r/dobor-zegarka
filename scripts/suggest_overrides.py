#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def estimate_l2l(watch: dict[str, Any]) -> float | None:
    d = watch.get("diameterMm") if is_number(watch.get("diameterMm")) else watch.get("caseDiameterMm")
    if not is_number(d):
        return None
    cat = str(watch.get("category") or "").lower()
    offsets = {
        "garniturowy": 5.5,
        "gada": 7.0,
        "codzienny": 7.2,
        "field": 7.5,
        "pilot": 8.0,
        "chronograf": 8.2,
        "gmt": 8.0,
        "diver": 8.5,
        "sportowy": 8.5,
        "sport": 8.5,
    }
    offset = offsets.get(cat, 7.5)
    return round(float(d) + offset, 1)


def _model_variants(brand: str, model: str) -> list[str]:
    m = model.strip()
    variants: list[str] = [f"{brand} {m} watch"]

    # Usuń sufiksy wariantów typu -1YER, -1A, -9DF
    base = re.sub(r"-[A-Za-z0-9]+$", "", m).strip()
    if base and base != m:
        variants.append(f"{brand} {base}")

    # Wersja bez myślników (np. F-91W -> F91W)
    compact = re.sub(r"[-/]+", " ", base or m).strip()
    if compact and compact != base:
        variants.append(f"{brand} {compact}")

    # Pierwszy token modelu (np. SKX007 / Bambino)
    first_token = re.split(r"[\s/-]+", m)[0]
    if len(first_token) >= 3:
        variants.append(f"{brand} {first_token} watch")

    seen: set[str] = set()
    out: list[str] = []
    for q in variants:
        key = q.lower()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out


def commons_search_image(brand: str, model: str, timeout: float = 8.0) -> tuple[str | None, str | None]:
    blocked_words = ("logo", "map", "diagram", "flag", "coat_of_arms", "icon", "svg")

    for query in _model_variants(brand, model):
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",  # File:
                "gsrsearch": query,
                "gsrlimit": "5",
                "prop": "imageinfo",
                "iiprop": "url|mime",
            }
        )
        url = f"https://commons.wikimedia.org/w/api.php?{params}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DoborZegarkaBot/1.0 (contact: local-script)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue

        pages = (payload.get("query") or {}).get("pages") or {}
        ordered_pages = sorted(
            (p for p in pages.values() if isinstance(p, dict)),
            key=lambda p: p.get("index", 999),
        )
        for page in ordered_pages:
            title = str(page.get("title") or "").lower()
            if any(bad in title for bad in blocked_words):
                continue
            infos = page.get("imageinfo") or []
            for info in infos:
                mime = str(info.get("mime") or "")
                img_url = info.get("url")
                if isinstance(img_url, str) and mime in {"image/jpeg", "image/png", "image/webp"}:
                    return img_url, query
    return None, None


def apply_suggestions(
    suggestions_path: Path,
    overrides_path: Path,
    include_estimated_l2l: bool,
    overwrite_existing: bool,
    dry_run: bool,
) -> int:
    suggestions = load_json(suggestions_path, None)
    if not isinstance(suggestions, dict):
        print(f"BŁĄD: {suggestions_path} musi zawierać obiekt JSON.", file=sys.stderr)
        return 1

    existing = load_json(overrides_path, {})
    if not isinstance(existing, dict):
        print(f"BŁĄD: {overrides_path} musi zawierać obiekt JSON.", file=sys.stderr)
        return 1

    merged: dict[str, dict[str, Any]] = {
        k: dict(v) for k, v in existing.items() if isinstance(k, str) and isinstance(v, dict)
    }

    applied_images = 0
    applied_l2l = 0
    skipped = 0

    for watch_id, entry in suggestions.items():
        if not isinstance(watch_id, str) or not isinstance(entry, dict):
            continue

        if entry.get("approved") is False:
            skipped += 1
            continue

        candidate_img = entry.get("candidateImageUrl")
        img_url = candidate_img.strip() if isinstance(candidate_img, str) and candidate_img.strip() else None

        approved_l2l = entry.get("approvedLugToLugMm")
        est_l2l = entry.get("estimatedLugToLugMm") if include_estimated_l2l else None
        l2l_val = approved_l2l if is_number(approved_l2l) else (est_l2l if is_number(est_l2l) else None)

        if not img_url and l2l_val is None:
            skipped += 1
            continue

        target = merged.setdefault(watch_id, {"lugToLugMm": None, "imageUrl": None})
        changed = False

        if img_url and (overwrite_existing or not target.get("imageUrl")):
            target["imageUrl"] = img_url
            applied_images += 1
            changed = True

        if l2l_val is not None and (overwrite_existing or not is_number(target.get("lugToLugMm"))):
            target["lugToLugMm"] = l2l_val
            applied_l2l += 1
            changed = True

        if not changed:
            skipped += 1

    sorted_merged = {k: merged[k] for k in sorted(merged.keys())}
    print(
        f"Scalanie zakończone: dodano/zaktualizowano imageUrl={applied_images}, "
        f"lugToLugMm={applied_l2l}, pominięto={skipped}, łącznie w overrides={len(sorted_merged)}."
    )

    if dry_run:
        print("Tryb --dry-run: plik overrides nie został zapisany.")
        return 0

    save_json(overrides_path, sorted_merged)
    print(f"Zapisano {overrides_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generuje propozycje imageUrl/L2L po brand+model oraz scala zatwierdzone do media_overrides.json."
    )
    parser.add_argument("--watches", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    parser.add_argument("--suggestions", type=Path, default=Path("data/media_overrides_suggestions.json"))
    parser.add_argument("--limit", type=int, default=50, help="Ile brakujących modeli przetworzyć (0 = bez limitu).")
    parser.add_argument("--brand", type=str, default="", help="Opcjonalny filtr po marce.")
    parser.add_argument("--wikimedia", action="store_true", help="Odpytaj Wikimedia Commons o zdjęcia.")
    parser.add_argument("--delay", type=float, default=0.25, help="Pauza (s) między zapytaniami do Commons.")
    parser.add_argument(
        "--apply-suggestions",
        action="store_true",
        help="Scala zatwierdzone sugestie z --suggestions do --overrides zamiast generować nowe.",
    )
    parser.add_argument(
        "--include-estimated-l2l",
        action="store_true",
        help="Przy --apply-suggestions przenosi też estimatedLugToLugMm, jeśli brak approvedLugToLugMm.",
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Nadpisuje już uzupełnione wartości w --overrides.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Tylko podgląd bez zapisu.")
    args = parser.parse_args()

    if args.apply_suggestions:
        return apply_suggestions(
            suggestions_path=args.suggestions,
            overrides_path=args.overrides,
            include_estimated_l2l=args.include_estimated_l2l,
            overwrite_existing=args.overwrite_existing,
            dry_run=args.dry_run,
        )

    if not args.watches.exists():
        print(f"BŁĄD: brak {args.watches}", file=sys.stderr)
        return 1

    watches = load_json(args.watches, None)
    existing = load_json(args.overrides, {})
    if not isinstance(watches, list) or not isinstance(existing, dict):
        print("BŁĄD: niepoprawna struktura JSON.", file=sys.stderr)
        return 1

    brand_filter = args.brand.strip().lower()
    suggestions: dict[str, dict[str, Any]] = {}
    processed = 0
    found_imgs = 0

    for w in watches:
        if not isinstance(w, dict):
            continue
        watch_id = w.get("id")
        brand = str(w.get("brand") or "").strip()
        model = str(w.get("model") or "").strip()
        if not isinstance(watch_id, str) or not watch_id.strip() or not brand or not model:
            continue
        if brand_filter and brand.lower() != brand_filter:
            continue

        cur = existing.get(watch_id) if isinstance(existing.get(watch_id), dict) else {}
        has_l2l = is_number(w.get("lugToLugMm")) or is_number(cur.get("lugToLugMm"))
        has_img = bool(str(w.get("imageUrl") or cur.get("imageUrl") or "").strip())
        if has_l2l and has_img:
            continue

        q = urllib.parse.quote_plus(f"{brand} {model} watch")
        candidate_img = None
        matched_query = None
        if args.wikimedia and not has_img:
            candidate_img, matched_query = commons_search_image(brand, model)
            if candidate_img:
                found_imgs += 1
            if args.delay > 0:
                time.sleep(args.delay)

        suggestions[watch_id] = {
            "approved": True,
            "brand": brand,
            "model": model,
            "estimatedLugToLugMm": None if has_l2l else estimate_l2l(w),
            "approvedLugToLugMm": None,
            "candidateImageUrl": candidate_img,
            "matchedQuery": matched_query,
            "search": {
                "googleImages": f"https://www.google.com/search?tbm=isch&q={q}",
                "chrono24": f"https://www.chrono24.pl/search/index.htm?query={q}",
            },
        }
        processed += 1
        if args.limit > 0 and processed >= args.limit:
            break

    print(
        f"Wygenerowano {len(suggestions)} propozycji w {args.suggestions} "
        f"(znaleziono zdjęć w Commons: {found_imgs})."
    )
    if args.dry_run:
        print("Tryb --dry-run: plik sugestii nie został zapisany.")
        return 0

    save_json(args.suggestions, suggestions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())