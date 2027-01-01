#!/usr/bin/env python3
"""Automatyzacja median cen uzywanych: kandydaci do akceptacji.

Skrypt okresowo (GitHub Actions) bierze kolejna paczke modeli, ktorych
jeszcze nie ma w `data/used-medians.json`, i szuka ofert uzywanych
dokladnej referencji: Chrono24 i eBay (Kup Teraz, jak w pilocie
z 2026-12-30) oraz OLX (filtr stanu "uzywane"). Mediana tylko przy
co najmniej 5 ofertach, z data, liczba ofert i zrodlami; waluty
przeliczane kursami NBP z `data/rates.json`, waluta bez kursu
odrzucana. Bez czesci, uszkodzonych i samych paskow/tarcz.

Wynik to artefakt z kandydatami do recznej akceptacji Sebastiana
(wpis w formacie `data/used-medians.json`, gotowy do dopisania).
Skrypt niczego nie commituje, nie pushuje ani nie wdraza do katalogu,
dzieki czemu zbieranie cen nie zuzywa limitu Muse.

Uwaga: Chrono24 i eBay blokuja zapytania skryptu (HTTP 403, proba
2027-01-01). Model, dla ktorego wszystkie zrodla padly, NIE dostaje
wpisu "brak ofert" - trafia do raportu jako blad, zeby kolejka
nie oznaczala niesprawdzonych modeli jako sprawdzone.

Uzycie:
    python3 scripts/find_used_medians.py --ci --max-requests 30 \
        --output used-median-candidates/kandydaci.json \
        --report-md used-median-candidates/kandydaci.md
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
from urllib.parse import quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_lowest_new import load_catalog  # noqa: E402
from find_promotions import load_rates, to_pln  # noqa: E402
from scrape_premieres import fetch_with_retries, normalize  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent

MIN_OFFERS_FOR_MEDIAN = 5
# Jedno zapytanie na zrodlo na model; przy limicie 30 zapytan
# paczka ma 10 modeli.
SOURCES = [
    {"source": "Chrono24",
     "url": "https://www.chrono24.com/search/index.htm?query={ref}&usedOrNew=used"},
    {"source": "eBay",
     "url": "https://www.ebay.com/sch/i.html?_nkw={ref}&LH_BIN=1&LH_ItemCondition=3000"},
    {"source": "OLX",
     "url": "https://www.olx.pl/oferty/q-{ref}/?search%5Bfilter_enum_state%5D%5B0%5D=used"},
]
REQUESTS_PER_MODEL = len(SOURCES)

# Oferty czesci/uszkodzonych odpadaja, jak w pilocie.
EXCLUDE_RE = re.compile(
    r"na czesci|czesci zamienne|uszkodzony|uszkodzona|nie dziala|"
    r"sam pasek|pasek tylko|tarcza tylko|sama tarcza|koperta tylko|"
    r"sama koperta|bez mechanizmu|samo pudelko|box only|for parts|"
    r"damaged|not working|strap only|dial only|case only|parts only|"
    r"\bmod\b|modyfikacj",
    re.I,
)
CURRENCY_SYMBOLS = {"zł": "PLN", "zl": "PLN", "€": "EUR", "$": "USD",
                    "£": "GBP", "CHF": "CHF"}
_AMOUNT = r"[0-9]{1,3}(?:[ .][0-9]{3})*(?:[.,][0-9]{1,2})?|[0-9]+(?:[.,][0-9]{1,2})?"
PRICE_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:(CHF|EUR|USD|GBP|PLN|\$|€|£)\s*(" + _AMOUNT + r")"
    r"|(" + _AMOUNT + r")\s*(zł|zl|€|\$|£|CHF|EUR|USD|GBP|PLN))"
    r"(?![A-Za-z0-9])",
    re.I,
)


def _load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_known(root: Path = ROOT_DIR):
    """(sprawdzone watchId, znane URL ofert) z data/used-medians.json."""
    data = _load_json(root / "data" / "used-medians.json", {})
    checked, urls = set(), set()
    for entry in data.get("medians") or []:
        if entry.get("watchId"):
            checked.add(entry["watchId"])
        for offer in entry.get("offers") or []:
            if offer.get("url"):
                urls.add(canonical_url(offer["url"]))
    return checked, urls


def canonical_url(url: str) -> str:
    parsed = urlparse(url or "")
    return f"{parsed.netloc.lower()}{parsed.path}".rstrip("/")


def load_targets(root: Path = ROOT_DIR, catalog=None) -> list:
    """Modele jeszcze niesprawdzone w used-medians, w kolejnosci priorytetu.

    Pomija modele juz sprawdzone (wpis w used-medians, takze bez
    ofert), bez referencji i bez stanu uzywanego. Najpierw
    kuratorowane (watches.json), potem tansze wedlug znanej ceny
    katalogowej - takie najczesciej maja oferte uzywana.
    """
    catalog = catalog if catalog is not None else load_catalog(root)
    checked, _ = load_known(root)
    curated = {
        w.get("id") for w in _load_json(root / "watches.json", [])
        if isinstance(w, dict)
    }
    targets = []
    for watch in catalog:
        if watch["id"] in checked or not watch.get("ref"):
            continue
        if "uzywany" not in (watch.get("condition") or []):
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


def pick_batch(targets: list, max_requests: int, today=None, chunk=None):
    """Paczka modeli mieszczaca sie w budzecie zapytan, rotowana co 3 dni."""
    size = max(1, max_requests // REQUESTS_PER_MODEL)
    chunks = [targets[i:i + size] for i in range(0, len(targets), size)]
    if not chunks:
        return [], 0
    if chunk is None:
        chunk = ((today or date.today()).toordinal() // 3) % len(chunks)
    return chunks[chunk % len(chunks)], chunk


def _clean_text(html: str) -> str:
    text = re.sub(r"<style.*?</style>|<script.*?</script>", " ", html,
                  flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _parse_amount(raw: str):
    raw = raw.strip().replace("\xa0", " ")
    # "1 050", "1 781,99", "1,299.00", "1.299,00"
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(" ", "").replace(",", ".")
    else:
        raw = raw.replace(" ", "")
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _offer(source, url, title, amount, currency, ref, rates):
    """Oferta po weryfikacji: dokladna referencja, bez czesci, kurs NBP."""
    if not url or amount is None or not currency:
        return None
    if normalize(ref) not in normalize(title) and \
            normalize(ref) not in normalize(url):
        return None
    if EXCLUDE_RE.search(title or ""):
        return None
    pln = to_pln(amount, currency, rates)
    if pln is None:
        return None
    return {
        "source": source,
        "amount": amount,
        "currency": currency.upper(),
        "url": url,
        "title": (title or "").strip()[:200] or None,
        "pln": round(pln),
    }


def _price_from_text(text: str):
    for match in PRICE_RE.finditer(text):
        before, amount_before, amount_after, after = match.groups()
        currency = before or after
        amount = _parse_amount(amount_before or amount_after)
        if amount is not None:
            return amount, CURRENCY_SYMBOLS.get(currency, currency.upper())
    return None, None


def parse_olx(html: str, ref: str, rates) -> list:
    """Oferty OLX: link /d/oferta/, tytul i cena zl, stan Uzywane."""
    offers, seen = [], set()
    links = list(re.finditer(
        r'<a[^>]+href="([^"]*/d/oferta/[^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I
    ))
    for i, match in enumerate(links):
        href, inner = match.groups()
        url = unescape(href).split("?")[0]
        if url.startswith("/"):
            url = f"https://www.olx.pl{url}"
        if canonical_url(url) in seen:
            continue
        # Cena i stan sa w karcie oferty poza linkiem tytulu: bierzemy
        # fragment do nastepnej innej oferty.
        end = len(html)
        for nxt in links[i + 1:]:
            if canonical_url(unescape(nxt.group(1)).split("?")[0]) != canonical_url(url):
                end = nxt.start()
                break
        text = _clean_text(html[match.start():min(end, match.start() + 8000)])
        if "używane" not in text.lower() and "uzywane" not in text.lower():
            continue
        amount, currency = _price_from_text(text)
        title = re.split(r"\d[\d\s.,]*\s*zł", text)[0].strip()
        offer = _offer("OLX", url, title, amount, currency, ref, rates)
        if offer:
            seen.add(canonical_url(url))
            offers.append(offer)
    return offers


def parse_ebay(html: str, ref: str, rates) -> list:
    """Oferty eBay Kup Teraz: linki /itm/, tytul i cena z bloku oferty."""
    offers, seen = [], set()
    for href, inner in re.findall(
        r'<a[^>]+href="([^"]*ebay\.[^"]*/itm/[^"]+)"[^>]*>(.*?)</a>',
        html, re.S | re.I,
    ):
        url = unescape(href).split("?")[0]
        if canonical_url(url) in seen:
            continue
        text = _clean_text(inner)
        amount, currency = _price_from_text(text)
        offer = _offer("eBay", url, text, amount, currency, ref, rates)
        if offer:
            seen.add(canonical_url(url))
            offers.append(offer)
    return offers


def parse_chrono24(html: str, ref: str, rates) -> list:
    """Oferty Chrono24: linki --id....htm, tytul i cena z bloku oferty."""
    offers, seen = [], set()
    for href, inner in re.findall(
        r'<a[^>]+href="([^"]*--id[0-9]+\.htm[^"]*)"[^>]*>(.*?)</a>',
        html, re.S | re.I,
    ):
        url = unescape(href).split("?")[0]
        if url.startswith("/"):
            url = f"https://www.chrono24.com{url}"
        if canonical_url(url) in seen:
            continue
        text = _clean_text(inner)
        amount, currency = _price_from_text(text)
        offer = _offer("Chrono24", url, text, amount, currency, ref, rates)
        if offer:
            seen.add(canonical_url(url))
            offers.append(offer)
    return offers


PARSERS = {"Chrono24": parse_chrono24, "eBay": parse_ebay, "OLX": parse_olx}


def build_entry(target: dict, offers: list, checked_at: str,
                known_urls=frozenset()) -> dict:
    """Wpis w formacie data/used-medians.json, z deduplikacja po URL.

    Mediana i zakres srodkowych 50% tylko przy co najmniej
    MIN_OFFERS_FOR_MEDIAN ofertach; 1-4 to too_few, 0 to none.
    """
    unique = {}
    for offer in offers:
        key = canonical_url(offer["url"])
        if key in known_urls:
            continue
        if key not in unique or offer["pln"] < unique[key]["pln"]:
            unique[key] = offer
    deduped = sorted(unique.values(), key=lambda o: o["pln"])
    entry = {
        "watchId": target["watchId"],
        "ref": target["ref"],
        "checkedAt": checked_at,
        "offerCount": len(deduped),
        "sources": sorted({o["source"] for o in deduped}),
        "offers": deduped,
    }
    if len(deduped) >= MIN_OFFERS_FOR_MEDIAN:
        values = [o["pln"] for o in deduped]
        q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
        entry["status"] = "median"
        entry["medianPln"] = round(statistics.median(values))
        entry["q1Pln"] = round(q1)
        entry["q3Pln"] = round(q3)
    elif deduped:
        entry["status"] = "too_few"
    else:
        entry["status"] = "none"
    return entry


def build_report(batch, candidates, checked_models, errors,
                 requests_used, checked_at=None, rate_date=None) -> dict:
    return {
        "checkedAt": checked_at or date.today().isoformat(),
        "rateDate": rate_date,
        "summary": {
            "modelsChecked": len(batch),
            "requestsUsed": requests_used,
            "candidates": len(candidates),
            "withMedian": sum(1 for c in candidates
                              if c["entry"]["status"] == "median"),
            "tooFew": sum(1 for c in candidates
                          if c["entry"]["status"] == "too_few"),
            "none": sum(1 for c in candidates
                        if c["entry"]["status"] == "none"),
            "errors": len(errors),
        },
        "candidates": candidates,
        "checkedModels": checked_models,
        "errors": errors,
        "note": (
            "Kandydaci median cen uzywanych do recznej akceptacji Sebastiana; "
            "skrypt niczego nie wdraza ani nie commituje. Wpis kandydata "
            "mozna dopisac do data/used-medians.json (tablica medians), "
            "zeby kolejka szla dalej. Modele, dla ktorych wszystkie zrodla "
            "padly, nie maja kandydata i zostaja w kolejce."
        ),
    }


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Kandydaci median cen uzywanych do akceptacji",
        "",
        f"Data sprawdzenia: {report['checkedAt']}"
        + (f", kursy NBP z {report['rateDate']}" if report.get("rateDate") else ""),
        "",
        f"- Sprawdzonych modeli: {summary['modelsChecked']} "
        f"(zapytan: {summary['requestsUsed']})",
        f"- Z mediana (min. {MIN_OFFERS_FOR_MEDIAN} ofert): {summary['withMedian']}",
        f"- Za malo ofert: {summary['tooFew']}, brak ofert: {summary['none']}",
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
        entry = c["entry"]
        label = f"**{c.get('brand') or ''} {c.get('model') or c['watchId']}** ({c.get('ref')})"
        if entry["status"] == "median":
            lines.append(
                f"- {label}: mediana {entry['medianPln']:g} zl "
                f"({entry['q1Pln']:g}-{entry['q3Pln']:g} zl), "
                f"{entry['offerCount']} ofert, {', '.join(entry['sources'])}"
            )
        elif entry["status"] == "too_few":
            lines.append(f"- {label}: za malo ofert ({entry['offerCount']})")
        else:
            lines.append(f"- {label}: brak ofert")
        for offer in entry["offers"]:
            lines.append(
                f"  - {offer['pln']:g} zl ({offer['amount']:g} "
                f"{offer['currency']}), {offer['source']}: {offer['url']}"
            )
    failed = [m for m in report["checkedModels"] if m["status"] == "error"]
    if failed:
        lines += ["", "## Niesprawdzone (wszystkie zrodla padly)", ""]
        for m in failed:
            lines.append(
                f"- {m.get('brand') or ''} {m.get('model') or m['watchId']} "
                f"({m.get('ref')}): zostaje w kolejce"
            )
    if report["errors"]:
        lines += ["", "## Bledy pobrania", ""]
        for e in report["errors"]:
            lines.append(f"- {e['source']}: {e['url']} — {e['error']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Plik JSON (domyslnie stdout)")
    parser.add_argument("--report-md", type=Path, help="Plik Markdown z raportem")
    parser.add_argument("--ci", action="store_true",
                        help="Tryb CI: blad zrodla nie wywraca przebiegu")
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
    rate_date = _load_json(ROOT_DIR / "data" / "rates.json", {}).get("effectiveDate")
    _, known_urls = load_known()
    batch, chunk = pick_batch(
        load_targets(), max(1, args.max_requests), chunk=args.chunk
    )
    today = date.today().isoformat()
    candidates, checked_models, errors = [], [], []
    requests_used = 0

    for target in batch:
        offers, sources_ok, sources_failed = [], [], []
        for source in SOURCES:
            if requests_used >= args.max_requests:
                break
            url = source["url"].format(ref=quote(target["ref"], safe=""))
            if requests_used and args.delay > 0:
                time.sleep(args.delay)
            requests_used += 1
            try:
                html = fetch_with_retries(
                    url, timeout=args.timeout, max_bytes=args.max_bytes,
                    retries=max(0, args.retries), delay=max(0.0, args.delay),
                )
            except Exception as exc:  # blokada zrodla: raport, nie zgadywanie
                errors.append({"source": source["source"], "url": url,
                               "error": str(exc), "watchId": target["watchId"]})
                sources_failed.append(source["source"])
                continue
            sources_ok.append(source["source"])
            offers.extend(PARSERS[source["source"]](html, target["ref"], rates))
        if not sources_ok:
            # Zadnego zrodla nie udalo sie sprawdzic: to nie jest
            # "brak ofert", model zostaje w kolejce.
            checked_models.append({**target, "status": "error",
                                   "sourcesFailed": sources_failed})
            continue
        entry = build_entry(target, offers, today, known_urls)
        candidates.append({
            "watchId": target["watchId"],
            "brand": target.get("brand"),
            "model": target.get("model"),
            "ref": target["ref"],
            "checkedAt": today,
            "sourcesChecked": sources_ok,
            "sourcesFailed": sources_failed,
            "entry": entry,
        })
        checked_models.append({**target, "status": entry["status"],
                               "offerCount": entry["offerCount"],
                               "sourcesChecked": sources_ok,
                               "sourcesFailed": sources_failed})

    report = build_report(batch, candidates, checked_models, errors,
                          requests_used, today, rate_date)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Zapisano raport median -> {args.output}")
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
