#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Porównuje watches.json względem poprzedniego stanu")
    parser.add_argument("--file", default="watches.json", help="Ścieżka do watches.json")
    parser.add_argument("--base-ref", default="HEAD~1", help="Git ref do porównania (np. HEAD~1 lub origin/main)")
    parser.add_argument("--max-removed", type=int, default=0, help="Maks. liczba usuniętych rekordów (0 = blokuj)")
    parser.add_argument("--summary-md", type=Path, help="Opcjonalny plik podsumowania Markdown")
    parser.add_argument("--json-out", type=Path, help="Opcjonalny raport JSON")
    args = parser.parse_args()

    current_items = load_file_json(Path(args.file))
    current_map = index_by_id(current_items)

    try:
        old_items = load_git_json(args.base_ref, args.file)
        old_map = index_by_id(old_items)
    except RuntimeError as exc:
        print(f"[INFO] Brak bazowego pliku w {args.base_ref} ({exc}). Traktuję wszystkie rekordy jako dodane.")
        old_map = {}

    old_ids = set(old_map)
    new_ids = set(current_map)

    added = sorted(new_ids - old_ids)
    removed = sorted(old_ids - new_ids)

    changed: list[dict[str, Any]] = []
    for wid in sorted(old_ids & new_ids):
        before = old_map[wid]
        after = current_map[wid]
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
        "added": added,
        "removed": removed,
        "changed": changed,
    }

    print(
        f"Base: {args.base_ref} | Przed: {len(old_map)} | Po: {len(current_map)} | "
        f"+{len(added)} / -{len(removed)} / ~{len(changed)}"
    )
    if added:
        print("Dodane:", ", ".join(added[:25]), "..." if len(added) > 25 else "")
    if removed:
        print("Usunięte:", ", ".join(removed[:25]), "..." if len(removed) > 25 else "")
    if changed:
        for entry in changed[:20]:
            fields = ", ".join(
                f"{k}: {v['from']} -> {v['to']}" for k, v in entry["diffs"].items()
            )
            print(f"  ~ {entry['id']}: {fields}")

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
    ]
    if removed:
        md_lines += ["", "**Usunięte ID:**", ", ".join(f"`{x}`" for x in removed[:50])]
    if changed:
        md_lines += ["", "**Przykładowe zmiany:**"]
        for entry in changed[:15]:
            summary = "; ".join(f"`{k}`: `{v['from']}` → `{v['to']}`" for k, v in entry["diffs"].items())
            md_lines.append(f"- `{entry['id']}`: {summary}")

    md_text = "\n".join(md_lines) + "\n"
    if args.summary_md:
        args.summary_md.write_text(md_text, encoding="utf-8")

    if len(removed) > args.max_removed:
        print(f"[BŁĄD] Usunięto {len(removed)} rekordów (limit: {args.max_removed}).", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())