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

# Dokładne nazwy wpisów do usunięcia wyłącznie wtedy, gdy marka kanoniczna już istnieje w rejestrze.
EXACT_ENTRIES_TO_REMOVE: set[str] = {
    "Bulgari",
    "Tag Heuer",
    "Nomos Glashütte",
    "Meistersinger",
    "Gronefeld",
    "H. Moser & Cie",
    "FP Journe",
    "Universal Geneve",
    "Union Glashutte",
    "Xiccor",
    "Czapek & Cie.",
    "D. Dornblueth & Sohn",
    "Dornblüth & Sohn",
    "Voutilainen",
}


def _norm_alias(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _merge_aliases(existing: Any, *extra_lists: list[str]) -> tuple[list[str], list[str]]:
    aliases: list[str] = (
        [str(a).strip() for a in existing if str(a).strip()]
        if isinstance(existing, list)
        else []
    )
    seen_exact = set(aliases)
    seen_norm = {_norm_alias(a) for a in aliases if _norm_alias(a)}
    added: list[str] = []

    for extra in extra_lists:
        for alias in extra:
            alias_str = str(alias or "").strip()
            if not alias_str:
                continue
            norm = _norm_alias(alias_str)
            if alias_str not in seen_exact and norm not in seen_norm:
                aliases.append(alias_str)
                seen_exact.add(alias_str)
                if norm:
                    seen_norm.add(norm)
                added.append(alias_str)
    return aliases, added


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

    brands_by_exact_name: dict[str, dict[str, Any]] = {}
    ordered_names: list[str] = []
    for entry in raw_brands:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        if name not in brands_by_exact_name:
            brands_by_exact_name[name] = dict(entry)
            ordered_names.append(name)

    renamed_entries: list[tuple[str, str, str]] = []
    removed_entries: list[str] = []
    added_aliases: list[tuple[str, str]] = []
    absorbed_names: set[str] = set()

    # 1. Jeśli marka kanoniczna nie występuje dokładnie w rejestrze, a występuje jej alias,
    #    zmieniamy nazwę tego wpisu na kanoniczną i zachowujemy jego id.
    for canonical_name, aliases in ALIASES_TO_ADD.items():
        if canonical_name in brands_by_exact_name:
            continue
        matched_alias = next((a for a in aliases if a in brands_by_exact_name), None)
        if matched_alias is None:
            continue
        entry = dict(brands_by_exact_name[matched_alias])
        brand_id = str(entry.get("id") or "")
        entry["name"] = canonical_name
        existing_aliases, newly_added = _merge_aliases(
            entry.get("aliases"),
            [matched_alias],
            [a for a in aliases if a != canonical_name],
        )
        entry["aliases"] = existing_aliases
        brands_by_exact_name[canonical_name] = entry
        absorbed_names.add(matched_alias)
        renamed_entries.append((brand_id, matched_alias, canonical_name))
        for alias in newly_added:
            added_aliases.append((canonical_name, alias))

    # 2. Dopisujemy aliasy do istniejących wpisów kanonicznych (dokładne dopasowanie nazwy).
    for canonical_name, aliases in ALIASES_TO_ADD.items():
        entry = brands_by_exact_name.get(canonical_name)
        if entry is None:
            continue
        existing_aliases, newly_added = _merge_aliases(entry.get("aliases"), aliases)
        entry["aliases"] = existing_aliases
        for alias in newly_added:
            added_aliases.append((canonical_name, alias))

    # 3. Budujemy listę wynikową, usuwając wyłącznie aliasy/literówki, gdy kanoniczna już istnieje
    #    (lub te, które zostały wchłonięte przez zmianę nazwy wpisu z zachowaniem id).
    kept_brands: list[dict[str, Any]] = []
    seen_output_names: set[str] = set()

    for name in ordered_names:
        if name in absorbed_names:
            continue
        canonical_for_alias = next(
            (canon for canon, aliases in ALIASES_TO_ADD.items() if name in aliases),
            None,
        )
        if name in EXACT_ENTRIES_TO_REMOVE and (
            canonical_for_alias in brands_by_exact_name or canonical_for_alias is None
        ):
            removed_entries.append(name)
            continue

        entry = brands_by_exact_name[name]
        aliases, _ = _merge_aliases(entry.get("aliases"))
        entry["aliases"] = aliases
        if name not in seen_output_names:
            kept_brands.append(entry)
            seen_output_names.add(name)

    for canonical_name in ALIASES_TO_ADD:
        if canonical_name in brands_by_exact_name and canonical_name not in seen_output_names:
            entry = brands_by_exact_name[canonical_name]
            aliases, _ = _merge_aliases(entry.get("aliases"))
            entry["aliases"] = aliases
            kept_brands.append(entry)
            seen_output_names.add(canonical_name)

    updated_doc = dict(doc)
    updated_doc["brands"] = kept_brands
    updated_doc["count"] = len(kept_brands)

    print("=== PODGLĄD NORMALIZACJI data/brands.json ===")
    print(f"Tryb: {'ZAPIS (--apply)' if args.apply else 'DRY-RUN (tylko podgląd)'}")
    print(f"Liczba marek przed: {len(ordered_names)}")
    print(f"Zmienione nazwy z zachowaniem id ({len(renamed_entries)}):")
    for brand_id, old_name, new_name in renamed_entries:
        print(f"  - [{brand_id}] {old_name} -> {new_name}")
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