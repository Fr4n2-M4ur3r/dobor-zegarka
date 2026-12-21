#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

BRAND_ALIASES = {
    "Union Glashutte": "Union Glashütte",
    "Universal Geneve": "Universal Genève",
    "Xiccor": "Xicorr",
}

L2L_OFFSETS = {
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


def is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def estimate_lug_to_lug_mm(watch: dict[str, Any]) -> float | None:
    diameter = watch.get("diameterMm") if is_num(watch.get("diameterMm")) else watch.get("caseDiameterMm")
    if not is_num(diameter):
        return None
    category = str(watch.get("category") or "").lower()
    offset = L2L_OFFSETS.get(category, 7.5)
    return round(float(diameter) + offset, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalizuje marki, nakłada lugToLugMm i imageUrl na watches.json")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    parser.add_argument(
        "--no-estimate-l2l",
        action="store_true",
        help="Wyłącza dopisywanie lugToLugEstimatedMm dla brakujących wymiarów",
    )
    args = parser.parse_args()

    watches = json.loads(args.file.read_text(encoding="utf-8"))
    if not isinstance(watches, list):
        raise ValueError(f"{args.file} musi zawierać listę obiektów JSON.")

    updated_brands = 0
    for watch in watches:
        if not isinstance(watch, dict):
            continue
        brand = watch.get("brand")
        if brand in BRAND_ALIASES:
            watch["brand"] = BRAND_ALIASES[brand]
            updated_brands += 1

    matched_ids = 0
    updated_l2l = 0
    updated_img = 0
    non_null_override_l2l = 0
    non_null_override_img = 0
    overrides_count = 0

    if args.overrides.exists():
        overrides = json.loads(args.overrides.read_text(encoding="utf-8"))
        if isinstance(overrides, dict) and overrides:
            overrides_count = len(overrides)

            for patch in overrides.values():
                if not isinstance(patch, dict):
                    continue
                l2l = patch.get("lugToLugMm")
                if is_num(l2l):
                    non_null_override_l2l += 1
                img = patch.get("imageUrl")
                if isinstance(img, str) and img.strip():
                    non_null_override_img += 1

            for watch in watches:
                if not isinstance(watch, dict):
                    continue
                watch_id = watch.get("id")
                patch = overrides.get(watch_id)
                if not isinstance(patch, dict):
                    continue
                matched_ids += 1

                l2l = patch.get("lugToLugMm")
                if is_num(l2l):
                    val = round(float(l2l), 1)
                    if watch.get("lugToLugMm") != val:
                        watch["lugToLugMm"] = val
                        updated_l2l += 1

                img = patch.get("imageUrl")
                if isinstance(img, str) and img.strip():
                    clean_url = img.strip()
                    if watch.get("imageUrl") != clean_url:
                        watch["imageUrl"] = clean_url
                        updated_img += 1
        else:
            print("Pusta mapa nadpisań — pomijam overrides.")
    else:
        print(f"Brak pliku {args.overrides} — pomijam overrides.")

    estimated_l2l = 0
    cleared_estimated_l2l = 0
    missing_diameter = 0
    dirty_estimates = False

    if not args.no_estimate_l2l:
        for watch in watches:
            if not isinstance(watch, dict):
                continue

            if is_num(watch.get("lugToLugMm")):
                if "lugToLugEstimatedMm" in watch or "lugToLugSource" in watch:
                    watch.pop("lugToLugEstimatedMm", None)
                    watch.pop("lugToLugSource", None)
                    cleared_estimated_l2l += 1
                    dirty_estimates = True
                continue

            est = estimate_lug_to_lug_mm(watch)
            if est is None:
                missing_diameter += 1
                continue

            if watch.get("lugToLugEstimatedMm") != est or watch.get("lugToLugSource") != "estimated":
                watch["lugToLugEstimatedMm"] = est
                watch["lugToLugSource"] = "estimated"
                estimated_l2l += 1
                dirty_estimates = True

    if updated_brands > 0 or updated_l2l > 0 or updated_img > 0 or dirty_estimates:
        args.file.write_text(
            json.dumps(watches, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        f"Ujednolicone marki={updated_brands} | "
        f"Overrides: {overrides_count} (niepuste L2L={non_null_override_l2l}, img={non_null_override_img}) | "
        f"dopasowane ID={matched_ids} | zaktualizowano L2L={updated_l2l}, img={updated_img} | "
        f"szacowane L2L={estimated_l2l} (wyczyszczone={cleared_estimated_l2l}, brak średnicy={missing_diameter})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())