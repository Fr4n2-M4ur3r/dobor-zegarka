#!/usr/bin/env python3
"""Automatyzacja brakow koloru i paska: kandydaci do akceptacji.

Skrypt okresowo (GitHub Actions) bierze kolejna paczke modeli z brakiem
koloru tarczy i/lub paska, pobiera strone zrodlowa znana z katalogu
(producenta, gdy taki link jest zapisany; inaczej strone zrodlowa rekordu)
i wyciaga wartosci WYLACZNIE z jawnie oznaczonych pol: JSON-LD Product
(color/material) albo etykiet typu "Dial colour: ...", "Strap: ...",
"Kolor tarczy: ...", "Pasek: ...". Referencja modelu musi wystapic na
stronie. Bez zgadywania z nazwy modelu ani ze zdjecia.

Wynik to artefakt z kandydatami do recznej akceptacji Sebastiana.
Skrypt niczego nie commituje, nie pushuje ani nie wdraza do katalogu,
dzieki czemu zbieranie danych nie zuzywa limitu Muse.

Modele skeleton bez koloru tarczy sa pomijane: brak koloru jest tam
celowy (dataProvenance: skeleton-no-dial-colour).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_lowest_new import load_catalog  # noqa: E402
from scrape_premieres import fetch_with_retries, normalize, strip_tags  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent

# Slownik katalogu: kolor (PL, bez znakow diakrytycznych w bazie).
COLOR_MAP = {
    "black": "czarny", "czarny": "czarny", "czarna": "czarny",
    "white": "bialy", "bialy": "bialy", "biala": "bialy",
    "blue": "niebieski", "niebieski": "niebieski", "niebieska": "niebieski",
    "navy": "niebieski", "light blue": "niebieski",
    "silver": "srebrny", "srebrny": "srebrny", "srebrna": "srebrny",
    "grey": "szary", "gray": "szary", "szary": "szary", "szara": "szary",
    "green": "zielony", "zielony": "zielony", "zielona": "zielony",
    "brown": "brazowy", "brazowy": "brazowy", "brazowa": "brazowy",
    "beige": "bezowy", "cream": "bezowy", "bezowy": "bezowy",
    "pink": "rozowy", "rozowy": "rozowy", "rozowa": "rozowy",
    "champagne": "szampanski", "szampanski": "szampanski",
    "red": "czerwony", "czerwony": "czerwony", "czerwona": "czerwony",
    "orange": "pomaranczowy", "pomaranczowy": "pomaranczowy",
    "yellow": "zolty", "zolty": "zolty", "zolta": "zolty",
    "purple": "fioletowy", "violet": "fioletowy", "fioletowy": "fioletowy",
    "gold": "zloty", "zloty": "zloty", "zlota": "zloty",
    "turquoise": "turkusowy", "turkusowy": "turkusowy",
    "burgundy": "burgundowy", "burgundowy": "burgundowy",
    "salmon": "rozowy", "anthracite": "szary", "olive": "zielony",
}

# Slownik katalogu: pasek. Kolejnosc ma znaczenie (nato przed tkanina,
# bransoleta przed metalem ogolnym).
STRAP_RULES = [
    (r"\bnato\b", "nato"),
    (r"bracelet|bransoleta|metal band|steel band|titanium band", "bransoleta"),
    (r"leather|skora|skorzany|alligator|crocodile|calfskin|suede|nubuck", "skora"),
    (r"rubber|silicone|guma|gumowy|kauczuk|caoutchouc|resin strap", "guma"),
    (r"textile|fabric|canvas|nylon|tkanina|materialowy|sailcloth", "pasek"),
]

COLOR_LABEL = re.compile(
    r"(?:dial\s*(?:colour|color)|kolor\s*tarczy|tarcza|dial)\s*[:\-]\s*"
    r"([A-Za-zÀ-ž][A-Za-zÀ-ž ]{1,30})", re.I)
STRAP_LABEL = re.compile(
    r"(?:strap|bracelet|band|pasek|bransoleta)\s*(?:material|type|rodzaj)?\s*[:\-]\s*"
    r"([A-Za-zÀ-ž0-9][A-Za-zÀ-ž0-9 ,\-]{1,60})", re.I)


def _fold(text: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def map_color(raw: str):
    folded = _fold(raw).strip(" .,-")
    if folded in COLOR_MAP:
        return COLOR_MAP[folded]
    for key in sorted(COLOR_MAP, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", folded):
            return COLOR_MAP[key]
    return None


def map_strap(raw: str):
    folded = _fold(raw)
    for pattern, value in STRAP_RULES:
        if re.search(pattern, folded):
            return value
    return None


def missing_fields(watch: dict) -> list:
    fields = []
    skeleton = "skeleton" in (watch.get("finishStyles") or [])
    if not watch.get("color") and not skeleton:
        fields.append("color")
    if not watch.get("strap"):
        fields.append("strap")
    return fields


def source_url(watch: dict):
    """Link zrodlowy: najpierw nie-Timepiecepedia z migawek cen
    (producent/dealer), inaczej sourceUrl rekordu."""
    for source in (watch.get("priceEstimate") or {}).get("sources") or []:
        url = source.get("url") or ""
        if url and "timepiecepedia.com" not in url and "chrono24" not in url:
            return url
    return watch.get("sourceUrl")


def load_targets(root: Path = ROOT_DIR, catalog=None) -> list:
    catalog = catalog if catalog is not None else load_catalog(root)
    targets = []
    for watch in catalog:
        fields = missing_fields(watch)
        url = source_url(watch)
        if not fields or not watch.get("ref") or not url:
            continue
        targets.append({
            "watchId": watch["id"], "brand": watch.get("brand"),
            "model": watch.get("model"), "ref": watch.get("ref"),
            "missing": fields, "url": url,
            "manufacturerPage": "timepiecepedia.com" not in url,
        })
    # Najpierw strony producentow/dealerow, potem reszta; stabilna kolejnosc.
    targets.sort(key=lambda t: (not t["manufacturerPage"], t["brand"] or "", t["watchId"]))
    return targets


def pick_batch(targets: list, max_requests: int, today=None, chunk=None):
    """Paczka mieszczaca sie w budzecie zapytan, rotowana co 3 dni."""
    if max_requests <= 0:
        return [], 0
    size = max_requests
    chunks = [targets[i:i + size] for i in range(0, len(targets), size)]
    if not chunks:
        return [], 0
    if chunk is None:
        chunk = ((today or date.today()).toordinal() // 3) % len(chunks)
    return chunks[chunk % len(chunks)], chunk


def _json_ld_products(html: str) -> list:
    products = []
    for match in re.finditer(
            r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
            html, re.S | re.I):
        try:
            data = json.loads(match.group(1).strip())
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                if item.get("@type") == "Product":
                    products.append(item)
                stack.extend(v for v in item.values() if isinstance(v, (dict, list)))
            elif isinstance(item, list):
                stack.extend(item)
    return products


def parse_source_page(html: str, target: dict, checked_at=None) -> dict:
    """Kandydaci z jednej strony; tylko jawne pola i zgodna referencja."""
    text = strip_tags(html)
    ref = target["ref"]
    if normalize(ref) not in normalize(text) and normalize(ref) not in normalize(html):
        return {"candidates": [], "reason": "referencja nie wystepuje na stronie"}
    found = {}
    for product in _json_ld_products(html):
        if "color" in target["missing"] and product.get("color"):
            value = map_color(str(product["color"]))
            if value:
                found["color"] = (value, f"JSON-LD color: {product['color']}")
        if "strap" in target["missing"] and product.get("material"):
            value = map_strap(str(product["material"]))
            if value:
                found["strap"] = (value, f"JSON-LD material: {product['material']}")
    if "color" in target["missing"] and "color" not in found:
        for match in COLOR_LABEL.finditer(text):
            value = map_color(match.group(1))
            if value:
                found["color"] = (value, f"etykieta strony: {match.group(0).strip()[:80]}")
                break
    if "strap" in target["missing"] and "strap" not in found:
        for match in STRAP_LABEL.finditer(text):
            value = map_strap(match.group(1))
            if value:
                found["strap"] = (value, f"etykieta strony: {match.group(0).strip()[:80]}")
                break
    candidates = [{
        "watchId": target["watchId"], "brand": target["brand"],
        "model": target["model"], "ref": ref, "field": field,
        "value": value, "evidence": evidence, "url": target["url"],
        "sourceDomain": urlparse(target["url"]).netloc,
        "checkedAt": checked_at or date.today().isoformat(),
    } for field, (value, evidence) in sorted(found.items())]
    return {"candidates": candidates,
            "reason": None if candidates else "brak jawnego pola koloru/paska na stronie"}


def build_report(batch, candidates, checked, errors, chunk=0, total=0,
                 checked_at=None) -> dict:
    # Deduplikacja: jeden kandydat na model+pole, tylko pola nadal brakujace
    # (targets budowane z biezacego katalogu, wiec uzupelnione nie wracaja).
    seen, unique = set(), []
    for candidate in candidates:
        key = (candidate["watchId"], candidate["field"])
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "summary": {
            "targetsTotal": total, "batch": chunk, "checked": len(checked),
            "candidates": len(unique), "errors": len(errors),
        },
        "candidates": unique,
        "checkedWithoutCandidate": checked,
        "errors": errors,
        "note": "Kandydaci do recznej akceptacji Sebastiana; skrypt niczego "
                "nie wdraza ani nie commituje.",
    }


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        "# Kandydaci brakow koloru i paska do akceptacji", "",
        f"Data sprawdzenia: {report['checkedAt']}", "",
        f"- Modeli z brakami w kolejce: {s['targetsTotal']}",
        f"- Sprawdzonych w paczce: {s['checked']}",
        f"- Kandydatow: {s['candidates']}",
        f"- Bledow pobrania: {s['errors']}", "",
        "Nic nie zostalo wdrozene do katalogu. Decyzja nalezy do Sebastiana.",
        "", "## Kandydaci", "",
    ]
    if not report["candidates"]:
        lines.append("Brak kandydatow w tym przebiegu.")
    for c in report["candidates"]:
        lines.append(f"- **{c['brand']} {c['model']}** ({c['ref']}): "
                     f"{c['field']} = {c['value']}")
        lines.append(f"  - Dowod: {c['evidence']}")
        lines.append(f"  - Zrodlo: {c['url']}")
    if report["errors"]:
        lines += ["", "## Bledy pobrania", ""]
        for e in report["errors"]:
            lines.append(f"- {e['watchId']}: {e['url']} — {e['error']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--max-requests", type=int, default=30)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--max-bytes", type=int, default=2_000_000)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report-md", type=Path)
    args = parser.parse_args(argv)

    targets = load_targets()
    batch, chunk = pick_batch(targets, max(0, args.max_requests))
    candidates, checked, errors = [], [], []
    for index, target in enumerate(batch):
        if index and args.delay > 0:
            time.sleep(args.delay)
        try:
            html = fetch_with_retries(
                target["url"], timeout=args.timeout, max_bytes=args.max_bytes,
                retries=max(0, args.retries), delay=max(0.0, args.delay))
        except Exception as exc:  # siec/blokada: raport, nie zgadywanie
            errors.append({"watchId": target["watchId"], "url": target["url"],
                           "error": str(exc)})
            continue
        result = parse_source_page(html, target)
        candidates.extend(result["candidates"])
        if not result["candidates"]:
            checked.append({"watchId": target["watchId"], "ref": target["ref"],
                            "url": target["url"], "reason": result["reason"]})
    report = build_report(batch, candidates, checked, errors,
                          chunk=chunk, total=len(targets))
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano {len(report['candidates'])} kandydatow, "
              f"bledow: {len(errors)} -> {args.output}")
    else:
        print(payload)
    if args.report_md:
        args.report_md.parent.mkdir(parents=True, exist_ok=True)
        args.report_md.write_text(render_markdown(report), encoding="utf-8")
    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
