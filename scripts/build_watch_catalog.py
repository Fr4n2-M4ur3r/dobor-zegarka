#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha1
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urljoin
from urllib.request import Request, urlopen

try:
    from .watch_enrichment import enrich_watches
    from .watch_imports import accept_staged_records, stage_import_records
except ImportError:
    from watch_enrichment import enrich_watches
    from watch_imports import accept_staged_records, stage_import_records


ROOT_DIR = Path(__file__).resolve().parent.parent
MAX_CHUNK_SIZE = 500
MAX_BATCH_SIZE = 10000
MAX_IMPORT_BYTES = 100 * 1024 * 1024
MISSING_FIELDS = (
    "caliberType",
    "caseDiameterMm",
    "diameterMm",
    "imageUrl",
    "lugToLugEstimatedMm",
    "lugToLugMm",
    "lugToLugSource",
    "ref",
    "thicknessMm",
)
INDEX_FIELDS = (
    "complications",
    "finishStyles",
    "category",
    "movement",
    "limitedEdition",
    "limitedEditionCount",
    "color",
    "strap",
    "condition",
    "desc",
    "isVintage",
    "isMicrobrand",
    "diameterMm",
    "caseDiameterMm",
    "thicknessMm",
    "lugToLugMm",
    "lugToLugEstimatedMm",
    "lugToLugSource",
    "waterResistanceM",
    "pricePln",
    "priceRange",
    "priceType",
    "priceUpdatedAt",
    "priceEstimate",
    "usedMedian",
    "lowestNew",
    "dataCompleteness",
)


def normalize_name(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


PROTECTED_NON_MERGED_BRAND_KEYS = {
    normalize_name("TAG Heuer Connected"),
    normalize_name("Seiko Credor"),
    normalize_name("Orient Star"),
    normalize_name("Junghans Max Bill"),
}


def normalize_search_text(*values: Any) -> str:
    text = " ".join(str(value) for value in values if value not in (None, ""))
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z0-9]+", " ", text).lower()).strip()


def is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []


def _slug(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-+", "-", text)


def _number(value: Any, allow_unit: bool = False) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    if allow_unit and not re.search(r"(?:\bm\b|meters?)\s*$", text, re.IGNORECASE):
        return None
    match = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if not match:
        return None
    try:
        number = float(match.group().replace(",", "."))
    except ValueError:
        return None
    return int(number) if number.is_integer() else number


def _read_source_bytes(source: str) -> tuple[bytes, str]:
    parsed = urlparse(source)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        request = Request(
            source,
            headers={
                "User-Agent": "DoborZegarkaBatchImporter/1.0",
                "Accept": "text/csv, application/json;q=0.9, */*;q=0.1",
            },
        )
        with urlopen(request, timeout=30) as response:
            payload = response.read(MAX_IMPORT_BYTES + 1)
        label = source
    else:
        path = Path(source)
        payload = path.read_bytes()
        label = str(path)

    if len(payload) > MAX_IMPORT_BYTES:
        raise ValueError(f"Źródło przekracza limit {MAX_IMPORT_BYTES // (1024 * 1024)} MB.")
    return payload, label


def _timepiecepedia_csv_record(row: dict[str, str], source_url: str) -> dict[str, Any]:
    brand = (row.get("brand") or "").strip()
    reference = (row.get("reference") or "").strip()
    model = (row.get("name") or row.get("family") or "").strip()
    source_page = (row.get("url") or "").strip()
    if source_page:
        source_page = urljoin(source_url, source_page)

    watch_id = (row.get("id") or "").strip()
    if not watch_id and brand and reference:
        watch_id = f"timepiecepedia-{_slug(brand)}-{_slug(reference)}"

    return {
        "id": watch_id or None,
        "brand": brand or None,
        "model": model or None,
        "ref": reference or None,
        "caliberType": (row.get("movement") or "").strip() or None,
        "caseMaterial": (row.get("material") or "").strip() or None,
        "diameterMm": _number(row.get("diameter_mm")),
        "waterResistanceM": _number(row.get("water_resistance"), allow_unit=True),
        "productionYear": (row.get("year_produced") or "").strip() or None,
        "collectionFamily": (row.get("family") or "").strip() or None,
        "sourceUrl": source_page or source_url,
    }


def _generic_csv_record(
    row: dict[str, str],
    source_url: str,
    field_map: dict[str, str] | None,
) -> dict[str, Any]:
    aliases = {
        "id": ("id",),
        "brand": ("brand", "brand_name", "maker"),
        "model": ("model", "name", "title"),
        "ref": ("ref", "reference", "reference_number"),
        "movement": ("movement",),
        "caliberType": ("caliberType", "caliber_type", "caliber"),
        "caseMaterial": ("caseMaterial", "case_material", "material"),
        "category": ("category",),
        "color": ("color", "dial_color"),
        "strap": ("strap", "band"),
        "diameterMm": ("diameterMm", "diameter_mm"),
        "caseDiameterMm": ("caseDiameterMm", "case_diameter_mm"),
        "thicknessMm": ("thicknessMm", "thickness_mm"),
        "waterResistanceM": ("waterResistanceM", "water_resistance_m", "water_resistance"),
        "productionYear": ("productionYear", "production_year", "year_produced"),
        "collectionFamily": ("collectionFamily", "collection_family", "family"),
        "pricePln": ("pricePln", "price_pln"),
        "sourceUrl": ("sourceUrl", "source_url", "url"),
    }
    record: dict[str, Any] = {}
    for target, source_columns in aliases.items():
        selected_column = (field_map or {}).get(target)
        if selected_column is None:
            selected_column = next((key for key in source_columns if key in row), None)
        if selected_column is None:
            continue
        value = row.get(selected_column)
        if target in {"diameterMm", "caseDiameterMm", "thicknessMm", "waterResistanceM", "pricePln"}:
            value = _number(value)
        elif isinstance(value, str):
            value = value.strip() or None
        if value is not None:
            record[target] = value

    if not record.get("sourceUrl"):
        record["sourceUrl"] = source_url
    elif isinstance(record["sourceUrl"], str):
        record["sourceUrl"] = urljoin(source_url, record["sourceUrl"])
    if not record.get("id") and record.get("brand") and record.get("ref"):
        record["id"] = f"import-{_slug(str(record['brand']))}-{_slug(str(record['ref']))}"
    return record


def _load_import_source(
    source: str,
    input_format: str,
    field_map_path: Path | None,
) -> tuple[list[Any], str, str]:
    payload, source_label = _read_source_bytes(source)
    text = payload.decode("utf-8-sig")
    resolved_format = input_format
    if resolved_format == "auto":
        resolved_format = "csv" if Path(urlparse(source).path).suffix.lower() == ".csv" else "json"

    if resolved_format == "json":
        document = json.loads(text)
        if isinstance(document, dict) and isinstance(document.get("watches"), list):
            return document["watches"], resolved_format, source_label
        if not isinstance(document, list):
            raise ValueError("Źródło JSON musi zawierać tablicę rekordów lub pole 'watches'.")
        return document, resolved_format, source_label

    if resolved_format not in {"csv", "timepiecepedia-csv"}:
        raise ValueError(f"Nieobsługiwany format wejściowy: {resolved_format}")

    field_map: dict[str, str] | None = None
    if field_map_path:
        field_map = json.loads(field_map_path.read_text(encoding="utf-8"))
        if not isinstance(field_map, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in field_map.items()
        ):
            raise ValueError("Mapowanie CSV musi być obiektem JSON: pole_docelowe -> kolumna_źródłowa.")

    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not reader.fieldnames:
        raise ValueError("CSV nie ma nagłówka.")
    is_timepiecepedia = {
        "brand", "family", "reference", "name", "movement", "material",
        "diameter_mm", "water_resistance", "url",
    }.issubset(set(reader.fieldnames))
    if resolved_format == "timepiecepedia-csv" and not is_timepiecepedia:
        raise ValueError("CSV nie zawiera wymaganych kolumn Timepiecepedia.")

    records = [
        _timepiecepedia_csv_record(row, source_label)
        if is_timepiecepedia
        else _generic_csv_record(row, source_label, field_map)
        for row in reader
    ]
    return records, "timepiecepedia-csv" if is_timepiecepedia else "csv", source_label


def _processed_source_keys(
    accepted_document: dict[str, Any], output_dir: Path, current_staging_path: Path
) -> tuple[set[str], set[str], set[tuple[str, str]]]:
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_brand_refs: set[tuple[str, str]] = set()

    def remember(watch: dict[str, Any]) -> None:
        watch_id = watch.get("id")
        source_url = watch.get("sourceUrl")
        brand_key = normalize_name(watch.get("brand"))
        ref_key = normalize_name(watch.get("ref"))
        if isinstance(watch_id, str) and watch_id:
            seen_ids.add(watch_id)
        if isinstance(source_url, str) and source_url:
            seen_urls.add(source_url)
        if brand_key and ref_key:
            seen_brand_refs.add((brand_key, ref_key))

    for entry in accepted_document.get("records", []):
        if isinstance(entry, dict) and isinstance(entry.get("watch"), dict):
            remember(entry["watch"])

    for path in output_dir.glob("*.json"):
        if path.resolve() == current_staging_path.resolve():
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (
            not isinstance(document, dict)
            or not isinstance(document.get("baseWatchCount"), int)
            or not isinstance(document.get("source"), dict)
            or not isinstance(document.get("records"), list)
        ):
            continue
        for watch in document.get("records", []):
            if isinstance(watch, dict):
                remember(watch)
    return seen_ids, seen_urls, seen_brand_refs


def _select_batch(
    incoming: list[Any],
    batch_size: int,
    seen_ids: set[str],
    seen_urls: set[str],
    seen_brand_refs: set[tuple[str, str]],
) -> tuple[list[Any], int]:
    groups: dict[str, list[Any]] = defaultdict(list)
    skipped = 0
    for record in incoming:
        if not isinstance(record, dict):
            groups[""].append(record)
            continue
        record_id = record.get("id")
        source_url = record.get("sourceUrl")
        brand_ref = (normalize_name(record.get("brand")), normalize_name(record.get("ref")))
        already_seen = (
            (isinstance(record_id, str) and record_id in seen_ids)
            or (isinstance(source_url, str) and source_url in seen_urls)
            or (all(brand_ref) and brand_ref in seen_brand_refs)
        )
        if already_seen:
            skipped += 1
            continue
        groups[normalize_name(record.get("brand"))].append(record)

    selected: list[Any] = []
    keys = sorted(groups)
    positions = {key: 0 for key in keys}
    while len(selected) < batch_size:
        added = False
        for key in keys:
            position = positions[key]
            if position < len(groups[key]):
                selected.append(groups[key][position])
                positions[key] += 1
                added = True
                if len(selected) == batch_size:
                    break
        if not added:
            break
    return selected, skipped


def build_brand_alias_map(
    brand_document: dict[str, Any],
) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]]]:
    alias_map: dict[str, dict[str, str]] = {}
    conflicts: list[dict[str, Any]] = []

    for brand in brand_document.get("brands", []):
        if not isinstance(brand, dict):
            continue
        brand_id = str(brand.get("id") or "").strip()
        canonical_name = str(brand.get("name") or "").strip()
        if not brand_id or not canonical_name:
            continue

        entry = {"id": brand_id, "name": canonical_name}
        labels = [canonical_name]
        aliases = brand.get("aliases")
        if isinstance(aliases, list):
            for alias in aliases:
                alias_str = str(alias or "").strip()
                if alias_str:
                    labels.append(alias_str)

        for label in labels:
            key = normalize_name(label)
            if not key:
                continue
            existing = alias_map.get(key)
            if existing is not None and existing["id"] != brand_id:
                conflicts.append(
                    {
                        "alias": label,
                        "normalizedKey": key,
                        "firstBrandId": existing["id"],
                        "firstBrandName": existing["name"],
                        "secondBrandId": brand_id,
                        "secondBrandName": canonical_name,
                    }
                )
                continue
            alias_map[key] = entry

    return alias_map, conflicts


def resolve_brand_alias(
    brand_name: Any,
    alias_map: dict[str, dict[str, str]],
) -> tuple[str | None, str | None]:
    raw = str(brand_name or "").strip()
    if not raw:
        return None, None
    key = normalize_name(raw)
    if key in PROTECTED_NON_MERGED_BRAND_KEYS:
        entry = alias_map.get(key)
        if entry and normalize_name(entry["name"]) == key:
            return entry["id"], entry["name"]
        return None, raw
    entry = alias_map.get(key)
    if entry:
        return entry["id"], entry["name"]
    return None, raw


def normalize_watches_brands(
    watches: list[Any],
    alias_map: dict[str, dict[str, str]],
) -> list[Any]:
    normalized: list[Any] = []
    for watch in watches:
        if not isinstance(watch, dict):
            normalized.append(watch)
            continue
        _, canonical_name = resolve_brand_alias(watch.get("brand"), alias_map)
        if canonical_name and canonical_name != watch.get("brand"):
            copy_watch = dict(watch)
            copy_watch.setdefault("rawBrand", watch.get("brand"))
            copy_watch["brand"] = canonical_name
            normalized.append(copy_watch)
        else:
            normalized.append(watch)
    return normalized


def _update_brand_registry(
    brand_document: dict[str, Any], watches: list[dict[str, Any]]
) -> dict[str, Any]:
    updated = dict(brand_document)
    brands = [dict(brand) for brand in brand_document["brands"] if isinstance(brand, dict)]
    alias_map, _ = build_brand_alias_map({"brands": brands})
    ids = {brand.get("id") for brand in brands}

    for watch in watches:
        name = watch.get("brand")
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()
        name_key = normalize_name(name)
        if not name_key or name_key in alias_map:
            continue

        base_id = _slug(name) or f"brand-{sha1(name.encode('utf-8')).hexdigest()[:8]}"
        brand_id = base_id
        suffix = 2
        while brand_id in ids:
            brand_id = f"{base_id}-{suffix}"
            suffix += 1
        brands.append({"id": brand_id, "name": name, "aliases": []})
        ids.add(brand_id)
        alias_map[name_key] = {"id": brand_id, "name": name}

    updated["brands"] = brands
    updated["count"] = len(brands)
    return updated


def _extract_model_code_key(brand: Any, model: Any) -> tuple[str, str] | None:
    brand_key = normalize_name(brand)
    raw_model = str(model or "").strip()
    if not brand_key or not raw_model:
        return None
    match = re.search(
        r"\b(?=[A-Za-z0-9./-]*\d)[A-Za-z0-9]+(?:[./-][A-Za-z0-9]+)+\b",
        raw_model,
    )
    candidate = match.group(0) if match else raw_model
    code_key = normalize_name(candidate)
    if len(code_key) < 4:
        return None
    return (brand_key, code_key)


ALLOWED_PRICE_TYPES = ("msrp", "retail", "dealer", "secondary")
NEW_PRICE_TYPES = ("retail", "dealer")


def _is_example_url(url: Any) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    return host == "example.com" or host.endswith(".example.com")


def _normalize_ref_exact(value: Any) -> str:
    return str(value or "").strip()


_CURRENCY_RATES_CACHE = None

def load_currency_rates():
    global _CURRENCY_RATES_CACHE
    if _CURRENCY_RATES_CACHE is None:
        path = Path(__file__).resolve().parent.parent / "data" / "rates.json"
        try:
            _CURRENCY_RATES_CACHE = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            _CURRENCY_RATES_CACHE = {"rates": {}}
    return _CURRENCY_RATES_CACHE

def _validate_price_observation(
    index: int,
    entry: Any,
    watches_by_id: dict[str, list[int]],
    watches: list[Any],
) -> tuple[bool, dict[str, Any] | None, dict[str, Any] | None]:
    if not isinstance(entry, dict):
        return False, None, {"index": index, "reason": "not_an_object"}

    watch_id = str(entry.get("watchId") or "").strip()
    brand = str(entry.get("brand") or "").strip()
    ref = _normalize_ref_exact(entry.get("ref"))
    amount = entry.get("amount")
    currency = str(entry.get("currency") or "").strip().upper()
    price_type = str(entry.get("priceType") or "").strip().lower()
    source = str(entry.get("source") or "").strip()
    url = str(entry.get("url") or "").strip()
    checked_at = str(entry.get("checkedAt") or "").strip()

    base_info = {
        "index": index,
        "watchId": watch_id or None,
        "brand": brand or None,
        "ref": ref or None,
        "currency": currency or None,
        "priceType": price_type or None,
        "source": source or None,
        "url": url or None,
        "checkedAt": checked_at or None,
    }

    if not watch_id:
        return False, None, {**base_info, "reason": "missing_watch_id"}

    if not ref:
        return False, None, {**base_info, "reason": "missing_ref"}

    if _is_example_url(url):
        return False, None, {**base_info, "reason": "example_url_rejected"}

    if not source:
        return False, None, {**base_info, "reason": "missing_source"}
    parsed_url = urlparse(url)
    if parsed_url.scheme != "https" or not parsed_url.hostname:
        return False, None, {**base_info, "reason": "missing_or_invalid_url"}
    try:
        date.fromisoformat(checked_at)
    except ValueError:
        return False, None, {**base_info, "reason": "invalid_checked_at"}
    condition = str(entry.get("condition") or "").strip().lower()
    if condition and condition not in {"nowy", "uzywany"}:
        return False, None, {**base_info, "reason": "invalid_condition"}
    if price_type == "secondary" and condition == "nowy":
        return False, None, {**base_info, "reason": "secondary_must_be_used"}
    if price_type in {"retail", "dealer", "msrp"} and condition == "uzywany":
        return False, None, {**base_info, "reason": "new_price_must_be_new"}

    vat_status = str(entry.get("vatStatus") or "").strip().lower()
    if vat_status and vat_status not in {"included", "excluded", "import_taxes_separate"}:
        return False, None, {**base_info, "reason": "invalid_vat_status"}
    if price_type not in ALLOWED_PRICE_TYPES:
        return False, None, {**base_info, "reason": "invalid_price_type"}

    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
        return False, None, {**base_info, "reason": "invalid_amount"}

    matched_indices = watches_by_id.get(watch_id, [])
    if not matched_indices:
        return False, None, {**base_info, "reason": "unmatched_watch_id"}
    if len(matched_indices) > 1:
        return False, None, {**base_info, "reason": "ambiguous_watch_id"}

    watch = watches[matched_indices[0]]
    if not isinstance(watch, dict):
        return False, None, {**base_info, "reason": "invalid_watch_record"}

    watch_brand_key = normalize_name(watch.get("brand"))
    obs_brand_key = normalize_name(brand)
    if not obs_brand_key or watch_brand_key != obs_brand_key:
        return False, None, {
            **base_info,
            "expectedBrand": watch.get("brand"),
            "reason": "brand_mismatch",
        }

    watch_ref = _normalize_ref_exact(watch.get("ref"))
    if not watch_ref or watch_ref != ref:
        return False, None, {
            **base_info,
            "expectedRef": watch.get("ref"),
            "reason": "ref_mismatch",
        }

    rates = load_currency_rates()
    if currency != "PLN" and currency not in rates.get("rates", {}):
        return False, None, {**base_info, "reason": "missing_currency_rate"}

    normalized_obs = {
        "watchId": watch_id,
        "brand": brand,
        "ref": ref,
        "amount": amount,
        "currency": currency,
        "priceType": price_type,
        "source": source,
        "url": url,
        "checkedAt": checked_at,
        "condition": condition or ("uzywany" if price_type == "secondary" else "nowy"),
        "note": str(entry.get("note") or "").strip(),
        "vatStatus": str(entry.get("vatStatus") or "").strip().lower() or None,
    }
    return True, normalized_obs, None


def _build_price_estimate(
    observations: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    # History may contain many snapshots.  Keep only the newest observation
    # per source URL, then drop observations that are stale relative to the
    # newest snapshot in the file: retail/dealer/secondary after 45 days,
    # MSRP after 120 days.
    latest_by_source: dict[str, dict[str, Any]] = {}
    for obs in observations:
        key = obs.get("url") or obs.get("source") or ""
        current = latest_by_source.get(key)
        if current is None or obs["checkedAt"] > current["checkedAt"]:
            latest_by_source[key] = obs
    observations = list(latest_by_source.values())
    if not observations:
        return None, None
    reference_date = max(date.fromisoformat(o["checkedAt"]) for o in observations)

    def fresh(obs: dict[str, Any]) -> bool:
        age_days = (reference_date - date.fromisoformat(obs["checkedAt"])).days
        limit = 120 if obs["priceType"] == "msrp" else 45
        return age_days <= limit

    observations = [o for o in observations if fresh(o)]
    new_obs = [o for o in observations if o["priceType"] in NEW_PRICE_TYPES]
    msrp_obs = [o for o in observations if o["priceType"] == "msrp"]
    secondary_obs = [o for o in observations if o["priceType"] == "secondary"]

    if new_obs:
        basis = "retail_range"
        selected = new_obs
        compat_price_type = "retail"
    elif msrp_obs:
        basis = "msrp"
        selected = msrp_obs
        compat_price_type = "msrp"
    elif secondary_obs:
        basis = "secondary"
        selected = secondary_obs
        compat_price_type = "secondary"
    else:
        return None, None

    rates_doc = load_currency_rates()
    rates = rates_doc.get("rates", {})
    def amount_pln(o):
        if o["currency"] == "PLN":
            return o["amount"]
        return round(o["amount"] * rates[o["currency"]])
    amounts = [amount_pln(o) for o in selected]
    min_amount = min(amounts)
    max_amount = max(amounts)
    dates = [o["checkedAt"] for o in selected if o.get("checkedAt")]
    checked_at = max(dates) if dates else None

    estimate = {
        "basis": basis,
        "currency": "PLN",
        "min": min_amount,
        "max": max_amount,
        "offerCount": len(selected),
        "checkedAt": checked_at,
        "sources": [
            {
                "source": o["source"],
                "priceType": o["priceType"],
                "amount": amount_pln(o),
                "originalAmount": o["amount"],
                "originalCurrency": o["currency"],
                "ratePln": rates.get(o["currency"]) if o["currency"] != "PLN" else None,
                "rateDate": rates_doc.get("effectiveDate") if o["currency"] != "PLN" else None,
                "url": o["url"],
                "checkedAt": o["checkedAt"],
                "condition": o.get("condition"),
                "note": o.get("note") or "",
                **({"vatStatus": o["vatStatus"]} if o.get("vatStatus") else {}),
            }
            for o in selected
        ],
    }
    return estimate, compat_price_type


def apply_price_snapshots(
    watches: list[Any],
    prices_document: dict[str, Any] | None,
) -> tuple[list[Any], dict[str, Any]]:
    report: dict[str, Any] = {
        "enabled": prices_document is not None,
        "snapshotCount": 0,
        "acceptedObservationCount": 0,
        "matchedWatches": 0,
        "skippedNonPln": [],
        "rejectedObservations": [],
        "needsReview": [],
        "unusedSnapshots": [],
    }
    if not prices_document:
        return watches, report

    entries = prices_document.get("prices")
    if not isinstance(entries, list):
        raise ValueError("Plik cen musi zawierać tablicę 'prices'.")

    report["snapshotCount"] = len(entries)

    watches_by_id: dict[str, list[int]] = defaultdict(list)
    for watch_idx, watch in enumerate(watches):
        if isinstance(watch, dict):
            wid = str(watch.get("id") or "").strip()
            if wid:
                watches_by_id[wid].append(watch_idx)

    grouped_observations: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for index, entry in enumerate(entries):
        ok, normalized_obs, issue = _validate_price_observation(
            index, entry, watches_by_id, watches
        )
        if not ok or normalized_obs is None:
            issue = issue or {"index": index, "reason": "invalid_observation"}
            if issue.get("reason") == "currency_skipped_for_price_estimate":
                report["skippedNonPln"].append(issue)
            elif issue.get("reason") == "unmatched_watch_id":
                report["unusedSnapshots"].append(issue)
                report["needsReview"].append(issue)
            else:
                report["rejectedObservations"].append(issue)
                report["needsReview"].append(issue)
            continue

        report["acceptedObservationCount"] += 1
        grouped_observations[normalized_obs["watchId"]].append(normalized_obs)

    updated_watches = [dict(w) if isinstance(w, dict) else w for w in watches]

    for watch_id, obs_list in grouped_observations.items():
        estimate, compat_price_type = _build_price_estimate(obs_list)
        if estimate is None or compat_price_type is None:
            continue

        watch_idx = watches_by_id[watch_id][0]
        watch_copy = updated_watches[watch_idx]
        if not isinstance(watch_copy, dict):
            continue

        watch_copy["priceEstimate"] = estimate
        watch_copy["pricePln"] = estimate["min"]
        watch_copy["price"] = estimate["min"]
        watch_copy["priceRange"] = {"min": estimate["min"], "max": estimate["max"]}
        watch_copy["priceType"] = compat_price_type
        if estimate.get("checkedAt"):
            watch_copy["priceUpdatedAt"] = estimate["checkedAt"]
        report["matchedWatches"] += 1

    return updated_watches, report

def _load_prices_document(path: Path | None) -> tuple[dict[str, Any] | None, str | None]:
    if path is None:
        return None, None
    if not path.exists():
        return None, f"Nie znaleziono pliku cen: {path}; pominięto nakładanie migawek."
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Niepoprawny plik cen: {path}")
    return data, None


def _add_issue(
    report: dict[str, Any],
    severity: str,
    code: str,
    message: str,
    **details: Any,
) -> None:
    issue = {"code": code, "message": message}
    issue.update(details)
    report[severity].append(issue)


def build_export(
    watches: list[Any],
    brand_document: dict[str, Any],
    chunk_size: int = MAX_CHUNK_SIZE,
) -> dict[str, Any]:
    if not isinstance(watches, list):
        raise ValueError("watches.json musi zawierać tablicę.")
    if not isinstance(brand_document, dict) or not isinstance(
        brand_document.get("brands"), list
    ):
        raise ValueError("brands.json musi zawierać tablicę 'brands'.")
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
        raise ValueError("Rozmiar porcji musi być liczbą całkowitą.")
    if not 1 <= chunk_size <= MAX_CHUNK_SIZE:
        raise ValueError(f"Rozmiar porcji musi mieścić się w zakresie 1-{MAX_CHUNK_SIZE}.")

    watches, enrichment_report = enrich_watches(watches)
    brands = brand_document["brands"]
    report: dict[str, Any] = {
        "enrichmentReport": enrichment_report,
        "watchCount": len(watches),
        "brandCount": len(brands),
        "chunkSizeLimit": MAX_CHUNK_SIZE,
        "missingFieldCounts": {},
        "errors": [],
        "warnings": [],
    }

    declared_count = brand_document.get("count")
    if declared_count != len(brands):
        _add_issue(
            report,
            "errors",
            "brand_count_mismatch",
            "Deklarowana liczba marek różni się od liczby wpisów.",
            declared=declared_count,
            actual=len(brands),
        )

    alias_map, alias_conflicts = build_brand_alias_map(brand_document)
    watches = normalize_watches_brands(watches, alias_map)
    for conflict in alias_conflicts:
        _add_issue(
            report,
            "errors",
            "duplicate_brand_alias",
            "Konflikt aliasu marki między dwoma wpisami w brands.json.",
            **conflict,
        )
    report["brandAliasConflicts"] = alias_conflicts

    normalized_brands: dict[str, list[dict[str, str]]] = defaultdict(list)
    exported_brands: list[dict[str, Any]] = []
    seen_brand_ids: set[str] = set()
    for brand_index, brand in enumerate(brands):
        if not isinstance(brand, dict):
            _add_issue(
                report,
                "errors",
                "invalid_brand_record",
                "Wpis marki nie jest obiektem.",
                recordIndex=brand_index,
            )
            continue

        brand_id = brand.get("id")
        name = brand.get("name")
        if not isinstance(brand_id, str) or not brand_id.strip():
            _add_issue(
                report,
                "errors",
                "missing_brand_id",
                "Marka nie ma poprawnego ID.",
                recordIndex=brand_index,
            )
            continue
        if brand_id in seen_brand_ids:
            _add_issue(
                report,
                "errors",
                "duplicate_brand_id",
                "Powtórzone ID marki; rekord pozostaje w eksporcie.",
                brandId=brand_id,
                recordIndex=brand_index,
            )
        seen_brand_ids.add(brand_id)

        if not isinstance(name, str) or not name.strip():
            _add_issue(
                report,
                "errors",
                "missing_brand_name",
                "Marka nie ma poprawnej nazwy.",
                brandId=brand_id,
                recordIndex=brand_index,
            )
            continue

        normalized_brands[normalize_name(name)].append(
            {"id": brand_id, "name": name}
        )
        exported_brands.append({"id": brand_id, "name": name})

    for key, matches in normalized_brands.items():
        if key and len(matches) > 1:
            _add_issue(
                report,
                "errors",
                "ambiguous_brand_name",
                "Kilka marek ma tę samą nazwę po normalizacji.",
                brandIds=[item["id"] for item in matches],
                names=[item["name"] for item in matches],
            )

    brand_label_counts: Counter[str] = Counter()
    brand_label_ids: dict[str, list[str]] = defaultdict(list)
    duplicate_id_indexes: dict[str, list[int]] = defaultdict(list)
    candidate_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_counts: Counter[str] = Counter()
    out_of_range_ids: list[str] = []

    for record_index, watch in enumerate(watches):
        if not isinstance(watch, dict):
            _add_issue(
                report,
                "errors",
                "invalid_watch_record",
                "Rekord zegarka nie jest obiektem; zachowano go w pliku pełnych danych.",
                recordIndex=record_index,
            )
            for field in MISSING_FIELDS:
                missing_counts[field] += 1
            continue

        for field in MISSING_FIELDS:
            if field not in watch or is_missing(watch[field]):
                missing_counts[field] += 1

        watch_id = watch.get("id")
        if not isinstance(watch_id, str) or not watch_id.strip():
            _add_issue(
                report,
                "errors",
                "missing_watch_id",
                "Zegarek nie ma poprawnego ID; rekord pozostaje w eksporcie.",
                recordIndex=record_index,
            )
            watch_id = None
        else:
            duplicate_id_indexes[watch_id].append(record_index)

        brand_name = watch.get("brand")
        if not isinstance(brand_name, str) or not brand_name.strip():
            _add_issue(
                report,
                "errors",
                "missing_watch_brand",
                "Zegarek nie ma poprawnej nazwy marki.",
                watchId=watch_id,
                recordIndex=record_index,
            )
            brand_name = None
        else:
            brand_label_counts[brand_name] += 1

        model = watch.get("model")
        if not isinstance(model, str) or not model.strip():
            _add_issue(
                report,
                "errors",
                "missing_watch_model",
                "Zegarek nie ma poprawnej nazwy modelu.",
                watchId=watch_id,
                recordIndex=record_index,
            )

        resolved_brand_id, _ = resolve_brand_alias(brand_name, alias_map)
        if brand_name and not resolved_brand_id:
            brand_label_ids[brand_name].append(watch_id or f"record:{record_index}")

        normalized_brand = normalize_name(brand_name)
        normalized_model = normalize_name(model)
        if normalized_brand and normalized_model:
            candidate_groups[f"{normalized_brand}|{normalized_model}"].append(
                {"id": watch_id, "brand": brand_name, "model": model}
            )

        price_range = watch.get("priceRange")
        price = watch.get("pricePln")
        if (
            isinstance(price_range, dict)
            and isinstance(price, (int, float))
            and not isinstance(price, bool)
            and isinstance(price_range.get("min"), (int, float))
            and isinstance(price_range.get("max"), (int, float))
            and not price_range["min"] <= price <= price_range["max"]
        ):
            out_of_range_ids.append(watch_id or f"record:{record_index}")

    for watch_id, indexes in duplicate_id_indexes.items():
        if len(indexes) > 1:
            _add_issue(
                report,
                "errors",
                "duplicate_watch_id",
                "Powtórzone ID zegarka; wszystkie rekordy pozostają w eksporcie.",
                watchId=watch_id,
                recordIndexes=indexes,
            )

    for brand_name, watch_ids in sorted(brand_label_ids.items()):
        normalized_brand = normalize_name(brand_name)
        matches = normalized_brands.get(normalized_brand, [])
        _add_issue(
            report,
            "errors",
            "unmatched_brand" if not matches else "ambiguous_watch_brand",
            "Marka zegarka nie ma jednoznacznego wpisu w katalogu marek.",
            brand=brand_name,
            watchIds=watch_ids,
        )

    for group in candidate_groups.values():
        if len(group) > 1:
            _add_issue(
                report,
                "warnings",
                "possible_duplicate_group",
                "Podobna znormalizowana marka i model; rekordów nie scalono.",
                brand=group[0]["brand"],
                model=group[0]["model"],
                watchIds=[item["id"] for item in group],
            )

    if out_of_range_ids:
        _add_issue(
            report,
            "warnings",
            "price_outside_range",
            "Cena pricePln znajduje się poza podanym priceRange.",
            watchIds=out_of_range_ids,
        )

    report["missingFieldCounts"] = dict(sorted(missing_counts.items()))
    report["uniqueWatchIdCount"] = len(duplicate_id_indexes)
    report["unmatchedBrandLabels"] = {
        name: count
        for name, count in sorted(brand_label_counts.items())
        if resolve_brand_alias(name, alias_map)[0] is None
    }

    chunk_records: list[dict[str, Any]] = []
    for start in range(0, len(watches), chunk_size):
        chunk_number = start // chunk_size + 1
        file_name = f"watches-{chunk_number:03d}.json"
        records = watches[start : start + chunk_size]
        chunk_records.append(
            {"file": file_name, "startIndex": start, "count": len(records), "records": records}
        )

    watch_chunks = {
        record_index: chunk["file"]
        for chunk in chunk_records
        for record_index in range(
            chunk["startIndex"], chunk["startIndex"] + chunk["count"]
        )
    }
    index_items: list[dict[str, Any]] = []
    facet_values: dict[str, set[str]] = {
        field: set() for field in ("brand", "category", "movement", "color", "strap", "priceType")
    }
    facet_values["condition"] = set()

    for record_index, watch in enumerate(watches):
        if not isinstance(watch, dict):
            index_items.append(
                {
                    "id": None,
                    "chunkFile": watch_chunks[record_index],
                    "recordIndex": record_index % chunk_size,
                }
            )
            continue

        brand_name = watch.get("brand")
        resolved_brand_id, canonical_brand_name = resolve_brand_alias(brand_name, alias_map)
        effective_brand = canonical_brand_name or brand_name
        item: dict[str, Any] = {
            "id": watch.get("id"),
            "brand": effective_brand,
            "brandId": resolved_brand_id,
            "model": watch.get("model"),
            "ref": watch.get("ref"),
            "searchText": normalize_search_text(
                effective_brand, watch.get("model"), watch.get("ref")
            ),
            "chunkFile": watch_chunks[record_index],
            "recordIndex": record_index % chunk_size,
        }
        for field in INDEX_FIELDS:
            value = watch.get(field)
            if field == "lowestNew" and isinstance(value, dict):
                # Lista ofert tylko w pełnych paczkach (modal), nie w lekkim
                # indeksie startowym, żeby go nie powiększać.
                value = {k: v for k, v in value.items() if k != "offers"}
            if field in {"limitedEdition", "limitedEditionCount"} and value is None:
                continue
            item[field] = value
            if field == "condition" and isinstance(value, list):
                facet_values[field].update(
                    entry for entry in value if isinstance(entry, str) and entry
                )
            elif field in facet_values and isinstance(value, str) and value:
                facet_values[field].add(value)
        if isinstance(effective_brand, str) and effective_brand:
            facet_values["brand"].add(effective_brand)
        index_items.append(item)

    index = {
        "schemaVersion": 1,
        "watchCount": len(watches),
        "chunkSizeLimit": MAX_CHUNK_SIZE,
        "brands": exported_brands,
        "facets": {
            field: sorted(values, key=str.casefold)
            for field, values in sorted(facet_values.items())
        },
        "chunks": [
            {"file": chunk["file"], "count": chunk["count"]}
            for chunk in chunk_records
        ],
        "items": index_items,
    }

    report["chunkCount"] = len(chunk_records)
    report["chunks"] = [
        {"file": chunk["file"], "count": chunk["count"]}
        for chunk in chunk_records
    ]
    return {"index": index, "chunks": chunk_records, "report": report}


def write_export(export: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    active_chunks = {chunk["file"] for chunk in export["chunks"]}
    for stale_chunk in output_dir.glob("watches-*.json"):
        if re.fullmatch(r"watches-\d+\.json", stale_chunk.name) and stale_chunk.name not in active_chunks:
            stale_chunk.unlink()
    for chunk in export["chunks"]:
        _write_json(output_dir / chunk["file"], chunk["records"])
    _write_json(output_dir / "search-index.json", export["index"])
    _write_json(output_dir / "validation-report.json", export["report"])


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _read_watch_list(path: Path, label: str) -> list[Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("watches"), list):
        return data["watches"]
    if not isinstance(data, list):
        raise ValueError(f"{label} musi zawierać tablicę rekordów.")
    return data


def _load_accepted_imports(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schemaVersion": 1, "records": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        raise ValueError(f"Niepoprawny plik zaakceptowanych importów: {path}")
    for index, entry in enumerate(data["records"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("watch"), dict):
            raise ValueError(
                f"Niepoprawny wpis zaakceptowanego importu pod indeksem {index}."
            )
    return data


def _accepted_watch_records(accepted_document: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {key: value for key, value in entry["watch"].items() if key != "_staging"}
        for entry in accepted_document["records"]
    ]


def _write_import_error(output_dir: Path, exc: Exception) -> None:
    _write_json(
        output_dir / "import-error-report.json",
        {
            "errors": [{"code": "import_error", "message": str(exc)}],
            "warnings": [],
        },
    )


def _print_stage_summary(staging: dict[str, Any], path: Path) -> int:
    statuses = Counter(
        entry.get("_staging", {}).get("status", "invalid")
        for entry in staging["records"]
    )
    print(
        f"Zapisano staging: {path} | "
        f"pending: {statuses['pending']}, needs_review: {statuses['needs_review']}, "
        f"odrzucone duplikaty: {statuses['rejected_duplicate']}, "
        f"niepoprawne: {statuses['rejected_invalid']}."
    )
    return 1 if staging["errors"] else 0


def apply_used_medians(watches, document):
    if not document:
        return watches, {"enabled": False, "matched": 0}
    entries = document.get("medians") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        raise ValueError("Plik median musi zawierać tablicę 'medians'.")
    by_id = {e.get("watchId"): e for e in entries if isinstance(e, dict)}
    matched = 0
    out = []
    for w in watches:
        if isinstance(w, dict) and w.get("id") in by_id:
            w = dict(w)
            e = by_id[w["id"]]
            w["usedMedian"] = {k: e.get(k) for k in ("status","medianPln","q1Pln","q3Pln","offerCount","checkedAt","sources","ref") if e.get(k) is not None}
            matched += 1
        out.append(w)
    return out, {"enabled": True, "matched": matched, "entries": len(entries)}


def apply_lowest_new(watches, document):
    if not document:
        return watches, {"enabled": False, "matched": 0}
    entries = document.get("entries") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        raise ValueError("Plik najniższych cen musi zawierać tablicę 'entries'.")
    by_id = {e.get("watchId"): e for e in entries if isinstance(e, dict)}
    matched = 0
    out = []
    for w in watches:
        if isinstance(w, dict) and w.get("id") in by_id:
            w = dict(w)
            e = by_id[w["id"]]
            offers = sorted(
                (o for o in e.get("offers", []) if isinstance(o, dict) and o.get("pricePln")),
                key=lambda o: o["pricePln"],
            )
            lowest = offers[0] if offers else None
            w["lowestNew"] = {
                "status": "found" if lowest else "none",
                "checkedAt": e.get("checkedAt"),
                "ref": e.get("ref"),
                "offerCount": len(offers),
                "lowest": ({k: lowest.get(k) for k in ("shop", "pricePln", "url", "availability") if lowest.get(k) is not None} if lowest else None),
                # Wszystkie zweryfikowane oferty, nie tylko najtańsza:
                # modal pokazuje je jako zwartą listę sklepów z cenami.
                # Jedna oferta jest już w "lowest"; listę dokładamy tylko,
                # gdy jest co porównywać.
                **({"offers": [
                    {k: o.get(k) for k, v in o.items()
                     if k in ("shop", "pricePln", "url", "availability") and v is not None}
                    for o in offers
                ]} if len(offers) > 1 else {}),
            }
            matched += 1
        out.append(w)
    return out, {"enabled": True, "matched": matched, "entries": len(entries)}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generuje lekki indeks zegarków i pełne dane w porcjach JSON."
    )
    parser.add_argument("--watches", type=Path, default=ROOT_DIR / "watches.json")
    parser.add_argument("--brands", type=Path, default=ROOT_DIR / "data/brands.json")
    parser.add_argument(
        "--prices-file",
        type=Path,
        default=ROOT_DIR / "data/prices.json",
        help="Opcjonalny plik migawek cenowych JSON (domyślnie: data/prices.json).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT_DIR / "data/generated-watch-catalog",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=MAX_CHUNK_SIZE,
        help=f"Maksymalnie {MAX_CHUNK_SIZE} zegarków w pliku (domyślnie: {MAX_CHUNK_SIZE}).",
    )
    import_mode = parser.add_mutually_exclusive_group()
    import_mode.add_argument(
        "--stage-import",
        help="Lokalny plik albo URL JSON/CSV do przygotowania batcha w stagingu.",
    )
    import_mode.add_argument(
        "--accept-staged",
        action="store_true",
        help="Zaakceptuj pending; needs_review wymaga osobnego --approve-id.",
    )
    parser.add_argument(
        "--source",
        help="Etykieta źródła zapisana przy każdym rekordzie stagingowym.",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "json", "csv", "timepiecepedia-csv"),
        default="auto",
        help="Format wejściowy; auto rozpoznaje JSON/CSV, a timepiecepedia-csv mapuje oficjalny schemat Timepiecepedia.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Maksymalna liczba nieprzetworzonych rekordów wybranych do stagingu, rotacyjnie po markach.",
    )
    parser.add_argument(
        "--field-map-file",
        type=Path,
        help="Opcjonalny JSON mapujący pola docelowe na nagłówki kolumn CSV.",
    )
    parser.add_argument(
        "--staging-file",
        type=Path,
        help="Plik stagingowy; domyślnie <output-dir>/staged-imports.json.",
    )
    parser.add_argument(
        "--accepted-imports-file",
        type=Path,
        help="Trwały rejestr zaakceptowanych importów; domyślnie <output-dir>/accepted-imports.json.",
    )
    parser.add_argument(
        "--approve-id",
        action="append",
        default=[],
        help="Jawnie zaakceptuj rekord needs_review o podanym ID; można podać wielokrotnie.",
    )
    parser.add_argument(
        "--replace-staging",
        action="store_true",
        help="Pozwól nadpisać istniejący plik stagingowy podczas nowego importu.",
    )
    args = parser.parse_args()

    try:
        watches = _read_watch_list(args.watches, "watches.json")
        brand_document = json.loads(args.brands.read_text(encoding="utf-8"))
        accepted_path = args.accepted_imports_file or (
            args.output_dir / "accepted-imports.json"
        )
        staging_path = args.staging_file or (args.output_dir / "staged-imports.json")
        accepted_document = _load_accepted_imports(accepted_path)
        accepted_watches = _accepted_watch_records(accepted_document)
        alias_map, _ = build_brand_alias_map(brand_document)

        if args.stage_import:
            if isinstance(args.batch_size, bool) or not 1 <= args.batch_size <= MAX_BATCH_SIZE:
                raise ValueError(f"Rozmiar batcha musi mieścić się w zakresie 1-{MAX_BATCH_SIZE}.")
            source_url = urlparse(args.stage_import)
            if not source_url.scheme and Path(args.stage_import).resolve() == staging_path.resolve():
                raise ValueError("Plik wejściowy i plik stagingowy nie mogą być tym samym plikiem.")
            if staging_path.exists() and not args.replace_staging:
                raise ValueError(
                    f"Plik stagingowy już istnieje: {staging_path}. "
                    "Użyj innej ścieżki lub jawnie podaj --replace-staging."
                )
            incoming, resolved_format, source_label = _load_import_source(
                args.stage_import,
                args.input_format,
                args.field_map_file,
            )
            seen_ids, seen_urls, seen_brand_refs = _processed_source_keys(
                accepted_document,
                args.output_dir,
                staging_path if args.replace_staging else Path("__no_current_staging__"),
            )
            selected, skipped_before_batch = _select_batch(
                incoming,
                args.batch_size,
                seen_ids,
                seen_urls,
                seen_brand_refs,
            )
            selected = normalize_watches_brands(selected, alias_map)
            staging = stage_import_records(
                selected,
                watches + accepted_watches,
                args.source or source_label,
            )
            staging["batch"] = {
                "requestedSize": args.batch_size,
                "sourceRecordCount": len(incoming),
                "skippedPreviouslyProcessed": skipped_before_batch,
                "selectedRecordCount": len(selected),
                "inputFormat": resolved_format,
            }
            _write_json(staging_path, staging)
            return _print_stage_summary(staging, staging_path)

        import_summary = None
        staging_to_write: dict[str, Any] | None = None
        accepted_to_write: dict[str, Any] | None = None
        brands_to_write: dict[str, Any] | None = None
        if args.accept_staged:
            if not staging_path.exists():
                raise ValueError(f"Nie znaleziono pliku stagingowego: {staging_path}")
            staging = json.loads(staging_path.read_text(encoding="utf-8"))
            if not isinstance(staging, dict) or not isinstance(staging.get("records"), list):
                raise ValueError(f"Niepoprawny plik stagingowy: {staging_path}")
            accepted_document, staging, import_summary = accept_staged_records(
                staging,
                watches,
                accepted_document,
                approve_ids=set(args.approve_id),
            )
            brands_to_write = _update_brand_registry(
                brand_document,
                _accepted_watch_records(accepted_document),
            )
            accepted_to_write = accepted_document
            staging_to_write = staging
            brand_document = brands_to_write
            alias_map, _ = build_brand_alias_map(brand_document)

        normalized_watches = normalize_watches_brands(watches, alias_map)
        normalized_accepted = normalize_watches_brands(
            _accepted_watch_records(accepted_document), alias_map
        )

        prices_document, price_warning = _load_prices_document(args.prices_file)
        merged_watches, price_report = apply_price_snapshots(
            normalized_watches + normalized_accepted,
            prices_document,
        )
        medians_path = ROOT_DIR / "data/used-medians.json"
        medians_document = json.loads(medians_path.read_text(encoding="utf-8")) if medians_path.exists() else None
        merged_watches, median_report = apply_used_medians(merged_watches, medians_document)
        lowest_path = ROOT_DIR / "data/lowest-new.json"
        lowest_document = json.loads(lowest_path.read_text(encoding="utf-8")) if lowest_path.exists() else None
        merged_watches, lowest_report = apply_lowest_new(merged_watches, lowest_document)

        export = build_export(
            merged_watches,
            brand_document,
            args.chunk_size,
        )
        export["report"]["priceSnapshotReport"] = price_report
        export["report"]["usedMedianReport"] = median_report
        export["report"]["lowestNewReport"] = lowest_report
        if price_warning:
            _add_issue(
                export["report"],
                "warnings",
                "missing_prices_file",
                price_warning,
                pricesFile=str(args.prices_file),
            )
        if import_summary is not None:
            export["report"]["importAcceptance"] = import_summary
            for issue in staging.get("errors", []):
                export["report"]["errors"].append(issue)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _write_import_error(args.output_dir, exc)
        print(f"Błąd wejścia: {exc}", file=sys.stderr)
        return 1

    write_export(export, args.output_dir)
    if accepted_to_write is not None and staging_to_write is not None and brands_to_write is not None:
        _write_json(accepted_path, accepted_to_write)
        _write_json(staging_path, staging_to_write)
        _write_json(args.brands, brands_to_write)
    error_count = len(export["report"]["errors"])
    warning_count = len(export["report"]["warnings"])
    print(
        f"Zapisano {export['report']['watchCount']} zegarków w "
        f"{export['report']['chunkCount']} plikach; błędy: {error_count}, "
        f"ostrzeżenia: {warning_count}."
    )
    print(f"Raport: {args.output_dir / 'validation-report.json'}")
    return 1 if error_count else 0


if __name__ == "__main__":
    raise SystemExit(main())