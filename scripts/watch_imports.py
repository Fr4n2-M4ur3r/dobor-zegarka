from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any


STAGING_KEY = "_staging"


def normalize_name(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _clean_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != STAGING_KEY}


def _diameter(record: dict[str, Any]) -> Any:
    value = record.get("diameterMm")
    return record.get("caseDiameterMm") if value is None else value


def _lug_to_lug(record: dict[str, Any]) -> Any:
    value = record.get("lugToLugMm")
    return record.get("lugToLugEstimatedMm") if value is None else value


def _dimension_match(candidate: dict[str, Any], existing: dict[str, Any]) -> str:
    candidate_diameter = _diameter(candidate)
    existing_diameter = _diameter(existing)
    candidate_thickness = candidate.get("thicknessMm")
    existing_thickness = existing.get("thicknessMm")
    if any(
        value is None
        for value in (
            candidate_diameter,
            existing_diameter,
            candidate_thickness,
            existing_thickness,
        )
    ):
        return "incomplete"
    if candidate_diameter != existing_diameter or candidate_thickness != existing_thickness:
        return "different"

    candidate_lug = _lug_to_lug(candidate)
    existing_lug = _lug_to_lug(existing)
    if candidate_lug is not None and existing_lug is not None:
        if candidate_lug != existing_lug:
            return "different"
    return "same"


def classify_import_record(
    candidate: dict[str, Any], existing_watches: list[dict[str, Any]]
) -> dict[str, Any]:
    candidate_id = candidate.get("id")
    brand_key = normalize_name(candidate.get("brand"))
    model_key = normalize_name(candidate.get("model"))
    ref_key = normalize_name(candidate.get("ref"))

    if not isinstance(candidate_id, str) or not candidate_id.strip():
        return {"status": "rejected_invalid", "reason": "missing_id", "matchIds": []}
    if not brand_key or not model_key:
        return {
            "status": "rejected_invalid",
            "reason": "missing_brand_or_model",
            "matchIds": [],
        }

    same_id = [
        watch
        for watch in existing_watches
        if isinstance(watch, dict) and watch.get("id") == candidate_id
    ]
    if same_id:
        return {
            "status": "rejected_duplicate",
            "reason": "id_already_exists",
            "matchIds": [watch.get("id") for watch in same_id],
        }

    ref_matches = [
        watch
        for watch in existing_watches
        if isinstance(watch, dict)
        and normalize_name(watch.get("brand")) == brand_key
        and ref_key
        and normalize_name(watch.get("ref")) == ref_key
    ]
    if ref_matches:
        return {
            "status": "rejected_duplicate",
            "reason": "brand_and_reference_match",
            "matchIds": [watch.get("id") for watch in ref_matches],
        }

    possible_matches: list[dict[str, Any]] = []
    for watch in existing_watches:
        if not isinstance(watch, dict):
            continue
        if normalize_name(watch.get("brand")) != brand_key:
            continue
        if normalize_name(watch.get("model")) != model_key:
            continue

        candidate_color = normalize_name(candidate.get("color"))
        existing_color = normalize_name(watch.get("color"))
        if candidate_color and existing_color and candidate_color != existing_color:
            continue

        dimensions = _dimension_match(candidate, watch)
        existing_ref = normalize_name(watch.get("ref"))
        if not ref_key and not existing_ref and candidate_color and candidate_color == existing_color:
            if dimensions == "same":
                return {
                    "status": "rejected_duplicate",
                    "reason": "brand_model_color_dimensions_match",
                    "matchIds": [watch.get("id")],
                }

        possible_matches.append(watch)

    if possible_matches:
        return {
            "status": "needs_review",
            "reason": "similar_brand_model_variant_or_incomplete_dimensions",
            "matchIds": [watch.get("id") for watch in possible_matches],
        }

    return {"status": "pending", "reason": "no_match", "matchIds": []}


def stage_import_records(
    new_records: list[Any],
    existing_watches: list[dict[str, Any]],
    source: str,
    staged_at: str | None = None,
) -> dict[str, Any]:
    timestamp = staged_at or datetime.now(timezone.utc).isoformat()
    document: dict[str, Any] = {
        "schemaVersion": 1,
        "source": {"file": source, "stagedAt": timestamp},
        "baseWatchCount": len(existing_watches),
        "records": [],
        "errors": [],
    }
    comparison_set = [
        _clean_record(watch)
        for watch in existing_watches
        if isinstance(watch, dict)
    ]

    for record_index, new_record in enumerate(new_records):
        if not isinstance(new_record, dict):
            document["errors"].append(
                {
                    "code": "invalid_import_record",
                    "recordIndex": record_index,
                    "message": "Rekord wejściowy nie jest obiektem.",
                }
            )
            continue

        record = _clean_record(new_record)
        match = classify_import_record(record, comparison_set)
        record[STAGING_KEY] = {
            **match,
            "source": document["source"],
            "stagedAt": timestamp,
        }
        document["records"].append(record)
        if match["status"] not in {"rejected_invalid", "rejected_duplicate"}:
            comparison_set.append(_clean_record(record))

    return document


ACCEPTANCE_COMPLETENESS_FIELDS = (
    "ref",
    "caliberType",
    "caseMaterial",
    "diameterMm",
    "waterResistanceM",
    "productionYear",
    "sourceUrl",
)


def select_pending_ids(
    staging_document: dict[str, Any], batch_size: int
) -> list[str]:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("Rozmiar akceptacji musi być dodatnią liczbą całkowitą.")

    by_brand: dict[str, list[tuple[int, int, str]]] = {}
    for record_index, record in enumerate(staging_document.get("records", [])):
        if not isinstance(record, dict):
            continue
        metadata = record.get(STAGING_KEY)
        watch_id = record.get("id")
        if (
            not isinstance(metadata, dict)
            or metadata.get("status") != "pending"
            or not isinstance(watch_id, str)
            or not watch_id.strip()
        ):
            continue

        completeness = sum(
            not is_missing(record.get(field)) for field in ACCEPTANCE_COMPLETENESS_FIELDS
        )
        brand_key = normalize_name(record.get("brand")) or f"record-{record_index}"
        by_brand.setdefault(brand_key, []).append(
            (completeness, record_index, watch_id)
        )

    for records in by_brand.values():
        records.sort(key=lambda item: (-item[0], item[1], item[2]))

    selected: list[str] = []
    positions = {brand: 0 for brand in by_brand}
    while len(selected) < batch_size:
        added = False
        for brand in sorted(by_brand):
            position = positions[brand]
            if position >= len(by_brand[brand]):
                continue
            selected.append(by_brand[brand][position][2])
            positions[brand] += 1
            added = True
            if len(selected) == batch_size:
                break
        if not added:
            break
    return selected


def accept_staged_records(
    staging_document: dict[str, Any],
    existing_watches: list[dict[str, Any]],
    accepted_document: dict[str, Any],
    approve_ids: set[str] | None = None,
    accept_ids: set[str] | None = None,
    accepted_at: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    approve_ids = approve_ids or set()
    timestamp = accepted_at or datetime.now(timezone.utc).isoformat()
    accepted = list(accepted_document.get("records", []))
    current_watches = [
        _clean_record(watch)
        for watch in existing_watches
        if isinstance(watch, dict)
    ]
    current_watches.extend(
        _clean_record(entry["watch"])
        for entry in accepted
        if isinstance(entry, dict) and isinstance(entry.get("watch"), dict)
    )
    accepted_ids: set[str] = set()
    summary = {
        "acceptedIds": [],
        "rejectedDuplicateIds": [],
        "needsReviewIds": [],
        "invalidIds": [],
        "unusedApprovalIds": [],
        "deferredIds": [],
        "unusedAcceptIds": [],
    }
    records = staging_document.get("records", [])

    for record in records:
        if not isinstance(record, dict):
            continue
        metadata = record.get(STAGING_KEY)
        if not isinstance(metadata, dict):
            continue
        previous_status = metadata.get("status")
        if previous_status in {"accepted", "rejected_duplicate", "rejected_invalid"}:
            continue

        watch = _clean_record(record)
        watch_id = watch.get("id")
        if not isinstance(watch_id, str) or not watch_id.strip():
            metadata.update(status="rejected_invalid", reason="missing_id")
            summary["invalidIds"].append(watch_id)
            continue

        if (
            previous_status == "pending"
            and accept_ids is not None
            and watch_id not in accept_ids
        ):
            summary["deferredIds"].append(watch_id)
            continue

        match = classify_import_record(watch, current_watches)
        if match["status"] == "rejected_duplicate":
            metadata.update(match)
            summary["rejectedDuplicateIds"].append(watch_id)
            continue
        if match["status"] == "rejected_invalid":
            metadata.update(match)
            summary["invalidIds"].append(watch_id)
            continue

        requires_review = (
            previous_status == "needs_review" or match["status"] == "needs_review"
        )
        if requires_review and watch_id not in approve_ids:
            metadata.update(
                status="needs_review",
                reason=match["reason"],
                matchIds=match["matchIds"],
            )
            summary["needsReviewIds"].append(watch_id)
            continue

        metadata.update(
            status="accepted",
            acceptedAt=timestamp,
            manuallyApproved=requires_review,
        )
        source = metadata.get("source", staging_document.get("source", {}))
        accepted.append(
            {"watch": watch, "source": source, "acceptedAt": timestamp}
        )
        current_watches.append(watch)
        accepted_ids.add(watch_id)
        summary["acceptedIds"].append(watch_id)

    summary["unusedApprovalIds"] = sorted(approve_ids - accepted_ids)
    if accept_ids is not None:
        summary["unusedAcceptIds"] = sorted(accept_ids - accepted_ids)
    if summary["unusedApprovalIds"]:
        staging_document.setdefault("errors", []).append(
            {
                "code": "unused_approval_id",
                "watchIds": summary["unusedApprovalIds"],
                "message": "Wskazane ID nie zostały zaakceptowane; sprawdź ich status w stagingu.",
            }
        )

    updated_accepted = {
        "schemaVersion": 1,
        "records": accepted,
    }
    staging_document["lastAcceptance"] = {
        "acceptedAt": timestamp,
        "summary": summary,
    }
    return updated_accepted, staging_document, summary