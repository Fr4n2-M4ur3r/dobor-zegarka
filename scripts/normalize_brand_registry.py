#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent.parent

# Pewne aliasy z raportu + decyzje Sebastiana (bez łączenia submarek/linii).
ALIASES_TO_ADD: dict[str, list[str]] = {
    "Bvlgari": ["Bulgari"],
    "TAG Heuer": ["Tag Heuer"],
    "NOMOS Glashütte": ["Nomos Glashütte"],
    "MeisterSinger": ["Meistersinger"],
    "Grönefeld": ["Gronefeld"],
    "H. Moser & Cie.": ["H. Moser & Cie"],
    "F.P. Journe": ["FP Journe"],
    "Universal Genève": ["Universal Geneve"],
    "Union Glashütte": ["Union Glashutte"],
    "Xicorr": ["Xiccor"],
    "Czapek": ["Czapek & Cie."],
    "D. Dornblüth & Sohn": ["D. Dornblueth & Sohn", "Dornblüth & Sohn"],
    "Kari Voutilainen": ["Voutilainen"],
}

# Wpisy, które mają zostać usunięte z tablicy `brands` (np. literówki/duplikaty w rejestrze).
ENTRIES_TO_REMOVE: set[str] = {
    "Union Glashutte",
    "Xiccor",
    "Bulgari",
    "Tag Heuer",
    "Nomos Glashütte",
    "Meistersinger",
    "Gronefeld",
    "H. Moser & Cie",
    "FP Journe",
    "Universal Geneve",
    "Czapek & Cie.",
    "D. Dornblueth & Sohn",
    "Dornblüth & Sohn",
    "Voutilainen",
}


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Porządkuje data/brands.json (domyślnie tryb podglądu)."
    )
    parser.add_argument(
        "--brands-file",
        type=Path,
        default=ROOT_DIR / "data/brands.json",
        help="Ścieżka do data/brands.json",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Zapisz zmiany do pliku (bez tej flagi działa tylko podgląd).",
    )
    args = parser.parse_args()

    doc = json.loads(args.brands_file.read_text(encoding="utf-8"))
    raw_brands = doc.get("brands")
    if not isinstance(raw_brands, list):
        raise ValueError("Niepoprawny format brands.json: brak listy 'brands'.")

    remove_keys = {_norm(x) for x in ENTRIES_TO_REMOVE}
    alias_map_norm = {_norm(k): (k, v) for k, v in ALIASES_TO_ADD.items()}

    removed_entries: list[str] = []
    added_aliases: list[tuple[str, str]] = []
    kept_brands: list[dict[str, Any]] = []

    for entry in raw_brands:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        norm_name = _norm(name)

        if norm_name in remove_keys:
            removed_entries.append(name)
            continue

        brand = dict(entry)
        existing_aliases = brand.get("aliases")
        aliases: list[str] = (
            [str(a).strip() for a in existing_aliases if str(a).strip()]
            if isinstance(existing_aliases, list)
            else []
        )
        existing_norm = {_norm(a) for a in aliases}

        if norm_name in alias_map_norm:
            _, extra_aliases = alias_map_norm[norm_name]
            for alias in extra_aliases:
                alias_norm = _norm(alias)
                if alias_norm and alias_norm != norm_name and alias_norm not in existing_norm:
                    aliases.append(alias)
                    existing_norm.add(alias_norm)
                    added_aliases.append((name, alias))

        brand["aliases"] = aliases
        kept_brands.append(brand)

    updated_doc = dict(doc)
    updated_doc["brands"] = kept_brands
    updated_doc["count"] = len(kept_brands)

    print("=== PODGLĄD NORMALIZACJI data/brands.json ===")
    print(f"Tryb: {'ZAPIS (--apply)' if args.apply else 'DRY-RUN (tylko podgląd)'}")
    print(f"Liczba marek przed: {len(raw_brands)}")
    print(f"Usunięte wpisy ({len(removed_entries)}):")
    for name in removed_entries:
        print(f"  - {name}")
    print(f"Dodane aliasy ({len(added_aliases)}):")
    for canonical, alias in added_aliases:
        print(f"  - {canonical} <= {alias}")
    print(f"Liczba marek po (count): {updated_doc['count']}")

    if args.apply:
        args.brands_file.write_text(
            json.dumps(updated_doc, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Zapisano: {args.brands_file}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())