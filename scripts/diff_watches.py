#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any


def load_git_json(ref: str, file_path: str) -> list[dict[str, Any]]:
    proc = subprocess.run(
        ["git", "show", f"{ref}:{file_path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Nie udało się pobrać {ref}:{file_path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    if not isinstance(data, list):
        raise ValueError(f"{ref}:{file_path} nie jest tablicą JSON.")
    return data


def load_file_json(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} nie jest tablicą JSON.")
    return data


def index_by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for item in items:
        wid = str(item.get("id", "")).strip()
        if not wid:
            raise ValueError(f"Rekord bez id: {item}")
        if wid in out:
            raise ValueError(f"Duplikat id w pojedynczym pliku: {wid}")
        out[wid] = item
    return out


def parse_price(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else None
    return None


def detect_price_anomalies(
    wid: str,
    before: dict[str, Any],
    after: dict[str, Any],
    max_change_pct: float,
    allow_zero_price: bool,
) -> list[dict[str, Any]]:
    old_raw = before.get("pricePln")
    new_raw = after.get("pricePln")
    old_price = parse_price(old_raw)
    new_price = parse_price(new_raw)

    anomalies: list[dict[str, Any]] = []

    if new_price is None or (new_price <= 0 and not allow_zero_price):
        anomalies.append(
            {
                "id": wid,
                "reason": "zero_or_invalid_price",
                "from": old_raw,
                "to": new_raw,
                "change_pct": None,
            }
        )
        return anomalies

    if old_price is not None and old_price > 0 and new_price > 0 and old_price != new_price:
        change_pct = ((new_price - old_price) / old_price) * 100.0
        if abs(change_pct) > max_change_pct:
            anomalies.append(
                {
                    "id": wid,
                    "reason": "price_spike" if change_pct > 0 else "price_drop",
                    "from": old_price,
                    "to": new_price,
                    "change_pct": round(change_pct, 2),
                }
            )

    return anomalies


def main() -> int:
    parser = argparse.ArgumentParser(description="Porównuje watches.json i wykrywa anomalie cenowe")
    parser.add_argument("--file", default="watches.json", help="Ścieżka do watches.json")
    parser.add_argument("--base-ref", default="HEAD~1", help="Git ref do porównania")
    parser.add_argument("--max-removed", type=int, default=0, help="Maks. liczba usuniętych rekordów")
    parser.add_argument("--max-price-change-pct", type=float, default=50.0, help="Maks. zmiana pricePln w %")
    parser.add_argument("--allow-zero-price", action="store_true", help="Nie traktuj pricePln <= 0 jako anomalii")
    parser.add_argument("--no-fail-on-price-anomaly", action="store_true", help="Tylko raportuj anomalie cenowe")
    parser.add_argument(
        "--relax-guards",
        action="store_true",
        help="Luzuje limity (max-removed=999, brak błędu na anomaliach cenowych)",
    )
    parser.add_argument("--summary-md", type=Path, help="Opcjonalny plik podsumowania Markdown")
    parser.add_argument("--json-out", type=Path, help="Opcjonalny raport JSON")
    args = parser.parse_args()

    max_removed = 999 if args.relax_guards else args.max_removed
    fail_on_price_anomaly = False if args.relax_guards else (not args.no_fail_on_price_anomaly)

    current_items = load_file_json(Path(args.file))
    current_map = index_by_id(current_items)

    try:
        old_items = load_git_json(args.base_ref, args.file)
        old_map = index_by_id(old_items)
    except RuntimeError as exc:
        print(f"[INFO] Brak bazowego pliku w {args.base_ref} ({exc}).")
        old_map = {}

    old_ids = set(old_map)
    new_ids = set(current_map)

    added = sorted(new_ids - old_ids)
    removed = sorted(old_ids - new_ids)

    changed: list[dict[str, Any]] = []
    price_anomalies: list[dict[str, Any]] = []

    for wid in sorted(old_ids & new_ids):
        before = old_map[wid]
        after = current_map[wid]

        price_anomalies.extend(
            detect_price_anomalies(
                wid=wid,
                before=before,
                after=after,
                max_change_pct=args.max_price_change_pct,
                allow_zero_price=args.allow_zero_price,
            )
        )

        if before != after:
            keys = sorted(set(before) | set(after))
            diffs = {
                k: {"from": before.get(k), "to": after.get(k)}
                for k in keys
                if before.get(k) != after.get(k)
            }
            changed.append({"id": wid, "diffs": diffs})

    report = {
        "base_ref": args.base_ref,
        "total_before": len(old_map),
        "total_after": len(current_map),
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "price_anomaly_count": len(price_anomalies),
        "max_price_change_pct": args.max_price_change_pct,
        "added": added,
        "removed": removed,
        "changed": changed,
        "price_anomalies": price_anomalies,
    }

    print(
        f"Base: {args.base_ref} | Przed: {len(old_map)} | Po: {len(current_map)} | "
        f"+{len(added)} / -{len(removed)} / ~{len(changed)} | anomalie cenowe: {len(price_anomalies)}"
    )

    if args.json_out:
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        "### Watch Finder — diff `watches.json`",
        "",
        f"- **Baza:** `{args.base_ref}`",
        f"- **Rekordy:** `{len(old_map)}` → `{len(current_map)}`",
        f"- **Dodane (`added`):** `{len(added)}`",
        f"- **Usunięte (`removed`):** `{len(removed)}`",
        f"- **Zmienione (`changed`):** `{len(changed)}`",
        f"- **Anomalie cenowe (próg ±{args.max_price_change_pct:g}%):** `{len(price_anomalies)}`",
    ]
    if removed:
        md_lines += ["", "**Usunięte ID:**", ", ".join(f"`{x}`" for x in removed[:50])]
    if price_anomalies:
        md_lines += ["", "**Anomalie `pricePln`:**"]
        for a in price_anomalies[:25]:
            pct = f" (`{a['change_pct']:+.2f}%`)" if a["change_pct"] is not None else ""
            md_lines.append(f"- `{a['id']}` (`{a['reason']}`): `{a['from']}` → `{a['to']}`{pct}")

    if args.summary_md:
        args.summary_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    errors: list[str] = []
    if len(removed) > max_removed:
        errors.append(f"Usunięto {len(removed)} rekordów (limit: {max_removed}).")
    if price_anomalies and fail_on_price_anomaly:
        errors.append(f"Wykryto {len(price_anomalies)} anomalii cenowych w pricePln.")

    if errors:
        for err in errors:
            print(f"[BŁĄD] {err}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())