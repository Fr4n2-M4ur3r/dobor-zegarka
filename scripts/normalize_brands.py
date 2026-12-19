#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

BRAND_ALIASES: dict[str, str] = {
    "nomos": "NOMOS Glashütte",
    "nomos glashutte": "NOMOS Glashütte",
    "nomos glashutte original": "NOMOS Glashütte",
    "czapek": "Czapek & Cie.",
    "czapek cie": "Czapek & Cie.",
    "czapek and cie": "Czapek & Cie.",
    "lip": "LIP",
    "muhle glashutte": "Mühle Glashütte",
    "muhle-glashutte": "Mühle Glashütte",
    "muhle glashutte sa": "Mühle Glashütte",
}


def canon_lookup_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("&", " and ").replace(".", " ")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"\s+", " ", s)


def normalize_brand(name: str) -> str:
    raw = " ".join(name.split())
    key = canon_lookup_key(raw)
    if key in BRAND_ALIASES:
        return BRAND_ALIASES[key]
    # Obsługa wariantów z myślnikiem typu Muhle-Glashutte
    dashed = key.replace(" ", "-")
    return BRAND_ALIASES.get(dashed, raw)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ujednolica nazwy marek w watches.json")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    items: list[dict[str, Any]] = json.loads(args.file.read_text(encoding="utf-8"))
    changes = Counter()
    seen_brand_model: dict[tuple[str, str], str] = {}
    collisions: list[str] = []

    for item in items:
        old_brand = str(item.get("brand", ""))
        new_brand = normalize_brand(old_brand)
        if old_brand != new_brand:
            changes[(old_brand, new_brand)] += 1
            item["brand"] = new_brand

        key = (canon_lookup_key(new_brand), canon_lookup_key(str(item.get("model", ""))))
        wid = str(item.get("id", ""))
        if key in seen_brand_model:
            collisions.append(f"{new_brand} / {item.get('model')}: {seen_brand_model[key]} vs {wid}")
        else:
            seen_brand_model[key] = wid

    print(f"Zmienionych rekordów: {sum(changes.values())}")
    for (src, dst), cnt in sorted(changes.items()):
        print(f"  {src!r} -> {dst!r} ({cnt})")

    if collisions:
        print(f"UWAGA — potencjalne duplikaty po ujednoliceniu ({len(collisions)}):")
        for line in collisions[:30]:
            print("  -", line)

    if not args.dry_run and changes:
        args.file.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Zapisano {args.file}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())