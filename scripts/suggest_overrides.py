#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_UA = "DoborZegarkaBot/1.1 (https://github.com/local/dobor-zegarka)"
IMAGE_EXTS_RE = re.compile(r"\.(jpe?g|png|webp)(\?|$)", re.IGNORECASE)
BLOCKED_IMAGE_WORDS = (
    "logo",
    "map",
    "diagram",
    "flag",
    "coat_of_arms",
    "icon",
    "svg",
    "banner",
    "lifestyle",
    "advert",
    "campaign",
    "group photo",
    "group_photo",
    "collection",
    "packaging",
    "on_wrist",
    "on wrist",
    "wristshot",
    "wrist shot",
    "counterfeit",
    "fake",
    "replica",
    "clone",
    "broken",
)
SOURCE_PRIORITY = {
    "wikidata": 30,
    "wikipedia": 25,
    "commons": 20,
    "ddg": 10,
}
L2L_PATTERNS = [
    re.compile(r"lug[\s\-–—]*to[\s\-–—]*lug[^0-9]{0,20}(\d{2}(?:\.\d)?)\s*mm", re.IGNORECASE),
    re.compile(r"\bl2l\b[^0-9]{0,20}(\d{2}(?:\.\d)?)\s*mm", re.IGNORECASE),
]


def is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clean_image_url(url: str) -> str:
    raw = url.strip()
    if not raw:
        return ""
    parsed = urllib.parse.urlsplit(raw)
    if not parsed.query:
        return raw
    kept_params = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
    ]
    new_query = urllib.parse.urlencode(kept_params)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


def _has_blocked_word(text: str) -> bool:
    lowered = urllib.parse.unquote(text).lower()
    return any(bad in lowered for bad in BLOCKED_IMAGE_WORDS)


def _model_reference(model: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+(?:[-/._][A-Za-z0-9]+)*", model)
    references = [
        token
        for token in tokens
        if re.search(r"[A-Za-z]", token)
        and re.search(r"\d", token)
        and len(re.sub(r"[^A-Za-z0-9]", "", token)) >= 5
    ]
    return references[-1] if references else model.strip()


def _contains_exact_reference(model: str, candidate: dict[str, Any]) -> bool:
    reference = _model_reference(model)
    parts = re.findall(r"[A-Za-z0-9]+", reference)
    if not parts:
        return False
    reference_pattern = r"(?<![A-Za-z0-9])" + r"[\W_]*".join(
        re.escape(part) for part in parts
    ) + r"(?![A-Za-z0-9])"
    evidence = " ".join(
        str(candidate.get(field) or "")
        for field in ("title", "description", "url")
    )
    return re.search(reference_pattern, evidence, re.IGNORECASE) is not None


def _candidate_score(item: dict[str, Any]) -> int:
    src = str(item.get("source") or "").lower()
    url = str(item.get("url") or "")
    score = SOURCE_PRIORITY.get(src, 0)
    if item.get("manufacturerSource"):
        score += 100
    if _has_blocked_word(url):
        score -= 200
    if "special:filepath" in url.lower():
        score += 5
    return score


def _is_manufacturer_source(brand: str, candidate: dict[str, Any]) -> bool:
    description = str(candidate.get("description") or "")
    if not re.search(r"\bofficial\b", description, re.IGNORECASE):
        return False
    brand_ascii = unicodedata.normalize("NFKD", brand.casefold())
    brand_ascii = "".join(
        char for char in brand_ascii if not unicodedata.combining(char)
    )
    brand_tokens = [token for token in re.findall(r"[a-z0-9]+", brand_ascii) if len(token) > 2]
    evidence = " ".join(
        str(candidate.get(field) or "")
        for field in ("title", "description", "url")
    ).casefold()
    evidence = unicodedata.normalize("NFKD", evidence)
    evidence = "".join(
        char for char in evidence if not unicodedata.combining(char)
    )
    return bool(brand_tokens) and all(token in evidence for token in brand_tokens)


def http_get_json(url: str, user_agent: str, timeout: float = 8.0, debug: bool = False) -> dict[str, Any] | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
    except Exception as exc:
        if debug:
            print(f"[http] {url} -> {exc}", file=sys.stderr)
        return None


def estimate_l2l(watch: dict[str, Any]) -> float | None:
    d = watch.get("diameterMm") if is_number(watch.get("diameterMm")) else watch.get("caseDiameterMm")
    if not is_number(d):
        return None
    cat = str(watch.get("category") or "").lower()
    offsets = {
        "garniturowy": 5.5,
        "gada": 7.0,
        "codzienny": 7.2,
        "field": 7.5,
        "pilot": 8.0,
        "chronograf": 8.2,
        "gmt": 8.0,
        "diver": 8.5,
        "sportowy": 8.5,
        "sport": 8.5,
    }
    offset = offsets.get(cat, 7.5)
    return round(float(d) + offset, 1)


def extract_l2l_from_text(text: str) -> float | None:
    for pat in L2L_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        try:
            val = round(float(m.group(1)), 1)
        except ValueError:
            continue
        if 30.0 <= val <= 65.0:
            return val
    return None


def _model_variants(brand: str, model: str) -> list[str]:
    m = model.strip()
    variants: list[str] = [f"{brand} {m} watch", f"{brand} {m}"]

    base = re.sub(r"-[A-Za-z0-9]+$", "", m).strip()
    if base and base != m:
        variants.append(f"{brand} {base}")

    compact = re.sub(r"[-/]+", " ", base or m).strip()
    if compact and compact != base:
        variants.append(f"{brand} {compact}")

    first_token = re.split(r"[\s/-]+", m)[0]
    if len(first_token) >= 3:
        variants.append(f"{brand} {first_token} watch")

    seen: set[str] = set()
    out: list[str] = []
    for q in variants:
        key = q.lower()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out


def commons_filename_to_url(filename: str, user_agent: str) -> str:
    del user_agent
    clean = filename.strip().replace(" ", "_")
    if clean.lower().startswith("file:"):
        clean = clean[5:]
    encoded = urllib.parse.quote(clean, safe="()_-.")
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=800"


def search_commons(
    brand: str, model: str, user_agent: str, timeout: float = 8.0, debug: bool = False
) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    fallback_results: list[dict[str, str]] = []

    for query in _model_variants(brand, model):
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": query,
                "gsrlimit": "5",
                "prop": "imageinfo",
                "iiprop": "url|mime|extmetadata",
            }
        )
        payload = http_get_json(
            f"https://commons.wikimedia.org/w/api.php?{params}",
            user_agent=user_agent,
            timeout=timeout,
            debug=debug,
        )
        if not payload:
            continue

        pages = (payload.get("query") or {}).get("pages") or {}
        ordered_pages = sorted(
            (p for p in pages.values() if isinstance(p, dict)),
            key=lambda p: p.get("index", 999),
        )
        for page in ordered_pages:
            title = str(page.get("title") or "")
            for info in page.get("imageinfo") or []:
                mime = str(info.get("mime") or "")
                img_url = info.get("url")
                if isinstance(img_url, str) and mime in {"image/jpeg", "image/png", "image/webp"}:
                    metadata = info.get("extmetadata") or {}
                    if not isinstance(metadata, dict):
                        metadata = {}
                    description = " ".join(
                        str(metadata.get(key, {}).get("value") or "")
                        for key in ("ImageDescription", "ObjectName", "Credit", "Source")
                        if isinstance(metadata.get(key), dict)
                    )
                    entry = {
                        "source": "commons",
                        "query": query,
                        "url": clean_image_url(img_url),
                        "title": title,
                        "description": description,
                    }
                    if _has_blocked_word(title) or _has_blocked_word(img_url):
                        fallback_results.append(entry)
                    else:
                        results.append(entry)
        if results:
            return results[:5]
    return fallback_results[:1]


def search_wikidata(
    brand: str, model: str, user_agent: str, timeout: float = 8.0, debug: bool = False
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    img_results: list[dict[str, str]] = []
    l2l_hints: list[dict[str, Any]] = []

    for query in _model_variants(brand, model)[:3]:
        params = urllib.parse.urlencode(
            {
                "action": "wbsearchentities",
                "format": "json",
                "language": "en",
                "search": query,
                "limit": "3",
            }
        )
        payload = http_get_json(
            f"https://www.wikidata.org/w/api.php?{params}",
            user_agent=user_agent,
            timeout=timeout,
            debug=debug,
        )
        entities = (payload or {}).get("search") or []
        for ent in entities:
            if not isinstance(ent, dict):
                continue
            qid = ent.get("id")
            desc = str(ent.get("description") or "")
            l2l = extract_l2l_from_text(desc)
            if l2l is not None:
                l2l_hints.append({"source": "wikidata", "query": query, "entity": qid, "lugToLugMm": l2l})

            if not isinstance(qid, str) or not qid:
                continue
            claims_payload = http_get_json(
                f"https://www.wikidata.org/w/api.php?action=wbgetclaims&format=json&entity={urllib.parse.quote(qid)}&props=claims",
                user_agent=user_agent,
                timeout=timeout,
                debug=debug,
            )
            claims = (claims_payload or {}).get("claims") or {}
            p18 = claims.get("P18") or []
            for claim in p18:
                mainsnak = (claim or {}).get("mainsnak") or {}
                datavalue = ((mainsnak.get("datavalue") or {}).get("value"))
                if isinstance(datavalue, str) and datavalue.strip() and not _has_blocked_word(datavalue):
                    img_results.append(
                        {
                            "source": "wikidata",
                            "query": query,
                            "url": clean_image_url(commons_filename_to_url(datavalue, user_agent)),
                            "title": str(ent.get("label") or ""),
                            "description": desc,
                        }
                    )
    return img_results, l2l_hints


def search_wikipedia(
    brand: str, model: str, user_agent: str, timeout: float = 8.0, debug: bool = False
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    img_results: list[dict[str, str]] = []
    l2l_hints: list[dict[str, Any]] = []

    for query in _model_variants(brand, model)[:2]:
        encoded = urllib.parse.quote(query.replace(" ", "_"))
        payload = http_get_json(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}",
            user_agent=user_agent,
            timeout=timeout,
            debug=debug,
        )
        if not payload:
            continue

        extract = str(payload.get("extract") or "")
        l2l = extract_l2l_from_text(extract)
        if l2l is not None:
            l2l_hints.append({"source": "wikipedia", "query": query, "lugToLugMm": l2l})

        thumb = ((payload.get("thumbnail") or {}).get("source")) or ((payload.get("originalimage") or {}).get("source"))
        if isinstance(thumb, str) and thumb.startswith("http") and not _has_blocked_word(thumb):
            img_results.append(
                {
                    "source": "wikipedia",
                    "query": query,
                    "url": clean_image_url(thumb),
                    "title": str(payload.get("title") or ""),
                    "description": extract,
                }
            )
            return img_results, l2l_hints
    return img_results, l2l_hints


def search_ddg_instant(
    brand: str, model: str, user_agent: str, timeout: float = 8.0, debug: bool = False
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    img_results: list[dict[str, str]] = []
    l2l_hints: list[dict[str, Any]] = []

    query = f"{brand} {model} watch"
    params = urllib.parse.urlencode(
        {
            "q": query,
            "format": "json",
            "no_html": "1",
            "skip_disambig": "1",
        }
    )
    payload = http_get_json(
        f"https://api.duckduckgo.com/?{params}",
        user_agent=user_agent,
        timeout=timeout,
        debug=debug,
    )
    if not payload:
        return img_results, l2l_hints

    abstract = str(payload.get("AbstractText") or "")
    l2l = extract_l2l_from_text(abstract)
    if l2l is not None:
        l2l_hints.append({"source": "ddg", "query": query, "lugToLugMm": l2l})

    img = payload.get("Image")
    if isinstance(img, str) and img.startswith("http") and not _has_blocked_word(img):
        img_results.append(
            {
                "source": "ddg",
                "query": query,
                "url": clean_image_url(img),
                "title": str(payload.get("Heading") or ""),
                "description": abstract,
            }
        )
    return img_results, l2l_hints


def collect_candidates(
    brand: str,
    model: str,
    sources: list[str],
    user_agent: str,
    timeout: float = 8.0,
    debug: bool = False,
) -> tuple[str | None, str | None, list[dict[str, Any]], list[dict[str, Any]]]:
    candidates: list[dict[str, Any]] = []
    l2l_hints: list[dict[str, Any]] = []

    for src in sources:
        src_norm = src.strip().lower()
        if src_norm == "commons":
            candidates.extend(search_commons(brand, model, user_agent, timeout=timeout, debug=debug))
        elif src_norm == "wikidata":
            imgs, hints = search_wikidata(brand, model, user_agent, timeout=timeout, debug=debug)
            candidates.extend(imgs)
            l2l_hints.extend(hints)
        elif src_norm == "wikipedia":
            imgs, hints = search_wikipedia(brand, model, user_agent, timeout=timeout, debug=debug)
            candidates.extend(imgs)
            l2l_hints.extend(hints)
        elif src_norm in {"ddg", "duckduckgo"}:
            imgs, hints = search_ddg_instant(brand, model, user_agent, timeout=timeout, debug=debug)
            candidates.extend(imgs)
            l2l_hints.extend(hints)

    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in candidates:
        url = clean_image_url(str(item.get("url") or ""))
        if url and url not in seen_urls:
            seen_urls.add(url)
            candidate = {**item, "url": url}
            candidate["referenceMatch"] = _contains_exact_reference(model, candidate)
            candidate["manufacturerSource"] = _is_manufacturer_source(brand, candidate)
            deduped.append(candidate)

    deduped.sort(key=_candidate_score, reverse=True)

    clean_candidates = [
        candidate
        for candidate in deduped
        if not _has_blocked_word(
            " ".join(
                str(candidate.get(field) or "")
                for field in ("url", "title", "description")
            )
        )
        and candidate["referenceMatch"]
    ]
    best = clean_candidates[0] if clean_candidates else None
    best_url = best["url"] if best else None
    best_query = f"{best['source']}:{best['query']}" if best else None
    return best_url, best_query, deduped, l2l_hints


def apply_suggestions(
    suggestions_path: Path,
    overrides_path: Path,
    include_estimated_l2l: bool,
    overwrite_existing: bool,
    dry_run: bool,
) -> int:
    suggestions = load_json(suggestions_path, None)
    if not isinstance(suggestions, dict):
        print(f"BŁĄD: {suggestions_path} musi zawierać obiekt JSON.", file=sys.stderr)
        return 1

    existing = load_json(overrides_path, {})
    if not isinstance(existing, dict):
        print(f"BŁĄD: {overrides_path} musi zawierać obiekt JSON.", file=sys.stderr)
        return 1

    merged: dict[str, dict[str, Any]] = {
        k: dict(v) for k, v in existing.items() if isinstance(k, str) and isinstance(v, dict)
    }

    applied_images = 0
    applied_l2l = 0
    skipped = 0

    for watch_id, entry in suggestions.items():
        if not isinstance(watch_id, str) or not isinstance(entry, dict):
            continue

        if entry.get("approved") is False:
            skipped += 1
            continue

        candidate_img = entry.get("candidateImageUrl")
        image_approved = entry.get("imageReviewStatus") == "approved"
        img_url = (
            clean_image_url(candidate_img)
            if image_approved and isinstance(candidate_img, str)
            else ""
        )
        img_url = img_url or None

        approved_l2l = entry.get("approvedLugToLugMm")
        suggested_l2l = entry.get("suggestedLugToLugMm")
        est_l2l = entry.get("estimatedLugToLugMm") if include_estimated_l2l else None
        l2l_val = (
            approved_l2l
            if is_number(approved_l2l)
            else (
                suggested_l2l
                if is_number(suggested_l2l) and include_estimated_l2l
                else (est_l2l if is_number(est_l2l) else None)
            )
        )

        if not img_url and l2l_val is None:
            skipped += 1
            continue

        target = merged.setdefault(watch_id, {"lugToLugMm": None, "imageUrl": None})
        changed = False

        if img_url and (overwrite_existing or not target.get("imageUrl")):
            target["imageUrl"] = img_url
            applied_images += 1
            changed = True

        if l2l_val is not None and (overwrite_existing or not is_number(target.get("lugToLugMm"))):
            target["lugToLugMm"] = round(float(l2l_val), 1)
            applied_l2l += 1
            changed = True

        if not changed:
            skipped += 1

    sorted_merged = {k: merged[k] for k in sorted(merged.keys())}
    print(
        f"Scalanie zakończone: dodano/zaktualizowano imageUrl={applied_images}, "
        f"lugToLugMm={applied_l2l}, pominięto={skipped}, łącznie w overrides={len(sorted_merged)}."
    )

    if dry_run:
        print("Tryb --dry-run: plik overrides nie został zapisany.")
        return 0

    save_json(overrides_path, sorted_merged)
    print(f"Zapisano {overrides_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generuje propozycje imageUrl/L2L z otwartych źródeł oraz scala zatwierdzone do media_overrides.json."
    )
    parser.add_argument("--watches", type=Path, default=Path("watches.json"))
    parser.add_argument("--overrides", type=Path, default=Path("data/media_overrides.json"))
    parser.add_argument("--suggestions", type=Path, default=Path("data/media_overrides_suggestions.json"))
    parser.add_argument("--limit", type=int, default=50, help="Ile brakujących modeli przetworzyć (0 = bez limitu).")
    parser.add_argument("--brand", type=str, default="", help="Opcjonalny filtr po marce.")
    parser.add_argument("--wikimedia", action="store_true", help="Włącza zapytania do otwartych źródeł (zgodność ze starszym workflow).")
    parser.add_argument(
        "--sources",
        type=str,
        default="commons,wikidata,wikipedia,ddg",
        help="Lista źródeł po przecinku: commons,wikidata,wikipedia,ddg.",
    )
    parser.add_argument("--delay", type=float, default=0.35, help="Pauza (s) między modelami.")
    parser.add_argument("--user-agent", type=str, default=DEFAULT_UA, help="Nagłówek User-Agent dla API.")
    parser.add_argument("--debug-errors", action="store_true", help="Wypisuje błędy HTTP/sieci na stderr.")
    parser.add_argument(
        "--apply-suggestions",
        action="store_true",
        help="Scala zatwierdzone sugestie z --suggestions do --overrides zamiast generować nowe.",
    )
    parser.add_argument(
        "--include-estimated-l2l",
        action="store_true",
        help="Przy --apply-suggestions przenosi też estimatedLugToLugMm / suggestedLugToLugMm, jeśli brak approvedLugToLugMm.",
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Nadpisuje już uzupełnione wartości w --overrides.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Tylko podgląd bez zapisu.")
    args = parser.parse_args()

    if args.apply_suggestions:
        return apply_suggestions(
            suggestions_path=args.suggestions,
            overrides_path=args.overrides,
            include_estimated_l2l=args.include_estimated_l2l,
            overwrite_existing=args.overwrite_existing,
            dry_run=args.dry_run,
        )

    if not args.watches.exists():
        print(f"BŁĄD: brak {args.watches}", file=sys.stderr)
        return 1

    watches = load_json(args.watches, None)
    existing = load_json(args.overrides, {})
    if not isinstance(watches, list) or not isinstance(existing, dict):
        print("BŁĄD: niepoprawna struktura JSON.", file=sys.stderr)
        return 1

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    brand_filter = args.brand.strip().lower()
    suggestions: dict[str, dict[str, Any]] = {}
    processed = 0
    found_imgs = 0
    found_l2l_hints = 0

    for w in watches:
        if not isinstance(w, dict):
            continue
        watch_id = w.get("id")
        brand = str(w.get("brand") or "").strip()
        model = str(w.get("model") or "").strip()
        if not isinstance(watch_id, str) or not watch_id.strip() or not brand or not model:
            continue
        if brand_filter and brand.lower() != brand_filter:
            continue

        cur = existing.get(watch_id) if isinstance(existing.get(watch_id), dict) else {}
        has_l2l = is_number(w.get("lugToLugMm")) or is_number(cur.get("lugToLugMm"))
        has_img = bool(str(w.get("imageUrl") or cur.get("imageUrl") or "").strip())
        if has_l2l and has_img:
            continue

        q = urllib.parse.quote_plus(f"{brand} {model} watch")
        candidate_img = None
        matched_query = None
        candidates: list[dict[str, Any]] = []
        l2l_hints: list[dict[str, Any]] = []
        image_review_criteria = [
            "Preferuj zdjęcie producenta.",
            "Cały zegarek od frontu, wyśrodkowany, na białym lub jasnym tle.",
            "Nie akceptuj podobnego modelu tej samej marki.",
        ]
        image_review_reason = (
            "Brak kandydata z dokładną referencją w metadanych; nie wybieram podobnego modelu."
        )

        if args.wikimedia and not has_img:
            candidate_img, matched_query, candidates, l2l_hints = collect_candidates(
                brand=brand,
                model=model,
                sources=sources,
                user_agent=args.user_agent,
                debug=args.debug_errors,
            )
            if candidate_img:
                image_review_reason = (
                    "Referencja jest w metadanych kandydata. Potwierdź ręcznie, że zdjęcie "
                    "pokazuje cały zegarek od frontu, centralnie, na jasnym tle."
                )
            if candidate_img:
                found_imgs += 1
            if l2l_hints:
                found_l2l_hints += 1
            if args.delay > 0:
                time.sleep(args.delay)

        suggested_l2l = l2l_hints[0]["lugToLugMm"] if l2l_hints else None

        suggestions[watch_id] = {
            "approved": True,
            "brand": brand,
            "model": model,
            "estimatedLugToLugMm": None if has_l2l else estimate_l2l(w),
            "suggestedLugToLugMm": None if has_l2l else suggested_l2l,
            "approvedLugToLugMm": None,
            "candidateImageUrl": candidate_img,
            "imageReviewStatus": "needs_review",
            "imageReviewReason": image_review_reason,
            "imageReviewCriteria": image_review_criteria,
            "matchedQuery": matched_query,
            "imageCandidates": candidates,
            "l2lHints": l2l_hints,
            "search": {
                "googleImages": f"https://www.google.com/search?tbm=isch&q={q}",
                "chrono24": f"https://www.chrono24.pl/search/index.htm?query={q}",
            },
        }
        processed += 1
        if args.limit > 0 and processed >= args.limit:
            break

    print(
        f"Wygenerowano {len(suggestions)} propozycji w {args.suggestions} "
        f"(znaleziono zdjęć: {found_imgs}, wskazówek L2L: {found_l2l_hints})."
    )
    if args.dry_run:
        print("Tryb --dry-run: plik sugestii nie został zapisany.")
        return 0

    save_json(args.suggestions, suggestions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())