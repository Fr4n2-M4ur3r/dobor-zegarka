#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_PRICE_TYPES = {"street", "msrp", "market"}


def is_positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def infer_price_type(watch: dict[str, Any]) -> str:
    existing = watch.get("priceType")
    if existing in VALID_PRICE_TYPES:
        return existing

    conditions = watch.get("condition") or []
    if isinstance(conditions, list):
        norm = {str(c).lower() for c in conditions}
        if "vintage" in norm or ("uzywany" in norm and "nowy" not in norm):
            return "market"

    if watch.get("isVintage"):
        return "market"

    return "msrp"


def round_pln(value: float, step: int = 50) -> int:
    if step <= 0:
        return int(round(value))
    return int(round(value / step) * step)


def get_source_price(watch: dict[str, Any]) -> float | None:
    price_pln = watch.get("pricePln")
    if is_positive_number(price_pln):
        return float(price_pln)

    price = watch.get("price")
    if is_positive_number(price):
        return float(price)

    return None


def normalize_watch(
    watch: dict[str, Any],
    period: str,
    step: int,
    refresh_date: bool = False,
) -> dict[str, Any]:
    updated = dict(watch)
    source_price = get_source_price(updated)

    if source_price is not None:
        rounded = round_pln(source_price, step=step)
        updated["pricePln"] = rounded
        updated["price"] = rounded

        price_range = updated.get("priceRange")
        has_valid_range = (
            isinstance(price_range, dict)
            and is_positive_number(price_range.get("min"))
            and is_positive_number(price_range.get("max"))
            and price_range["min"] <= price_range["max"]
        )
        if not has_valid_range:
            low = round_pln(rounded * 0.92, step=step)
            high = round_pln(rounded * 1.08, step=step)
            updated["priceRange"] = {
                "min": min(low, rounded),
                "max": max(high, rounded),
            }

    updated["priceType"] = infer_price_type(updated)
    if refresh_date:
        updated["priceUpdatedAt"] = period
    else:
        updated.setdefault("priceUpdatedAt", period)
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Ujednolica pola cenowe w watches.json")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--step", type=int, default=50, help="Zaokrąglenie PLN (np. 50 lub 100)")
    parser.add_argument("--dry-run", action="store_true", help="Tylko podgląd statystyk bez zapisu")
    parser.add_argument("--backup", action="store_true", help="Tworzy kopię watches.json.bak")
    parser.add_argument(
        "--refresh-date",
        action="store_true",
        help="Nadpisuje priceUpdatedAt bieżącym YYYY-MM zamiast tylko uzupełniać braki",
    )
    args = parser.parse_args()

    if args.step <= 0:
        raise ValueError("--step musi być liczbą dodatnią.")

    data = json.loads(args.file.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Oczekiwano tablicy JSON na najwyższym poziomie.")

    period = datetime.now(timezone.utc).strftime("%Y-%m")
    normalized = [
        normalize_watch(item, period=period, step=args.step, refresh_date=args.refresh_date)
        if isinstance(item, dict)
        else item
        for item in data
    ]

    counts: dict[str, int] = {}
    synced = 0
    for orig, item in zip(data, normalized):
        if not isinstance(item, dict):
            continue
        pt = item.get("priceType", "unknown")
        counts[pt] = counts.get(pt, 0) + 1
        if isinstance(orig, dict) and orig.get("pricePln") != orig.get("price"):
            synced += 1

    print(f"Przetworzono {len(normalized)} pozycji (zsynchronizowano rozjazdów price/pricePln: {synced}). Typy cen: {counts}")

    if args.dry_run:
        print("Tryb --dry-run: plik nie został nadpisany.")
        return

    if args.backup:
        shutil.copy2(args.file, args.file.with_suffix(args.file.suffix + ".bak"))

    args.file.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Zapisano {args.file}")


if __name__ == "__main__":
    main()