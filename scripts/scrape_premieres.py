#!/usr/bin/env python3
"""Pilot scrapera premier: kandydaci ze stron producentow do akceptacji.

Skrypt pobiera strony produktow producentow (5 marek pilota), wyciaga
nazwe, referencje, cene i podstawowa specyfikacje, deduplikuje wzgledem
katalogu i wypisuje kandydatow JSON. Niczego nie wdraza automatycznie:
wynik jest lista do recznej akceptacji przed dodaniem do bazy.

Uzycie:
    python3 scripts/scrape_premieres.py --output kandydaci.json
    python3 scripts/scrape_premieres.py --url https://... --brand Farer
    python3 scripts/scrape_premieres.py --ci --output kandydaci.json --report-md kandydaci.md

Tryb --ci (GitHub Actions): limity zapytan, przerwy miedzy zapytaniami,
ponowienia tylko dla bledow przejsciowych, raport JSON + Markdown do
artefaktu. Blad jednej marki nie wywraca calego przebiegu; --strict
przywraca kod wyjscia 1 przy bledach. Skrypt nigdy nie commituje ani
nie wdraza kandydatow do katalogu.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import date
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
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

# Pierwsza rozszerzona paczka 5 marek. Każdy adres wskazuje stronę
# producenta/marki z ceną i referencją; błędy pojedynczej marki trafiają
# do raportu zamiast przerywać cały przebieg.
NEXT_TARGETS = [
    {"brand": "Horage", "url": "https://horage.com/products/k1"},
    {"brand": "Christopher Ward", "url": "https://www.christopherward.com/en/c12-la-joux-perret.html"},
    {"brand": "Yema", "url": "https://yema.com/products/yema-superman-500"},
    {"brand": "Zelos", "url": "https://zeloswatches.com/products/horizon-36"},
    {"brand": "Formex", "url": "https://formexwatch.com/products/essence-chronometer"},
]

# Pilot duzych marek: strony news producentow. Seiko i Citizen wypuszczaja
# najwiecej premier, ale nie maja prostych stron produktowych jak
# mikrobrandy - kandydatem jest najnowszy komunikat prasowy do akceptacji.
NEWS_TARGETS = [
    {"brand": "Seiko", "url": "https://www.seikowatches.com/global-en/news"},
    {"brand": "Citizen", "url": "https://www.citizenwatch-global.com/news/"},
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
    raw_amount = amount.group(1).replace("\xa0", "").replace(" ", "")
    if "," in raw_amount and "." in raw_amount:
        raw_amount = raw_amount.replace(".", "").replace(",", ".")
    elif "," in raw_amount:
        raw_amount = raw_amount.replace(",", ".")
    elif raw_amount.count(".") > 1:
        prefix, decimal = raw_amount.rsplit(".", 1)
        raw_amount = prefix.replace(".", "") + "." + decimal
    return {
        "model": unescape(title.group(1)) if title else None,
        "price": float(raw_amount),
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


def parse_news_listing(html: str, base_url: str, limit: int = 3) -> list:
    """Linki do artykulow news z data w adresie, najnowsze pierwsze.

    Citizen: /news/2026/20261210/index.html; Seiko: /news/20261210.
    Zwraca [{url, date}] bez duplikatow, posortowane malejaco po dacie.
    """
    found = {}
    for href in re.findall(r'href="([^"]+)"', html):
        match = re.search(r"/news/(?:\d{4}/)?(\d{4})(\d{2})(\d{2})(?:[_/-]|$)", href)
        if not match:
            continue
        url = urljoin(base_url, unescape(href))
        found[url] = f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    items = [{"url": url, "date": d} for url, d in found.items()]
    items.sort(key=lambda item: item["date"], reverse=True)
    return items[:limit]


def parse_news_article(html: str, brand: str, url: str, date_str: str = None) -> dict:
    """Kandydat z komunikatu prasowego: tytul jako nazwa, data, zrodlo."""
    title = re.search(r'property="og:title"\s+content="([^"]+)"', html)
    if not title:
        title = re.search(r"<title>([^<]+)</title>", html, re.I)
    model = unescape(title.group(1)).strip() if title else None
    if model:
        model = re.sub(r"\s*\|.*$", "", model).strip()
    candidate = {"brand": brand, "model": model, "sourceUrl": url, "kind": "news"}
    if date_str:
        candidate["premiereDate"] = date_str
    candidate.update(parse_specs(strip_tags(html)))
    candidate["fieldsFound"] = sorted(
        k for k in ("model", "diameterMm", "thicknessMm", "lugToLugMm", "waterResistanceM")
        if candidate.get(k) not in (None, "")
    )
    return candidate


def _catalog_records(root: Path):
    """Rekordy kuratorowane + zaakceptowane importy (cala baza 6592)."""
    watches_path = root / "watches.json"
    if watches_path.exists():
        data = json.loads(watches_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            yield from (w for w in data if isinstance(w, dict))
    accepted_path = root / "data" / "generated-watch-catalog" / "accepted-imports.json"
    if accepted_path.exists():
        data = json.loads(accepted_path.read_text(encoding="utf-8"))
        records = data.get("records") if isinstance(data, dict) else data
        if isinstance(records, list):
            yield from (w for w in records if isinstance(w, dict))


def load_catalog_keys(root: Path = ROOT_DIR) -> set:
    keys = set()
    for watch in _catalog_records(root):
        brand = normalize(watch.get("brand"))
        if watch.get("model"):
            keys.add((brand, normalize(watch.get("model"))))
        if watch.get("ref"):
            keys.add((brand, normalize(watch.get("ref"))))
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


def fetch(url: str, timeout: int = 30, max_bytes: int = 2_000_000) -> str:
    request = Request(url, headers={"User-Agent": "DoborZegarka-premiere-scraper/0.2 (+manual-acceptance)"})
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        # Twardy limit rozmiaru: strona producenta nie moze zapchac CI.
        return response.read(max_bytes + 1)[:max_bytes].decode(charset, errors="replace")


def fetch_with_retries(url, timeout=30, max_bytes=2_000_000, retries=1, delay=2.0, sleep=time.sleep):
    """Ponawia tylko bledy przejsciowe (siec, 429, 5xx); 4xx od razu raportuje."""
    last_exc = None
    for attempt in range(retries + 1):
        try:
            return fetch(url, timeout=timeout, max_bytes=max_bytes)
        except HTTPError as exc:
            last_exc = exc
            if exc.code != 429 and exc.code < 500:
                raise
        except (URLError, TimeoutError, OSError) as exc:
            last_exc = exc
        if attempt < retries:
            sleep(delay * (attempt + 1))
    raise last_exc


def build_report(targets, candidates, errors, checked_at=None) -> dict:
    new = [c for c in candidates if not c.get("inCatalog")]
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "pilotBrands": [t["brand"] for t in targets],
        "summary": {
            "targets": len(targets),
            "candidates": len(candidates),
            "newCandidates": len(new),
            "alreadyInCatalog": len(candidates) - len(new),
            "errors": len(errors),
        },
        "candidates": candidates,
        "errors": errors,
        "note": "Kandydaci do recznej akceptacji Sebastiana; skrypt niczego nie wdraza ani nie commituje.",
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Kandydaci premier do akceptacji",
        "",
        f"Data sprawdzenia: {report['checkedAt']}",
        f"Marki pilota: {', '.join(report['pilotBrands'])}",
        "",
        f"- Celow: {summary['targets']}",
        f"- Kandydatow: {summary['candidates']} (nowych: {summary['newCandidates']}, "
        f"juz w katalogu: {summary['alreadyInCatalog']})",
        f"- Bledow pobrania: {summary['errors']}",
        "",
        "Nic nie zostalo wdrozene do katalogu. Decyzja nalezy do Sebastiana.",
        "",
        "## Kandydaci",
        "",
    ]
    if not report["candidates"]:
        lines.append("Brak kandydatow w tym przebiegu.")
    for c in report["candidates"]:
        status = "juz w katalogu" if c.get("inCatalog") else "NOWY kandydat"
        price = ""
        if c.get("price") is not None:
            price = f" — {c['price']:g} {c.get('currency') or ''}".rstrip()
            if c.get("vatStatus") == "included":
                price += " (z VAT)"
            elif c.get("vatStatus") == "excluded":
                price += " (bez VAT)"
        lines.append(f"- **{c.get('brand') or '?'} {c.get('model') or '(bez nazwy)'}**{price} [{status}]")
        lines.append(f"  - Zrodlo: {c.get('sourceUrl')}")
        if c.get("ref"):
            lines.append(f"  - Ref: {c['ref']}")
        if c.get("fieldsFound"):
            lines.append(f"  - Pola znalezione: {', '.join(c['fieldsFound'])}")
    if report["errors"]:
        lines += ["", "## Bledy pobrania", ""]
        for e in report["errors"]:
            lines.append(f"- {e['brand']}: {e['url']} — {e['error']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Pojedynczy URL producenta zamiast pilota 5 marek")
    parser.add_argument("--brand", help="Marka dla --url")
    parser.add_argument("--output", type=Path, help="Plik JSON z kandydatami (domyslnie stdout)")
    parser.add_argument("--report-md", type=Path, help="Plik Markdown z raportem kandydatow")
    parser.add_argument("--ci", action="store_true",
                        help="Tryb CI: limity, przerwy, raport; blad marki nie wywraca przebiegu")
    parser.add_argument("--strict", action="store_true",
                        help="Kod wyjscia 1 takze przy bledach pobrania")
    parser.add_argument("--max-requests", type=int, default=5,
                        help="Maks. liczba zapytan w przebiegu (domyslnie 5 = pilot)")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout zapytania w sekundach")
    parser.add_argument("--delay", type=float, default=2.0,
                        help="Przerwa miedzy zapytaniami w sekundach")
    parser.add_argument("--retries", type=int, default=1,
                        help="Ponowienia dla bledow przejsciowych (429/5xx/siec)")
    parser.add_argument("--max-bytes", type=int, default=2_000_000,
                        help="Maks. rozmiar pobieranej strony w bajtach")
    args = parser.parse_args(argv)

    targets = (
        [{"brand": args.brand or "", "url": args.url}]
        if args.url
        else PILOT_TARGETS + NEXT_TARGETS
    )
    # Limit zapytan jest twardy takze w CI: automatyzacja ma byc lekka
    # dla producentow i przewidywalna kosztowo.
    targets = targets[: max(0, args.max_requests)]
    candidates, errors = [], []
    for index, target in enumerate(targets):
        if index and args.delay > 0:
            time.sleep(args.delay)
        try:
            html = fetch_with_retries(
                target["url"], timeout=args.timeout, max_bytes=args.max_bytes,
                retries=max(0, args.retries), delay=max(0.0, args.delay),
            )
        except Exception as exc:  # siec/blokada producenta: raport, nie zgadywanie
            errors.append({"brand": target["brand"], "url": target["url"], "error": str(exc)})
            continue
        candidates.append(parse_product_page(html, target["brand"], target["url"]))
    # Pilot Seiko/Citizen: listing news + najnowsze artykuly, w ramach
    # tego samego twardego limitu zapytan.
    requests_used = len(targets)
    for target in ([] if args.url else NEWS_TARGETS):
        if requests_used >= max(0, args.max_requests):
            break
        requests_used += 1
        if args.delay > 0:
            time.sleep(args.delay)
        try:
            listing = fetch_with_retries(
                target["url"], timeout=args.timeout, max_bytes=args.max_bytes,
                retries=max(0, args.retries), delay=max(0.0, args.delay),
            )
        except Exception as exc:
            errors.append({"brand": target["brand"], "url": target["url"], "error": str(exc)})
            continue
        articles = parse_news_listing(listing, target["url"], limit=3)
        if not articles:
            errors.append({"brand": target["brand"], "url": target["url"],
                           "error": "brak linkow news z data (strona ladowana JS?)"})
        for article in articles:
            if requests_used >= max(0, args.max_requests):
                break
            requests_used += 1
            if args.delay > 0:
                time.sleep(args.delay)
            try:
                html = fetch_with_retries(
                    article["url"], timeout=args.timeout, max_bytes=args.max_bytes,
                    retries=max(0, args.retries), delay=max(0.0, args.delay),
                )
            except Exception as exc:
                errors.append({"brand": target["brand"], "url": article["url"], "error": str(exc)})
                continue
            candidates.append(parse_news_article(html, target["brand"], article["url"], article["date"]))
    mark_duplicates(candidates, load_catalog_keys())
    report = build_report(targets, candidates, errors)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano {len(candidates)} kandydatow, bledow: {len(errors)} -> {args.output}")
    else:
        print(payload)
    if args.report_md:
        args.report_md.parent.mkdir(parents=True, exist_ok=True)
        args.report_md.write_text(render_markdown(report), encoding="utf-8")
        print(f"Raport Markdown -> {args.report_md}")
    if args.strict and errors:
        return 1
    if args.ci:
        # Raport powstal; bledy pojedynczych marek sa w raporcie,
        # a nie powodem czerwonego workflow co tydzien.
        return 0
    return 0 if candidates else 1


if __name__ == "__main__":
    sys.exit(main())
