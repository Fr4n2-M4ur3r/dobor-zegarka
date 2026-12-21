#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


def is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generuje/uzupełnia szablon brakujących wpisów w data/media_overrides.json."
    )
    parser.add_argument("--watches", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    parser.add_argument(
        "--only-missing-l2l",
        action="store_true",
        help="Dodawaj tylko rekordy bez lugToLugMm (domyślnie: brak L2L lub brak imageUrl).",
    )
    parser.add_argument("--brand", type=str, default="", help="Opcjonalny filtr po marce (np. Casio).")
    parser.add_argument("--limit", type=int, default=0, help="Limit nowych wpisów (0 = bez limitu).")
    parser.add_argument("--prune-orphans", action="store_true", help="Usuń klucze nieistniejące w watches.json.")
    parser.add_argument("--dry-run", action="store_true", help="Tylko podgląd statystyk bez zapisu.")
    args = parser.parse_args()

    if not args.watches.exists():
        print(f"BŁĄD: nie znaleziono {args.watches}", file=sys.stderr)
        return 1

    watches = load_json(args.watches, None)
    if not isinstance(watches, list):
        print(f"BŁĄD: {args.watches} musi zawierać listę modeli.", file=sys.stderr)
        return 1

    existing = load_json(args.overrides, {})
    if not isinstance(existing, dict):
        print(f"BŁĄD: {args.overrides} musi zawierać obiekt JSON.", file=sys.stderr)
        return 1

    overrides: dict[str, dict[str, Any]] = {}
    for k, v in existing.items():
        if isinstance(k, str) and isinstance(v, dict):
            overrides[k] = dict(v)

    watch_ids: set[str] = set()
    brand_filter = args.brand.strip().lower()
    added = 0
    brand_added: Counter[str] = Counter()

    # Zachowaj kolejność jak w watches.json dla nowych wpisów
    for w in watches:
        if not isinstance(w, dict):
            continue
        watch_id = w.get("id")
        if not isinstance(watch_id, str) or not watch_id.strip():
            continue
        watch_ids.add(watch_id)

        brand = str(w.get("brand") or "").strip()
        if brand_filter and brand.lower() != brand_filter:
            continue

        has_l2l = is_number(w.get("lugToLugMm"))
        img = w.get("imageUrl")
        has_img = isinstance(img, str) and bool(img.strip())

        needs_entry = (not has_l2l) if args.only_missing_l2l else (not has_l2l or not has_img)
        if not needs_entry:
            continue

        if watch_id in overrides:
            # Upewnij się, że istniejące klucze są zachowane, a brakujące pola mają null
            entry = overrides[watch_id]
            entry.setdefault("lugToLugMm", None)
            entry.setdefault("imageUrl", None)
            continue

        if args.limit > 0 and added >= args.limit:
            continue

        overrides[watch_id] = {
            "lugToLugMm": w.get("lugToLugMm") if has_l2l else None,
            "imageUrl": img.strip() if has_img else None,
        }
        added += 1
        if brand:
            brand_added[brand] += 1

    removed = 0
    if args.prune_orphans:
        orphans = [k for k in overrides if k not in watch_ids]
        for k in orphans:
            del overrides[k]
        removed = len(orphans)

    # Posortuj klucze alfabetycznie, żeby diffy w Git były przewidywalne
    sorted_overrides = {k: overrides[k] for k in sorted(overrides.keys())}

    print(f"Wpisy w overrides: {len(sorted_overrides)} (dodano nowych: {added}, usunięto osieroconych: {removed})")
    if brand_added:
        top_brands = ", ".join(f"{b} ({c})" for b, c in brand_added.most_common(10))
        print(f"Nowe wg marki (top 10): {top_brands}")

    if args.dry_run:
        print("Tryb --dry-run: plik nie został zapisany.")
        return 0

    args.overrides.parent.mkdir(parents=True, exist_ok=True)
    args.overrides.write_text(
        json.dumps(sorted_overrides, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Zapisano {args.overrides}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())