#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Nakłada lugToLugMm i imageUrl na watches.json")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    args = parser.parse_args()

    if not args.overrides.exists():
        print(f"Brak pliku {args.overrides} — pomijam.")
        return 0

    overrides = json.loads(args.overrides.read_text(encoding="utf-8"))
    if not isinstance(overrides, dict) or not overrides:
        print("Pusta mapa nadpisań — pomijam.")
        return 0

    watches = json.loads(args.file.read_text(encoding="utf-8"))
    if not isinstance(watches, list):
        raise ValueError(f"{args.file} musi zawierać listę obiektów JSON.")

    matched_ids = 0
    updated_l2l = 0
    updated_img = 0
    non_null_override_l2l = 0
    non_null_override_img = 0

    for patch in overrides.values():
        if not isinstance(patch, dict):
            continue
        l2l = patch.get("lugToLugMm")
        if isinstance(l2l, (int, float)) and not isinstance(l2l, bool):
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
        if isinstance(l2l, (int, float)) and not isinstance(l2l, bool):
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

    if updated_l2l > 0 or updated_img > 0:
        args.file.write_text(
            json.dumps(watches, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        f"Overrides: {len(overrides)} (niepuste L2L={non_null_override_l2l}, img={non_null_override_img}) | "
        f"dopasowane ID={matched_ids} | zaktualizowano L2L={updated_l2l}, img={updated_img}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())