#!/usr/bin/env python3
"""Raport kandydatow na duplikaty modeli w katalogu Doboru Zegarka.

Tylko biblioteka standardowa. Skrypt czyta wygenerowany katalog
(data/generated-watch-catalog/watches-*.json) i grupuje rekordy o tej
samej znormalizowanej marce i referencji. Wynik to raport (JSON + MD)
do recznej akceptacji Sebastiana: skrypt niczego nie scala, nie zmienia
danych katalogu i nie wykonuje zadnych zapytan sieciowych.

Grupy juz rozstrzygniete przez Sebastiana (KNOWN_GROUPS) trafiaja do
osobnej sekcji raportu, zeby nie wracaly jako nowi kandydaci.
"""

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_DIR = ROOT / "data" / "generated-watch-catalog"

# Referencje-zastepniki: nie identyfikuja modelu, wiec nie moga tworzyc
# grup duplikatow (np. 41 rekordow z ref "N/A" roznych marek).
PLACEHOLDER_REFS = {"", "na", "none", "null", "unknown", "brak", "bd"}

# Grupy rozstrzygniete decyzja Sebastiana: (znormalizowana marka,
# znormalizowana referencja) -> notatka. Rekordy zostaja osobno.
KNOWN_GROUPS = {
    ("traska", "4217"): (
        "Decyzja Sebastiana z 2026-12-31: oba rekordy Traska Venturer GMT "
        "zostaja (zwykly i Meteorite Original - 2026 edition), to nie duplikat."
    ),
}

# Pola pokazywane w raporcie i porownywane miedzy rekordami grupy.
COMPARE_FIELDS = (
    "model", "color", "category", "movement", "diameterMm",
    "thicknessMm", "waterResistanceM", "strap", "pricePln",
)


def normalize(value):
    """Male litery, bez znakow diakrytycznych i interpunkcji.

    Dzieki temu "103.079" i "103079" oraz "NOMOS Glashutte" i
    "Nomos Glashütte" trafiaja do tej samej grupy kandydatow.
    """
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]", "", text)


def load_catalog(catalog_dir):
    """Wczytaj wszystkie paczki watches-*.json wygenerowanego katalogu."""
    items = []
    for path in sorted(Path(catalog_dir).glob("watches-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            items.extend(data)
    return items


def record_summary(watch):
    summary = {
        "id": watch.get("id"),
        "brand": watch.get("brand"),
        "model": watch.get("model"),
        "ref": watch.get("ref"),
    }
    for field in COMPARE_FIELDS:
        if field != "model":
            summary[field] = watch.get(field)
    if watch.get("refWorkingName"):
        summary["refWorkingName"] = True
    return summary


def differing_fields(records):
    """Pola, ktorymi rekordy grupy roznia sie miedzy soba."""
    diffs = []
    for field in COMPARE_FIELDS:
        values = {json.dumps(r.get(field), ensure_ascii=False, sort_keys=True)
                  for r in records}
        if len(values) > 1:
            diffs.append(field)
    return diffs


def find_duplicate_groups(items):
    """Grupy tej samej marki i referencji o roznych id.

    Zwraca (kandydaci, znane, pominiete): kandydaci do decyzji, grupy
    juz rozstrzygniete oraz liczbe rekordow pominietych (brak referencji
    albo referencja-zastepnik).
    """
    grouped = defaultdict(list)
    skipped = 0
    for watch in items:
        brand_key = normalize(watch.get("brand"))
        ref_key = normalize(watch.get("ref"))
        if not brand_key or ref_key in PLACEHOLDER_REFS:
            skipped += 1
            continue
        grouped[(brand_key, ref_key)].append(watch)

    candidates, known = [], []
    for (brand_key, ref_key), records in sorted(grouped.items()):
        if len({r.get("id") for r in records}) < 2:
            continue
        records = sorted(records, key=lambda r: str(r.get("id")))
        summaries = [record_summary(r) for r in records]
        group = {
            "brand": records[0].get("brand"),
            "ref": records[0].get("ref"),
            "brandKey": brand_key,
            "refKey": ref_key,
            "recordCount": len(records),
            "differingFields": differing_fields(records),
            "records": summaries,
        }
        note = KNOWN_GROUPS.get((brand_key, ref_key))
        if note:
            group["decision"] = note
            known.append(group)
        else:
            candidates.append(group)
    return candidates, known, skipped


def build_report(items, checked_at=None, max_groups=200):
    candidates, known, skipped = find_duplicate_groups(items)
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "catalogModels": len(items),
        "catalogBrands": len({normalize(i.get("brand")) for i in items
                               if normalize(i.get("brand"))}),
        "skippedNoRef": skipped,
        "candidateGroups": len(candidates),
        "candidateRecords": sum(g["recordCount"] for g in candidates),
        "knownGroups": len(known),
        "truncated": len(candidates) > max_groups,
        "candidates": candidates[:max_groups],
        "known": known,
    }


def _group_lines(group):
    lines = [f"### {group['brand']} {group['ref']} "
             f"({group['recordCount']} rekordy)"]
    if group.get("decision"):
        lines.append(f"- {group['decision']}")
    if group["differingFields"]:
        lines.append("- Rozniace pola: " + ", ".join(group["differingFields"]))
    else:
        lines.append("- Rekordy identyczne w porownywanych polach.")
    for record in group["records"]:
        details = [f"`{record['id']}`", str(record.get("model"))]
        for field in ("color", "diameterMm", "pricePln"):
            if record.get(field) is not None:
                details.append(f"{field}: {record[field]}")
        if record.get("refWorkingName"):
            details.append("ref roboczy (nazwa modelu)")
        lines.append("- " + " · ".join(details))
    lines.append("")
    return lines


def render_markdown(report):
    lines = [
        "# Duplikaty modeli - kandydaci do decyzji",
        "",
        f"Data sprawdzenia: {report['checkedAt']}",
        f"Katalog: {report['catalogModels']} modeli, "
        f"{report['catalogBrands']} marek.",
        f"Pominiete bez referencji (lub zastepnik): {report['skippedNoRef']}.",
        "",
        "Raport tylko do recznej akceptacji: nic nie zostalo scalone ani "
        "zmienione w katalogu.",
        "",
        f"## Kandydaci ({report['candidateGroups']} grup, "
        f"{report['candidateRecords']} rekordow)",
        "",
    ]
    if report["candidates"]:
        for group in report["candidates"]:
            lines.extend(_group_lines(group))
        if report["truncated"]:
            lines.append("Lista przycieta do limitu grup; pelna liczba "
                         "powyzej, szczegoly w kandydaci.json.")
            lines.append("")
    else:
        lines.append("Brak nowych kandydatow na duplikaty "
                     "(ta sama marka i referencja).")
        lines.append("")
    lines.append(f"## Znane i rozstrzygniete ({report['knownGroups']} grup)")
    lines.append("")
    if report["known"]:
        for group in report["known"]:
            lines.extend(_group_lines(group))
    else:
        lines.append("Brak.")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci", action="store_true",
                        help="tryb GitHub Actions (bez pytan)")
    parser.add_argument("--catalog-dir", default=str(DEFAULT_CATALOG_DIR))
    parser.add_argument("--max-groups", type=int, default=200,
                        help="limit grup w raporcie (jak limity innych "
                             "automatyzacji; nadwyzka tylko zliczana)")
    parser.add_argument("--output", help="sciezka raportu JSON")
    parser.add_argument("--report-md", help="sciezka raportu Markdown")
    args = parser.parse_args(argv)

    items = load_catalog(args.catalog_dir)
    if not items:
        print(f"Brak modeli w katalogu: {args.catalog_dir}", file=sys.stderr)
        return 1
    report = build_report(items, max_groups=max(1, args.max_groups))
    markdown = render_markdown(report)
    if args.output:
        Path(args.output).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if args.report_md:
        Path(args.report_md).write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
