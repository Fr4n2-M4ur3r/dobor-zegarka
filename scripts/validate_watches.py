#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

YM_RE = re.compile(r"^\d{4}-\d{2}$")
VALID_PRICE_TYPES = {"street", "msrp", "market", "retail", "dealer", "secondary"}


def is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def is_valid_image_url(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    s = val.strip()
    if not s:
        return False
    return s.startswith(("https://", "http://", "./", "/"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Waliduje watches.json i raportuje braki danych.")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    parser.add_argument("--strict", action="store_true", help="Traktuj ostrzeżenia jako błąd (exit 1).")
    parser.add_argument("--sample", type=int, default=15, help="Ile przykładowych braków pokazać.")
    args = parser.parse_args()

    if not args.file.exists():
        print(f"BŁĄD: nie znaleziono pliku {args.file}", file=sys.stderr)
        return 1

    try:
        data = json.loads(args.file.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"BŁĄD: niepoprawny JSON w {args.file}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(data, list):
        print(f"BŁĄD: {args.file} musi zawierać tablicę obiektów.", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []

    seen_ids: set[str] = set()
    brand_counts: Counter[str] = Counter()

    missing_l2l_ids: list[str] = []
    missing_img_ids: list[str] = []
    missing_updated_ids: list[str] = []

    for idx, w in enumerate(data):
        if not isinstance(w, dict):
            errors.append(f"[{idx}] rekord nie jest obiektem.")
            continue

        watch_id = w.get("id")
        if not isinstance(watch_id, str) or not watch_id.strip():
            errors.append(f"[{idx}] brak lub pusty 'id'.")
            label = f"idx:{idx}"
        else:
            label = watch_id
            if watch_id in seen_ids:
                errors.append(f"{watch_id}: zduplikowane 'id'.")
            seen_ids.add(watch_id)

        brand = w.get("brand")
        model = w.get("model")
        if not isinstance(brand, str) or not brand.strip():
            errors.append(f"{label}: brak 'brand'.")
        else:
            brand_counts[brand.strip()] += 1

        if not isinstance(model, str) or not model.strip():
            errors.append(f"{label}: brak 'model'.")

        # Cena
        price_pln = w.get("pricePln")
        price = w.get("price")
        effective_price = price_pln if is_number(price_pln) else (price if is_number(price) else None)
        if effective_price is None or effective_price <= 0:
            # Swiadomy brak ceny (np. model wycofany, tylko uzywany):
            # priceStatus='not_published' oznacza "cena nie zostala podana",
            # to nie jest blad danych.
            if w.get("priceStatus") != "not_published":
                errors.append(f"{label}: brak dodatniej ceny ('pricePln' / 'price').")
        elif is_number(price_pln) and is_number(price) and price_pln != price:
            warnings.append(f"{label}: rozjazd pricePln ({price_pln}) != price ({price}).")

        price_range = w.get("priceRange")
        if price_range is not None:
            if not isinstance(price_range, dict):
                warnings.append(f"{label}: 'priceRange' nie jest obiektem.")
            else:
                p_min = price_range.get("min")
                p_max = price_range.get("max")
                if is_number(p_min) and is_number(p_max) and p_min > p_max:
                    errors.append(f"{label}: priceRange.min ({p_min}) > priceRange.max ({p_max}).")

        price_type = w.get("priceType")
        if price_type is not None and price_type not in VALID_PRICE_TYPES:
            warnings.append(f"{label}: nietypowy priceType '{price_type}'.")

        updated_at = w.get("priceUpdatedAt")
        if not isinstance(updated_at, str) or not YM_RE.match(updated_at):
            missing_updated_ids.append(label)

        # Wymiary
        diameter = w.get("diameterMm") if is_number(w.get("diameterMm")) else w.get("caseDiameterMm")
        if not is_number(diameter) or not (15 <= diameter <= 65):
            warnings.append(f"{label}: nietypowa lub brakująca średnica ({diameter}).")

        thickness = w.get("thicknessMm")
        if thickness is not None and (not is_number(thickness) or not (3 <= thickness <= 30)):
            warnings.append(f"{label}: nietypowa grubość thicknessMm ({thickness}).")

        wr = w.get("waterResistanceM")
        if wr is not None and (not is_number(wr) or wr < 0 or wr > 5000):
            warnings.append(f"{label}: nietypowe waterResistanceM ({wr}).")

        # Lug-to-lug
        l2l = w.get("lugToLugMm")
        if l2l is None:
            missing_l2l_ids.append(label)
        elif not is_number(l2l) or not (20 <= l2l <= 75):
            warnings.append(f"{label}: nietypowe lugToLugMm ({l2l}).")

        # Miniaturka
        img = w.get("imageUrl")
        if img is None or (isinstance(img, str) and not img.strip()):
            missing_img_ids.append(label)
        elif not is_valid_image_url(img):
            warnings.append(f"{label}: podejrzany imageUrl '{img}'.")

    # Sprawdzenie osieroconych wpisów w overrides
    orphan_overrides: list[str] = []
    if args.overrides.exists():
        try:
            ov = json.loads(args.overrides.read_text(encoding="utf-8"))
            if isinstance(ov, dict):
                orphan_overrides = sorted(k for k in ov.keys() if k not in seen_ids)
                for k in orphan_overrides:
                    warnings.append(f"overrides: '{k}' nie istnieje w {args.file}.")
        except Exception as exc:
            warnings.append(f"overrides: błąd odczytu {args.overrides}: {exc}")

    total = len(data)
    has_l2l = total - len(missing_l2l_ids)
    has_img = total - len(missing_img_ids)
    has_upd = total - len(missing_updated_ids)

    print(f"Plik: {args.file}")
    print(f"Rekordów: {total} | Unikalnych marek: {len(brand_counts)}")
    print(
        f"Pokrycie: lugToLugMm {has_l2l}/{total} | "
        f"imageUrl {has_img}/{total} | "
        f"priceUpdatedAt {has_upd}/{total}"
    )

    if missing_l2l_ids and args.sample > 0:
        print(f"Brak lugToLugMm (próbka {min(args.sample, len(missing_l2l_ids))}): {', '.join(missing_l2l_ids[:args.sample])}")
    if missing_img_ids and args.sample > 0:
        print(f"Brak imageUrl (próbka {min(args.sample, len(missing_img_ids))}): {', '.join(missing_img_ids[:args.sample])}")

    if warnings:
        print(f"\nOstrzeżenia ({len(warnings)}):")
        for w_msg in warnings[:30]:
            print(f"  - {w_msg}")
        if len(warnings) > 30:
            print(f"  ... i jeszcze {len(warnings) - 30}")

    if errors:
        print(f"\nBłędy ({len(errors)}):")
        for e_msg in errors[:30]:
            print(f"  - {e_msg}")
        if len(errors) > 30:
            print(f"  ... i jeszcze {len(errors) - 30}")
        return 1

    if args.strict and warnings:
        return 1

    print("\nWalidacja zakończona OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())