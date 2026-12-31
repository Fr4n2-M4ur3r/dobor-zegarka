#!/usr/bin/env python3
"""Automatyzacja promocji: kandydaci z polskich sklepow do akceptacji.

Skrypt okresowo (GitHub Actions) sprawdza znane oferty nowych zegarkow
z pilota najnizszej ceny (`data/lowest-new.json`), pobiera strony sklepow
i wykrywa promocje wedlug tych samych regul co aplikacja (`promoInfo`
w app.js): tylko nowy egzemplarz, swieza migawka ze zrodlem i URL,
co najmniej 15% i 100 zl ponizej MSRP tej samej referencji albo
co najmniej 20% ponizej mediany co najmniej 3 pozostalych swiezych ofert.
Nigdy uzywany ani vintage.

Wynik to artefakt z kandydatami do recznej akceptacji Sebastiana.
Skrypt niczego nie commituje, nie pushuje ani nie wdraza do katalogu,
dzieki czemu zbieranie promocji nie zuzywa limitu Muse.

Uzycie:
    python3 scripts/find_promotions.py --ci --max-requests 30 \
        --output promotion-candidates/kandydaci.json \
        --report-md promotion-candidates/kandydaci.md
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from datetime import date
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scrape_premieres import (  # noqa: E402
    fetch_with_retries,
    normalize,
    parse_json_ld,
    parse_meta_price,
    strip_tags,
)

ROOT_DIR = Path(__file__).resolve().parent.parent

# Te same progi co PROMO_* w app.js.
PROMO_MIN_DISCOUNT_PCT = 15
PROMO_MIN_DISCOUNT_PLN = 100
PROMO_MEDIAN_MIN_DISCOUNT_PCT = 20
PROMO_MEDIAN_MIN_OTHER_OFFERS = 3

UNAVAILABLE_RE = re.compile(
    r"outofstock|soldout|niedostepny|brak w magazynie|produkt niedostepny",
    re.I,
)


def _load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_rates(root: Path = ROOT_DIR) -> dict:
    data = _load_json(root / "data" / "rates.json", {})
    rates = {"PLN": 1.0}
    for currency, rate in (data.get("rates") or {}).items():
        if isinstance(rate, (int, float)) and rate > 0:
            rates[currency] = float(rate)
    return rates


def to_pln(amount, currency, rates):
    if not isinstance(amount, (int, float)) or amount <= 0:
        return None
    rate = rates.get((currency or "PLN").upper())
    return round(amount * rate, 2) if rate else None


def load_catalog_index(root: Path = ROOT_DIR) -> dict:
    """id -> rekord (kuratorowane + zaakceptowane importy)."""
    index = {}
    watches = _load_json(root / "watches.json", [])
    if isinstance(watches, list):
        for watch in watches:
            if isinstance(watch, dict) and watch.get("id"):
                index[watch["id"]] = watch
    accepted = _load_json(
        root / "data" / "generated-watch-catalog" / "accepted-imports.json", {}
    )
    records = accepted.get("records") if isinstance(accepted, dict) else accepted
    if isinstance(records, list):
        for watch in records:
            if isinstance(watch, dict) and watch.get("id"):
                index.setdefault(watch["id"], watch)
    return index


def is_vintage(watch) -> bool:
    if not watch:
        return False
    return bool(watch.get("isVintage")) or watch.get("category") == "vintage"


def load_msrp_pln(root: Path = ROOT_DIR, rates=None) -> dict:
    """watchId -> najnizsze MSRP w PLN z migawek cen (jak promoInfo)."""
    rates = rates or load_rates(root)
    data = _load_json(root / "data" / "prices.json", {})
    msrp = {}
    for price in data.get("prices") or []:
        if price.get("priceType") != "msrp" or price.get("condition") == "uzywany":
            continue
        amount = to_pln(price.get("amount"), price.get("currency"), rates)
        watch_id = price.get("watchId")
        if amount and watch_id:
            msrp[watch_id] = min(amount, msrp.get(watch_id, amount))
    return msrp


def load_known_offer_prices(root: Path = ROOT_DIR, rates=None) -> dict:
    """(watchId, url) -> najnizsza znana cena PLN; deduplikacja wzgledem bazy."""
    rates = rates or load_rates(root)
    known = {}
    lowest = _load_json(root / "data" / "lowest-new.json", {})
    for entry in lowest.get("entries") or []:
        for offer in entry.get("offers") or []:
            price = offer.get("pricePln")
            if isinstance(price, (int, float)) and price > 0 and offer.get("url"):
                key = (entry.get("watchId"), offer["url"])
                known[key] = min(price, known.get(key, price))
    prices = _load_json(root / "data" / "prices.json", {})
    for price in prices.get("prices") or []:
        if price.get("priceType") not in ("retail", "dealer"):
            continue
        if price.get("condition") not in (None, "nowy"):
            continue
        amount = to_pln(price.get("amount"), price.get("currency"), rates)
        if amount and price.get("url"):
            key = (price.get("watchId"), price["url"])
            known[key] = min(amount, known.get(key, amount))
    return known


def load_targets(root: Path = ROOT_DIR, catalog=None) -> list:
    """Oferty pilota najnizszej ceny pogrupowane po modelu (bez vintage)."""
    catalog = catalog if catalog is not None else load_catalog_index(root)
    lowest = _load_json(root / "data" / "lowest-new.json", {})
    targets = []
    for entry in lowest.get("entries") or []:
        watch = catalog.get(entry.get("watchId")) or {}
        if is_vintage(watch) or not entry.get("offers"):
            continue
        targets.append({
            "watchId": entry.get("watchId"),
            "ref": entry.get("ref") or watch.get("ref"),
            "brand": watch.get("brand"),
            "model": watch.get("model"),
            "offers": [
                {
                    "shop": offer.get("shop"),
                    "url": offer.get("url"),
                    "knownPricePln": offer.get("pricePln"),
                }
                for offer in entry["offers"]
                if offer.get("url") and offer.get("shop")
            ],
        })
    return [t for t in targets if t["offers"]]


def chunk_targets(targets: list, max_requests: int) -> list:
    """Dzieli modele na paczki o lacznie <= max_requests ofertach.

    Caly model trafia do jednej paczki, zeby mediana pozostalych ofert
    liczyla sie na swiezych cenach z tego samego przebiegu.
    """
    chunks, current, count = [], [], 0
    for target in targets:
        size = len(target["offers"])
        if current and count + size > max_requests:
            chunks.append(current)
            current, count = [], 0
        current.append(target)
        count += size
    if current:
        chunks.append(current)
    return chunks


def pick_chunk(targets: list, max_requests: int, today=None, chunk=None) -> list:
    chunks = chunk_targets(targets, max_requests)
    if not chunks:
        return []
    if chunk is None:
        # Rotacja co 3 dni: przebiegi pon./czw. ida po kolejnych paczkach
        # i po kilku przebiegach obejmuja wszystkie znane oferty.
        chunk = ((today or date.today()).toordinal() // 3) % len(chunks)
    return chunks[chunk % len(chunks)]


def parse_offer_page(html: str, rates) -> dict:
    """Cena PLN ze strony sklepu: JSON-LD, meta og/product, potem tekst zl."""
    parsed = {}
    for candidate in (parse_json_ld(html), parse_meta_price(html)):
        for key, value in candidate.items():
            if value not in (None, "") and parsed.get(key) in (None, ""):
                parsed[key] = value
    if parsed.get("price") is None:
        meta = re.search(
            r'(?:property|name)="(?:product:price:amount|price)"\s+content="([\d.,]+)"',
            html,
        )
        if meta:
            parsed["price"] = float(meta.group(1).replace(",", "."))
            parsed.setdefault("currency", "PLN")
    if parsed.get("price") is None:
        text = strip_tags(html)
        amounts = re.findall(r"([\d][\d\s\xa0.,]*)\s?zl\b", text.replace("zł", "zl"))
        values = []
        for raw in amounts:
            raw = raw.replace("\xa0", "").replace(" ", "")
            if "," in raw and "." in raw:
                raw = raw.replace(".", "").replace(",", ".")
            elif "," in raw:
                raw = raw.replace(",", ".")
            try:
                value = float(raw)
            except ValueError:
                continue
            if value >= 10:  # odrzuca raty i drobne kwoty w stopce
                values.append(value)
        if values:
            parsed["price"] = min(values)
            parsed["currency"] = "PLN"
            parsed["priceSource"] = "tekst strony"
    availability = str(parsed.get("availability") or "")
    text = strip_tags(html)
    unavailable = bool(UNAVAILABLE_RE.search(normalize(availability))) or bool(
        UNAVAILABLE_RE.search(text.lower().replace("ę", "e"))
    )
    return {
        "pricePln": to_pln(parsed.get("price"), parsed.get("currency") or "PLN", rates),
        "currency": parsed.get("currency") or "PLN",
        "sku": parsed.get("ref"),
        "title": unescape(parsed["model"]) if parsed.get("model") else None,
        "priceSource": parsed.get("priceSource") or "dane strukturalne strony",
        "available": not unavailable,
        "pageTextNormalized": normalize(text),
    }


def evaluate_promotions(fresh_offers: list, msrp_pln: dict, known_prices: dict) -> list:
    """Swieze oferty -> kandydaci promocji wedlug regul promoInfo z app.js."""
    by_watch = {}
    for offer in fresh_offers:
        by_watch.setdefault(offer["watchId"], []).append(offer)
    candidates = []
    for watch_id, offers in by_watch.items():
        # Deduplikacja w przebiegu: ten sam URL raz, najnizsza cena.
        unique = {}
        for offer in offers:
            current = unique.get(offer["url"])
            if current is None or offer["pricePln"] < current["pricePln"]:
                unique[offer["url"]] = offer
        offers = list(unique.values())
        for index, offer in enumerate(offers):
            bases = []
            msrp = msrp_pln.get(watch_id)
            if msrp:
                discount = msrp - offer["pricePln"]
                pct = discount / msrp * 100
                if pct >= PROMO_MIN_DISCOUNT_PCT and discount >= PROMO_MIN_DISCOUNT_PLN:
                    bases.append(("msrp", msrp, pct, discount))
            others = [o["pricePln"] for i, o in enumerate(offers) if i != index]
            if len(others) >= PROMO_MEDIAN_MIN_OTHER_OFFERS:
                median = statistics.median(others)
                discount = median - offer["pricePln"]
                pct = discount / median * 100 if median else 0
                if pct >= PROMO_MEDIAN_MIN_DISCOUNT_PCT:
                    bases.append(("median", median, pct, discount))
            if not bases:
                continue
            basis, reference, pct, discount = max(bases, key=lambda b: b[2])
            known = known_prices.get((watch_id, offer["url"]))
            candidate = {
                **{k: offer.get(k) for k in (
                    "watchId", "brand", "model", "ref", "shop", "url",
                    "pricePln", "checkedAt", "priceSource",
                )},
                "basis": basis,
                "referencePln": round(reference, 2),
                "discountPct": round(pct),
                "discountPln": round(discount, 2),
                "knownPricePln": known,
                # Juz znana w bazie w tej samej lub nizszej cenie = nie nowy kandydat.
                "alreadyKnown": known is not None and offer["pricePln"] >= known,
            }
            candidates.append(candidate)
    candidates.sort(key=lambda c: -c["discountPct"])
    return candidates


def build_report(checked, fresh_offers, candidates, errors, unverified,
                 checked_at=None) -> dict:
    new = [c for c in candidates if not c["alreadyKnown"]]
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "summary": {
            "targetsChecked": checked,
            "freshOffers": len(fresh_offers),
            "promotionCandidates": len(new),
            "alreadyKnown": len(candidates) - len(new),
            "unverified": len(unverified),
            "errors": len(errors),
        },
        "candidates": new,
        "alreadyKnownCandidates": [c for c in candidates if c["alreadyKnown"]],
        "unverified": unverified,
        "errors": errors,
        "note": (
            "Kandydaci promocji do recznej akceptacji Sebastiana; "
            "skrypt niczego nie wdraza ani nie commituje."
        ),
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Kandydaci promocji do akceptacji",
        "",
        f"Data sprawdzenia: {report['checkedAt']}",
        "",
        f"- Sprawdzonych ofert: {summary['targetsChecked']}",
        f"- Swiezych ofert z cena: {summary['freshOffers']}",
        f"- Nowych kandydatow promocji: {summary['promotionCandidates']} "
        f"(juz znanych w bazie: {summary['alreadyKnown']})",
        f"- Niezweryfikowanych (brak referencji na stronie): {summary['unverified']}",
        f"- Bledow pobrania: {summary['errors']}",
        "",
        "Nic nie zostalo wdrozene do katalogu. Decyzja nalezy do Sebastiana.",
        "",
        "## Kandydaci",
        "",
    ]
    if not report["candidates"]:
        lines.append("Brak nowych kandydatow promocji w tym przebiegu.")
    for c in report["candidates"]:
        basis = "MSRP" if c["basis"] == "msrp" else "mediany ofert"
        lines.append(
            f"- **{c.get('brand') or ''} {c.get('model') or c['watchId']}** "
            f"({c.get('ref') or 'bez ref'}): {c['pricePln']:g} zl w {c['shop']}, "
            f"promocja -{c['discountPct']}% wzgledem {basis} "
            f"({c['referencePln']:g} zl)"
        )
        lines.append(f"  - Zrodlo: {c['url']}")
        if c.get("knownPricePln") is not None:
            lines.append(f"  - Znana wczesniej cena tej oferty: {c['knownPricePln']:g} zl")
    if report["errors"]:
        lines += ["", "## Bledy pobrania", ""]
        for e in report["errors"]:
            lines.append(f"- {e['shop']}: {e['url']} — {e['error']}")
    if report["unverified"]:
        lines += ["", "## Niezweryfikowane", ""]
        for u in report["unverified"]:
            lines.append(f"- {u['watchId']} ({u.get('ref') or 'bez ref'}): {u['url']} — {u['reason']}")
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
    targets = pick_chunk(load_targets(), max(1, args.max_requests), chunk=args.chunk)
    today = date.today().isoformat()
    fresh_offers, errors, unverified = [], [], []
    checked = 0
    for target in targets:
        for offer in target["offers"]:
            if checked >= args.max_requests:
                break
            if checked and args.delay > 0:
                time.sleep(args.delay)
            checked += 1
            try:
                html = fetch_with_retries(
                    offer["url"], timeout=args.timeout, max_bytes=args.max_bytes,
                    retries=max(0, args.retries), delay=max(0.0, args.delay),
                )
            except Exception as exc:  # blokada sklepu: raport, nie zgadywanie
                errors.append({"shop": offer["shop"], "url": offer["url"], "error": str(exc)})
                continue
            parsed = parse_offer_page(html, rates)
            ref = target.get("ref")
            # Tozsamosc oferty: referencja musi wystapic na stronie (albo w SKU).
            if ref and normalize(ref) not in parsed["pageTextNormalized"] \
                    and normalize(ref) != normalize(parsed.get("sku")):
                unverified.append({
                    "watchId": target["watchId"], "ref": ref, "url": offer["url"],
                    "reason": "referencja nie wystepuje na stronie sklepu",
                })
                continue
            if not parsed["available"] or parsed["pricePln"] is None:
                unverified.append({
                    "watchId": target["watchId"], "ref": ref, "url": offer["url"],
                    "reason": "oferta niedostepna" if not parsed["available"]
                    else "nie znaleziono ceny na stronie",
                })
                continue
            fresh_offers.append({
                "watchId": target["watchId"],
                "brand": target.get("brand"),
                "model": target.get("model"),
                "ref": ref,
                "shop": offer["shop"],
                "url": offer["url"],
                "pricePln": parsed["pricePln"],
                "checkedAt": today,
                "priceSource": parsed["priceSource"],
            })
    candidates = evaluate_promotions(fresh_offers, load_msrp_pln(rates=rates),
                                     load_known_offer_prices(rates=rates))
    report = build_report(checked, fresh_offers, candidates, errors, unverified, today)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano raport promocji -> {args.output}")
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
