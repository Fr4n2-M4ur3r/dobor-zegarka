from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def infer_price_type(watch: dict[str, Any]) -> str:
    existing = watch.get("priceType")
    if existing in {"street", "msrp", "market"}:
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
    return int(round(value / step) * step)


def normalize_watch(watch: dict[str, Any], period: str, step: int) -> dict[str, Any]:
    updated = dict(watch)
    raw_price = updated.get("price")

    if isinstance(raw_price, (int, float)) and raw_price > 0:
        rounded = round_pln(float(raw_price), step=step)
        updated["price"] = rounded

        if not isinstance(updated.get("priceRange"), dict):
            # Lekkie widełki orientacyjne, jeśli brakuje ręcznego zakresu
            low = round_pln(rounded * 0.92, step=step)
            high = round_pln(rounded * 1.08, step=step)
            updated["priceRange"] = {"min": min(low, rounded), "max": max(high, rounded)}

    updated["priceType"] = infer_price_type(updated)
    updated.setdefault("priceUpdatedAt", period)
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Ujednolica pola cenowe w watches.json")
    parser.add_argument("--file", type=Path, default=Path("watches.json"))
    parser.add_argument("--step", type=int, default=50, help="Zaokrąglenie PLN (np. 50 lub 100)")
    parser.add_argument("--dry-run", action="store_true", help="Tylko podgląd statystyk bez zapisu")
    parser.add_argument("--backup", action="store_true", help="Tworzy kopię watches.json.bak")
    args = parser.parse_args()

    data = json.loads(args.file.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Oczekiwano tablicy JSON na najwyższym poziomie.")

    period = datetime.now(timezone.utc).strftime("%Y-%m")
    normalized = [normalize_watch(item, period=period, step=args.step) for item in data]

    counts: dict[str, int] = {}
    for item in normalized:
        pt = item.get("priceType", "unknown")
        counts[pt] = counts.get(pt, 0) + 1

    print(f"Przetworzono {len(normalized)} pozycji. Typy cen: {counts}")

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