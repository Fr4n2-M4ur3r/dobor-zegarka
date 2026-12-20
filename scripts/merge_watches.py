#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value).strip()
    return re.sub(r"\s+", " ", value)


def model_key(item: dict[str, Any]) -> str:
    return f"{normalize_text(str(item.get('brand', '')))}::{normalize_text(str(item.get('model', '')))}"


def extract_refs(model: str) -> set[str]:
    return {tok.lower() for tok in re.findall(r"[A-Za-z0-9]{4,}", model) if re.search(r"\d", tok)}


def load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} nie zawiera tablicy JSON.")
    return data


def merge_conditions(a: Any, b: Any) -> list[str]:
    out: list[str] = []
    for src in (a, b):
        if isinstance(src, list):
            for x in src:
                if x not in out:
                    out.append(x)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Walidacja duplikatów i scalanie watches.json")
    parser.add_argument("--base", type=Path, default=Path("watches.json"))
    parser.add_argument("--parts", type=Path, nargs="*", default=[Path(f"data/part{i}.json") for i in range(1, 11)])
    parser.add_argument("--out", type=Path, default=Path("watches.json"))
    parser.add_argument(
        "--on-dup",
        choices=["error", "skip", "replace", "merge-conditions"],
        default="merge-conditions",
        help="Jak traktować duplikaty po id",
    )
    parser.add_argument("--dry-run", action="store_true", help="Tylko raport, bez zapisu pliku")
    args = parser.parse_args()

    sources: list[tuple[str, list[dict[str, Any]]]] = []
    if args.base.exists():
        sources.append((str(args.base), load_json_list(args.base)))
    for part in args.parts:
        if part.exists():
            sources.append((str(part), load_json_list(part)))

    by_id: dict[str, tuple[str, dict[str, Any]]] = {}
    by_norm_model: dict[str, list[tuple[str, str]]] = defaultdict(list)

    id_duplicates: list[str] = []
    model_duplicates: list[str] = []
    merged: list[dict[str, Any]] = []

    for source_name, items in sources:
        for item in items:
            watch_id = str(item.get("id", "")).strip()
            if not watch_id:
                print(f"[BŁĄD] Brak id w {source_name}: {item}", file=sys.stderr)
                return 1

            n_key = model_key(item)
            by_norm_model[n_key].append((source_name, watch_id))

            if watch_id not in by_id:
                entry = dict(item)
                by_id[watch_id] = (source_name, entry)
                merged.append(entry)
                continue

            prev_src, prev_item = by_id[watch_id]
            id_duplicates.append(f"id='{watch_id}': {prev_src} vs {source_name}")

            if args.on_dup == "skip":
                continue
            if args.on_dup == "replace":
                prev_item.clear()
                prev_item.update(item)
                by_id[watch_id] = (source_name, prev_item)
            elif args.on_dup == "merge-conditions":
                prev_item["condition"] = merge_conditions(prev_item.get("condition"), item.get("condition"))
                for k, v in item.items():
                    if k not in prev_item or prev_item[k] in (None, "", []):
                        prev_item[k] = v

    # Duplikaty znormalizowanego brand+model pod różnymi id
    for n_key, occs in by_norm_model.items():
        unique_ids = {wid for _, wid in occs}
        if len(unique_ids) > 1:
            model_duplicates.append(f"{n_key} -> {occs}")

    # Podejrzane pary (ta sama marka, wspólna referencja, różne id)
    by_brand: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in merged:
        by_brand[normalize_text(str(item.get("brand", "")))].append(item)

    suspicious_pairs: list[str] = []
    for brand, items in by_brand.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a["id"] == b["id"]:
                    continue
                refs_a = extract_refs(str(a.get("model", "")))
                refs_b = extract_refs(str(b.get("model", "")))
                shared = refs_a & refs_b
                if shared:
                    suspicious_pairs.append(f"{brand}: {a['id']} <-> {b['id']} (wspólne: {sorted(shared)})")

    print(f"Źródła: {len(sources)} | Unikalne rekordy po id: {len(merged)}")
    print(f"Duplikaty po id: {len(id_duplicates)}")
    for line in id_duplicates[:20]:
        print("  -", line)

    print(f"Duplikaty brand+model (różne id): {len(model_duplicates)}")
    for line in model_duplicates[:20]:
        print("  -", line)

    print(f"Podejrzane pary referencyjne: {len(suspicious_pairs)}")
    for line in suspicious_pairs[:20]:
        print("  -", line)

    if args.on_dup == "error" and (id_duplicates or model_duplicates):
        return 1

    if not args.dry_run:
        args.out.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Zapisano {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())