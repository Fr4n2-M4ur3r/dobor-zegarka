#!/usr/bin/env python3
"""Automatyzacja najnizszej ceny nowego: kandydaci do akceptacji.

Skrypt okresowo (GitHub Actions) bierze kolejna paczke modeli, ktorych
jeszcze nie ma w `data/lowest-new.json`, szuka ich ofert w polskich
sklepach znanych z pilota najnizszej ceny i weryfikuje kazda oferte
na stronie sklepu: cena wylacznie z JSON-LD `Product.offers.price`
(Offer.price) przy zgodnym SKU/MPN albo referencji w nazwie produktu.
Oferty niedostepne (OutOfStock/SoldOut) sa odrzucane, BackOrder
i PreOrder zostaja, tak jak w pilocie.

Wynik to artefakt z kandydatami do recznej akceptacji Sebastiana
(wpis gotowy do dopisania do `data/lowest-new.json`).
Skrypt niczego nie commituje, nie pushuje ani nie wdraza do katalogu,
dzieki czemu zbieranie cen nie zuzywa limitu Muse.

Uzycie:
    python3 scripts/find_lowest_new.py --ci --max-requests 30 \
        --output lowest-new-candidates/kandydaci.json \
        --report-md lowest-new-candidates/kandydaci.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from datetime import date
from html import unescape
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_promotions import load_known_offer_prices, load_rates, to_pln  # noqa: E402
from scrape_premieres import fetch_with_retries, normalize  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent

# Budzet zapytan na model: 2 wyszukiwania w sklepach + weryfikacje
# stron ofert z pozostalego budzetu przebiegu. Przy limicie 30 zapytan
# paczka ma 10 modeli.
REQUESTS_PER_MODEL = 3
MAX_OFFERS_PER_MODEL = 2
SHOPS_PER_MODEL = 2

# Wyszukiwarki sklepow z pilota najnizszej ceny (adresy sprawdzone
# 2027-01-01). Para sklepow rotuje co paczke, wiec kolejne przebiegi
# pytaja inne sklepy; kandydaci z roznych przebiegow lacza sie przy
# akceptacji. Sklep bez szablonu nie jest pytany, dopoki szablon
# nie dojdzie z testem.
SHOP_SEARCH = [
    {"domain": "westwatches.pl", "shop": "Westwatches.pl",
     "url": "https://westwatches.pl/pl/jolisearch?controller=search&s={ref}"},
    {"domain": "zegarki.pl", "shop": "Zegarki.pl",
     "url": "https://www.zegarki.pl/search?q={ref}"},
    {"domain": "tayma.pl", "shop": "Tayma.pl",
     "url": "https://tayma.pl/pl/search.html?text={ref}"},
    {"domain": "crazytime.pl", "shop": "CrazyTime.pl",
     "url": "https://www.crazytime.pl/search.php?text={ref}"},
    {"domain": "zegarownia.pl", "shop": "Zegarownia.pl",
     "url": "https://zegarownia.pl/catalogsearch/result/?q={ref}"},
    {"domain": "zegarmistrz.com", "shop": "Zegarmistrz.com",
     "url": "https://www.zegarmistrz.com/pl/s?search={ref}"},
]

UNAVAILABLE = {"outofstock", "soldout", "discontinued"}


def _load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_catalog(root: Path = ROOT_DIR) -> list:
    """Wygenerowany katalog (autorytatywny, paczki watches-*.json)."""
    catalog = []
    pack_dir = root / "data" / "generated-watch-catalog"
    for pack in sorted(pack_dir.glob("watches-*.json")):
        records = _load_json(pack, [])
        if isinstance(records, list):
            catalog.extend(r for r in records if isinstance(r, dict) and r.get("id"))
    return catalog


def load_shops(root: Path = ROOT_DIR) -> list:
    """Sklepy z pilota najnizszej ceny: domena -> nazwa, wg liczby ofert."""
    lowest = _load_json(root / "data" / "lowest-new.json", {})
    counts = Counter()
    names = {}
    for entry in lowest.get("entries") or []:
        for offer in entry.get("offers") or []:
            domain = urlparse(offer.get("url") or "").netloc.lower().removeprefix("www.")
            if domain and offer.get("shop"):
                counts[domain] += 1
                names.setdefault(domain, offer["shop"])
    return [
        {"domain": domain, "shop": names[domain], "offers": counts[domain]}
        for domain, _ in counts.most_common()
    ]


def load_targets(root: Path = ROOT_DIR, catalog=None) -> list:
    """Modele jeszcze niesprawdzone w lowest-new, w kolejnosci priorytetu.

    Pomija modele juz sprawdzone (wpis w lowest-new, takze bez ofert),
    vintage, tylko uzywane i bez referencji. Najpierw kuratorowane
    (watches.json), potem tansze wedlug znanej ceny katalogowej -
    takie najczesciej maja oferte w polskich sklepach.
    """
    catalog = catalog if catalog is not None else load_catalog(root)
    lowest = _load_json(root / "data" / "lowest-new.json", {})
    checked = {e.get("watchId") for e in lowest.get("entries") or []}
    curated = {
        w.get("id") for w in _load_json(root / "watches.json", [])
        if isinstance(w, dict)
    }
    targets = []
    for watch in catalog:
        if watch["id"] in checked or watch.get("isVintage"):
            continue
        if watch.get("category") == "vintage":
            continue
        if "nowy" not in (watch.get("condition") or []):
            continue
        if not watch.get("ref"):
            continue
        targets.append({
            "watchId": watch["id"],
            "brand": watch.get("brand"),
            "model": watch.get("model"),
            "ref": watch["ref"],
            "curated": watch["id"] in curated,
            "pricePln": watch.get("pricePln"),
        })
    targets.sort(key=lambda t: (
        not t["curated"],
        t["pricePln"] if isinstance(t["pricePln"], (int, float)) else float("inf"),
        (t["brand"] or "").lower(),
        (t["model"] or "").lower(),
    ))
    return targets


def pick_batch(targets: list, max_requests: int, today=None, chunk=None) -> list:
    """Paczka modeli mieszczaca sie w budzecie zapytan, rotowana co 3 dni.

    Rotacja sprawia, ze niesprawdzone jeszcze modele nie blokuja poczatku
    kolejki, jesli kandydaci nie zostana od razu dopisani do bazy.
    """
    size = max(1, max_requests // REQUESTS_PER_MODEL)
    chunks = [targets[i:i + size] for i in range(0, len(targets), size)]
    if not chunks:
        return [], 0
    if chunk is None:
        chunk = ((today or date.today()).toordinal() // 3) % len(chunks)
    return chunks[chunk % len(chunks)], chunk


def shop_pair(chunk: int) -> list:
    """Para sklepow na paczke; rotuje, zeby pytac rozne sklepy."""
    pairs = [SHOP_SEARCH[i:i + SHOPS_PER_MODEL]
             for i in range(0, len(SHOP_SEARCH), SHOPS_PER_MODEL)]
    return pairs[chunk % len(pairs)]


def parse_shop_search_links(html: str, shop: dict, ref: str) -> list:
    """Linki produktow z wynikow wyszukiwarki sklepu.

    Zostaja adresy tego sklepu, ktorych URL albo tekst linku zawiera
    znormalizowana referencje; odpadaja strony wyszukiwania, kategorii
    i pliki graficzne. Maks. jeden link na sklep.
    """
    ref_norm = normalize(ref)
    for href, text in re.findall(
        r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I
    ):
        url = unescape(href)
        if url.startswith("/"):
            url = f"https://{shop['domain']}{url}"
        domain = urlparse(url).netloc.lower().removeprefix("www.")
        if domain != shop["domain"]:
            continue
        if any(x in url.lower() for x in (
            "search", "szukaj", "catalogsearch", ".jpg", ".webp", ".png",
        )):
            continue
        anchor = unescape(re.sub(r"<[^>]+>", " ", text))
        if ref_norm in normalize(url) or ref_norm in normalize(anchor):
            return [{"shop": shop["shop"], "url": url}]
    return []


def _json_ld_products(html: str):
    for match in re.finditer(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        html, re.S | re.I,
    ):
        try:
            data = json.loads(match.group(1).strip())
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "Product":
                yield item
            for value in item.values():
                if isinstance(value, (dict, list)):
                    stack.extend(value if isinstance(value, list) else [value])


def parse_offer_page(html: str, ref: str, rates) -> dict:
    """Weryfikacja oferty: JSON-LD Offer.price + zgodne SKU/referencja.

    Zwraca dict z cena albo z powodem odrzucenia (`reason`).
    Bez ceny z tekstu strony i bez zgadywania: brak JSON-LD,
    niezgodne SKU, oferta niedostepna albo waluta bez kursu NBP
    oznaczaja odrzucenie do sekcji niezweryfikowanych.
    """
    ref_norm = normalize(ref)
    saw_product = False
    for product in _json_ld_products(html):
        saw_product = True
        sku = product.get("sku") or product.get("mpn")
        name = unescape(str(product.get("name") or ""))
        if normalize(sku) != ref_norm and ref_norm not in normalize(name):
            continue
        offers = product.get("offers") or {}
        if isinstance(offers, list):
            offers = offers[0] if offers else {}
        if not isinstance(offers, dict):
            continue
        availability = str(offers.get("availability") or "").rsplit("/", 1)[-1]
        if normalize(availability) in UNAVAILABLE:
            return {"reason": "oferta niedostepna (JSON-LD availability)"}
        price = offers.get("price")
        try:
            price = float(str(price).replace(",", ".")) if price not in (None, "") else None
        except ValueError:
            price = None
        currency = (offers.get("priceCurrency") or "PLN").upper()
        price_pln = to_pln(price, currency, rates)
        if price_pln is None:
            return {"reason": "brak Offer.price albo waluty bez kursu NBP"}
        return {
            "pricePln": price_pln,
            "currency": currency,
            "sku": sku,
            "title": name or None,
            "availability": availability or None,
            "priceSource": "JSON-LD Offer.price",
        }
    if saw_product:
        return {"reason": "SKU/nazwa w JSON-LD niezgodne z referencja"}
    return {"reason": "brak Product w JSON-LD na stronie sklepu"}


def build_candidates(fresh_offers: list, known_prices: dict, checked_at: str) -> list:
    """Swieze oferty -> kandydaci pogrupowani po modelu, z deduplikacja.

    Oferta juz znana w bazie (lowest-new / migawki retail-dealer)
    w tej samej lub nizszej cenie nie jest nowym kandydatem;
    spadek ceny ponizej znanej jest.
    """
    by_watch = {}
    for offer in fresh_offers:
        by_watch.setdefault(offer["watchId"], []).append(offer)
    candidates = []
    for watch_id, offers in by_watch.items():
        unique = {}
        for offer in offers:
            current = unique.get(offer["url"])
            if current is None or offer["pricePln"] < current["pricePln"]:
                unique[offer["url"]] = offer
        new_offers = []
        for offer in unique.values():
            known = known_prices.get((watch_id, offer["url"]))
            if known is not None and offer["pricePln"] >= known:
                continue
            new_offers.append({**offer, "knownPricePln": known})
        if not new_offers:
            continue
        new_offers.sort(key=lambda o: o["pricePln"])
        first = new_offers[0]
        candidates.append({
            "watchId": watch_id,
            "brand": first.get("brand"),
            "model": first.get("model"),
            "ref": first.get("ref"),
            "checkedAt": checked_at,
            # Wpis w formacie data/lowest-new.json, gotowy do dopisania
            # po akceptacji Sebastiana.
            "entry": {
                "watchId": watch_id,
                "ref": first.get("ref"),
                "checkedAt": checked_at,
                "offers": [
                    {
                        "availability": o.get("availability"),
                        "pricePln": o["pricePln"],
                        "shop": o["shop"],
                        "title": o.get("title"),
                        "url": o["url"],
                    }
                    for o in new_offers
                ],
            },
            "lowest": {
                "shop": first["shop"],
                "pricePln": first["pricePln"],
                "url": first["url"],
            },
            "offers": new_offers,
        })
    candidates.sort(key=lambda c: c["lowest"]["pricePln"])
    return candidates


def build_report(batch, candidates, checked_models, errors, unverified,
                 requests_used, checked_at=None) -> dict:
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "summary": {
            "modelsChecked": len(batch),
            "requestsUsed": requests_used,
            "candidates": len(candidates),
            "modelsWithOffer": sum(1 for m in checked_models if m["status"] == "found"),
            "modelsWithoutOffer": sum(1 for m in checked_models if m["status"] != "found"),
            "unverified": len(unverified),
            "errors": len(errors),
        },
        "candidates": candidates,
        "checkedModels": checked_models,
        "unverified": unverified,
        "errors": errors,
        "note": (
            "Kandydaci najnizszej ceny nowego do recznej akceptacji Sebastiana; "
            "skrypt niczego nie wdraza ani nie commituje. Modele bez oferty "
            "mozna dopisac do data/lowest-new.json jako sprawdzone (offers: []), "
            "zeby kolejka szla dalej."
        ),
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Kandydaci najnizszej ceny nowego do akceptacji",
        "",
        f"Data sprawdzenia: {report['checkedAt']}",
        "",
        f"- Sprawdzonych modeli: {summary['modelsChecked']} "
        f"(zapytan: {summary['requestsUsed']})",
        f"- Modeli z oferta: {summary['modelsWithOffer']}, "
        f"bez oferty: {summary['modelsWithoutOffer']}",
        f"- Nowych kandydatow: {summary['candidates']}",
        f"- Niezweryfikowanych ofert: {summary['unverified']}",
        f"- Bledow pobrania: {summary['errors']}",
        "",
        "Nic nie zostalo wdrozene do katalogu. Decyzja nalezy do Sebastiana.",
        "",
        "## Kandydaci",
        "",
    ]
    if not report["candidates"]:
        lines.append("Brak nowych kandydatow w tym przebiegu.")
    for c in report["candidates"]:
        lowest = c["lowest"]
        lines.append(
            f"- **{c.get('brand') or ''} {c.get('model') or c['watchId']}** "
            f"({c.get('ref') or 'bez ref'}): najnizsza {lowest['pricePln']:g} zl "
            f"w {lowest['shop']}"
        )
        for offer in c["offers"]:
            lines.append(
                f"  - {offer['pricePln']:g} zl, {offer['shop']}: {offer['url']}"
            )
    without = [m for m in report["checkedModels"] if m["status"] != "found"]
    if without:
        lines += ["", "## Sprawdzone bez oferty", ""]
        for m in without:
            lines.append(
                f"- {m.get('brand') or ''} {m.get('model') or m['watchId']} "
                f"({m.get('ref') or 'bez ref'}): {m['status']}"
            )
    if report["unverified"]:
        lines += ["", "## Niezweryfikowane", ""]
        for u in report["unverified"]:
            lines.append(f"- {u['watchId']} ({u.get('ref') or 'bez ref'}): {u['url']} — {u['reason']}")
    if report["errors"]:
        lines += ["", "## Bledy pobrania", ""]
        for e in report["errors"]:
            lines.append(f"- {e['shop']}: {e['url']} — {e['error']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Plik JSON (domyslnie stdout)")
    parser.add_argument("--report-md", type=Path, help="Plik Markdown z raportem")
    parser.add_argument("--ci", action="store_true",
                        help="Tryb CI: blad sklepu nie wywraca przebiegu")
    parser.add_argument("--strict", action="store_true",
                        help="Kod wyjscia 1 takze przy bledach pobrania")
    parser.add_argument("--max-requests", type=int, default=30,
                        help="Maks. liczba zapytan w przebiegu (domyslnie 30)")
    parser.add_argument("--chunk", type=int, default=None,
                        help="Numer paczki rotacji (domyslnie z daty)")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--max-bytes", type=int, default=2_000_000)
    args = parser.parse_args(argv)

    rates = load_rates()
    batch, chunk = pick_batch(
        load_targets(), max(1, args.max_requests), chunk=args.chunk
    )
    shops = shop_pair(chunk)
    today = date.today().isoformat()
    fresh_offers, errors, unverified = [], [], []
    requests_used = 0

    def fetch(url):
        nonlocal requests_used
        if requests_used and args.delay > 0:
            time.sleep(args.delay)
        requests_used += 1
        return fetch_with_retries(
            url, timeout=args.timeout, max_bytes=args.max_bytes,
            retries=max(0, args.retries), delay=max(0.0, args.delay),
        )

    # Faza 1: wyszukiwanie w parze sklepow dla kazdego modelu paczki.
    links_by_watch = {}
    search_failed = set()
    for target in batch:
        links = []
        for shop in shops:
            if requests_used >= args.max_requests:
                break
            search_url = shop["url"].format(ref=quote(target["ref"]))
            try:
                html = fetch(search_url)
            except HTTPError as exc:
                if exc.code == 404:
                    # Shoper (Tayma, CrazyTime): brak wynikow = 404,
                    # to nie blad, tylko brak oferty w tym sklepie.
                    continue
                errors.append({"shop": shop["shop"], "url": search_url,
                               "error": str(exc)})
                search_failed.add(target["watchId"])
                continue
            except Exception as exc:  # blokada sklepu: raport, nie zgadywanie
                errors.append({"shop": shop["shop"], "url": search_url,
                               "error": str(exc)})
                search_failed.add(target["watchId"])
                continue
            links.extend(parse_shop_search_links(html, shop, target["ref"]))
        links_by_watch[target["watchId"]] = links[:MAX_OFFERS_PER_MODEL]

    # Faza 2: weryfikacja stron ofert z pozostalego budzetu zapytan.
    # Najpierw pierwsza oferta kazdego modelu, potem drugie oferty,
    # zeby jak najwiecej modeli mialo zweryfikowana cene.
    verified = set()
    queue = [
        (target, link)
        for rank in range(MAX_OFFERS_PER_MODEL)
        for target in batch
        for link in links_by_watch[target["watchId"]][rank:rank + 1]
    ]
    for target, link in queue:
        if requests_used >= args.max_requests:
            break
        try:
            page = fetch(link["url"])
        except Exception as exc:
            errors.append({"shop": link["shop"], "url": link["url"],
                           "error": str(exc)})
            continue
        parsed = parse_offer_page(page, target["ref"], rates)
        if parsed.get("reason"):
            unverified.append({
                "watchId": target["watchId"], "ref": target["ref"],
                "url": link["url"], "reason": parsed["reason"],
            })
            continue
        verified.add(target["watchId"])
        fresh_offers.append({
            "watchId": target["watchId"],
            "brand": target.get("brand"),
            "model": target.get("model"),
            "ref": target["ref"],
            "shop": link["shop"],
            "url": link["url"],
            "pricePln": parsed["pricePln"],
            "currency": parsed["currency"],
            "sku": parsed.get("sku"),
            "title": parsed.get("title"),
            "availability": parsed.get("availability"),
            "priceSource": parsed["priceSource"],
            "checkedAt": today,
        })

    checked_models = []
    for target in batch:
        if target["watchId"] in verified:
            status = "found"
        elif links_by_watch[target["watchId"]]:
            status = "unverified_offer"
        elif target["watchId"] in search_failed:
            status = "search_error"
        else:
            status = "not_found"
        checked_models.append({**target, "status": status})

    candidates = build_candidates(
        fresh_offers, load_known_offer_prices(rates=rates), today
    )
    report = build_report(batch, candidates, checked_models, errors,
                          unverified, requests_used, today)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano raport najnizszej ceny -> {args.output}")
    else:
        print(payload)
    if args.report_md:
        args.report_md.parent.mkdir(parents=True, exist_ok=True)
        args.report_md.write_text(render_markdown(report), encoding="utf-8")
        print(f"Raport Markdown -> {args.report_md}")
    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
