#!/usr/bin/env python3
"""Pilot scrapera premier: kandydaci ze stron producentow do akceptacji.

Skrypt pobiera strony produktow producentow (5 marek pilota), wyciaga
nazwe, referencje, cene i podstawowa specyfikacje, deduplikuje wzgledem
katalogu i wypisuje kandydatow JSON. Niczego nie wdraza automatycznie:
wynik jest lista do recznej akceptacji przed dodaniem do bazy.

Uzycie:
    python3 scripts/scrape_premieres.py --output kandydaci.json
    python3 scripts/scrape_premieres.py --url https://... --brand Farer
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT_DIR = Path(__file__).resolve().parent.parent

# Pilot: 5 marek, strony produktow producentow (nie retailerow).
PILOT_TARGETS = [
    {"brand": "Farer", "url": "https://eur.farer.com/products/endeavour-iv"},
    {"brand": "Traska", "url": "https://www.traskawatch.com/products/venturer-gmt-meteorite"},
    {"brand": "Baltic", "url": "https://shop.baltic-watches.com/products/stepgraph-pebble-lapis-lazuli"},
    {"brand": "Brew", "url": "https://www.brew-watches.com/products/metric-automatic-10th-anniversary"},
    {"brand": "Tsao Baltimore", "url": "https://tsaobaltimore.com/products/balt-pilot-worldtimer-camden-orange"},
]

CURRENCY_BY_SYMBOL = {"€": "EUR", "$": "USD", "£": "GBP", "zł": "PLN"}


def normalize(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def strip_tags(html: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def parse_json_ld(html: str) -> dict:
    """Wyciaga pierwszy Product z JSON-LD (Shopify/WooCommerce/Squarespace)."""
    for match in re.finditer(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S | re.I
    ):
        try:
            data = json.loads(match.group(1).strip())
        except (ValueError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Product":
                offers = item.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = offers.get("price") or offers.get("lowPrice")
                return {
                    "model": item.get("name"),
                    "ref": item.get("sku") or item.get("mpn"),
                    "price": float(price) if price not in (None, "") else None,
                    "currency": offers.get("priceCurrency"),
                    "availability": str(offers.get("availability") or "").rsplit("/", 1)[-1] or None,
                }
    return {}


def parse_meta_price(html: str) -> dict:
    amount = re.search(r'property="og:price:amount"\s+content="([\d.,]+)"', html)
    currency = re.search(r'property="og:price:currency"\s+content="([A-Z]{3})"', html)
    title = re.search(r'property="og:title"\s+content="([^"]+)"', html)
    if not amount:
        return {}
    return {
        "model": unescape(title.group(1)) if title else None,
        "price": float(amount.group(1).replace(",", ".")),
        "currency": currency.group(1) if currency else None,
    }


def parse_price_text(text: str) -> dict:
    match = re.search(r"([€$£])\s?([\d][\d\s.,]*)|([\d][\d\s.,]*)\s?(EUR|USD|GBP|CHF|PLN|zł)\b", text)
    if not match:
        return {}
    if match.group(1):
        currency, raw = CURRENCY_BY_SYMBOL[match.group(1)], match.group(2)
    else:
        raw, currency = match.group(3), CURRENCY_BY_SYMBOL.get(match.group(4), match.group(4))
    raw = raw.replace("\xa0", "").replace(" ", "")
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        raw = raw.replace(",", ".")
    try:
        return {"price": float(raw), "currency": currency}
    except ValueError:
        return {}


def parse_specs(text: str) -> dict:
    specs = {}
    diameter = re.search(r"(\d{2}(?:[.,]\d)?)\s?mm\s*(?:case|diameter|kopert)", text, re.I)
    if not diameter:
        diameter = re.search(r"(?:diameter|średnica|case size)[:\s]*(\d{2}(?:[.,]\d)?)\s?mm", text, re.I)
    if diameter:
        specs["diameterMm"] = float(diameter.group(1).replace(",", "."))
    thickness = re.search(r"(?:thickness|grubość|height)[:\s]*(\d{1,2}(?:[.,]\d+)?)\s?mm", text, re.I)
    if thickness:
        specs["thicknessMm"] = float(thickness.group(1).replace(",", "."))
    lug = re.search(r"(?:lug[\s-]to[\s-]lug)[:\s]*(\d{2}(?:[.,]\d+)?)\s?mm", text, re.I)
    if lug:
        specs["lugToLugMm"] = float(lug.group(1).replace(",", "."))
    wr = re.search(r"(\d{2,4})\s?m\s*(?:water|WR|wodoszczel)", text, re.I)
    if not wr:
        wr = re.search(r"(?:water resistance|wodoszczelność)[:\s]*(\d{2,4})\s?m\b", text, re.I)
    if wr:
        specs["waterResistanceM"] = int(wr.group(1))
    return specs


def parse_product_page(html: str, brand: str, url: str) -> dict:
    text = strip_tags(html)
    candidate = {"brand": brand, "sourceUrl": url}
    for parsed in (parse_json_ld(html), parse_meta_price(html), parse_price_text(text)):
        for key, value in parsed.items():
            if value not in (None, "") and candidate.get(key) in (None, ""):
                candidate[key] = value
    candidate.update(parse_specs(text))
    # Status VAT tylko wprost ze strony, bez zgadywania.
    lowered = text.lower()
    if re.search(r"(excl\.?|excluding|without|bez)\s*(vat|tax)", lowered):
        candidate["vatStatus"] = "excluded"
    elif re.search(r"(incl\.?|including|z)\s*(vat|tax)", lowered):
        candidate["vatStatus"] = "included"
    candidate["fieldsFound"] = sorted(
        k for k in ("model", "ref", "price", "currency", "diameterMm",
                    "thicknessMm", "lugToLugMm", "waterResistanceM", "vatStatus")
        if candidate.get(k) not in (None, "")
    )
    return candidate


def load_catalog_keys(root: Path = ROOT_DIR) -> set:
    keys = set()
    watches_path = root / "watches.json"
    if watches_path.exists():
        for watch in json.loads(watches_path.read_text(encoding="utf-8")):
            if not isinstance(watch, dict):
                continue
            keys.add((normalize(watch.get("brand")), normalize(watch.get("model"))))
            if watch.get("ref"):
                keys.add((normalize(watch.get("brand")), normalize(watch.get("ref"))))
    return keys


def mark_duplicates(candidates: list, catalog_keys: set) -> list:
    for candidate in candidates:
        brand = normalize(candidate.get("brand"))
        candidate["inCatalog"] = any(
            (brand, normalize(candidate.get(field))) in catalog_keys
            for field in ("model", "ref")
            if candidate.get(field)
        )
    return candidates


def fetch(url: str, timeout: int = 30) -> str:
    request = Request(url, headers={"User-Agent": "DoborZegarka-premiere-scraper/0.1"})
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Pojedynczy URL producenta zamiast pilota 5 marek")
    parser.add_argument("--brand", help="Marka dla --url")
    parser.add_argument("--output", type=Path, help="Plik JSON z kandydatami (domyslnie stdout)")
    args = parser.parse_args(argv)

    targets = (
        [{"brand": args.brand or "", "url": args.url}] if args.url else PILOT_TARGETS
    )
    candidates, errors = [], []
    for target in targets:
        try:
            html = fetch(target["url"])
        except Exception as exc:  # siec/blokada producenta: raport, nie zgadywanie
            errors.append({"brand": target["brand"], "url": target["url"], "error": str(exc)})
            continue
        candidates.append(parse_product_page(html, target["brand"], target["url"]))
    mark_duplicates(candidates, load_catalog_keys())
    report = {
        "pilotBrands": [t["brand"] for t in targets],
        "candidates": candidates,
        "errors": errors,
        "note": "Kandydaci do recznej akceptacji; skrypt niczego nie wdraza.",
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano {len(candidates)} kandydatow, bledow: {len(errors)} -> {args.output}")
    else:
        print(payload)
    return 0 if candidates else 1


if __name__ == "__main__":
    sys.exit(main())
