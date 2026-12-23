#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import email.utils
import io
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image, ImageOps

IMAGEKIT_UPLOAD_URL = "https://upload.imagekit.io/api/v1/files/upload"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
TARGET_SIZE = (400, 400)
REMOTE_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
WIKIMEDIA_MIN_DELAY = 1.0
WIKIMEDIA_MAX_RETRIES = 4
DEFAULT_WEBSITE_CACHE = Path.home() / ".cache" / "dobor-zegarka" / "official_websites.json"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
WIKIDATA_USER_AGENT = (
    "DoborZegarkaBrandImageUploader/1.1 "
    "(https://github.com/Fr4n2-M4ur3r/dobor-zegarka; official watch brand website lookup)"
)
MANIFEST_FIELDS = [
    "id",
    "brand",
    "website_url",
    "source_url",
    "status",
    "imagekit_file_id",
    "imagekit_url",
    "width",
    "height",
    "format",
    "imagekit_response",
    "error",
]


class WikimediaRateLimitError(requests.HTTPError):
    pass


class WebsiteCacheError(RuntimeError):
    pass


def is_wikimedia_url(url: str) -> bool:
    hostname = (urlparse(url).hostname or "").lower()
    return any(
        hostname == domain or hostname.endswith(f".{domain}")
        for domain in ("wikidata.org", "wikipedia.org", "wikimedia.org")
    )


def retry_after_seconds(response: requests.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())


class ThrottledSession(requests.Session):
    def __init__(self, delay: float) -> None:
        super().__init__()
        self.delay = delay
        self.last_request_at: float | None = None
        self.last_wikimedia_request_at: float | None = None

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        is_wikimedia = is_wikimedia_url(url)
        for retry_number in range(WIKIMEDIA_MAX_RETRIES + 1):
            now = time.monotonic()
            waits = [
                self.last_request_at + self.delay - now
                if self.last_request_at is not None
                else 0.0
            ]
            if is_wikimedia and self.last_wikimedia_request_at is not None:
                waits.append(
                    self.last_wikimedia_request_at + WIKIMEDIA_MIN_DELAY - now
                )
            wait = max(waits)
            if wait > 0:
                time.sleep(wait)

            request_at = time.monotonic()
            self.last_request_at = request_at
            if is_wikimedia:
                self.last_wikimedia_request_at = request_at
            response = super().request(method, url, **kwargs)
            if not is_wikimedia or response.status_code != 429:
                return response
            if retry_number == WIKIMEDIA_MAX_RETRIES:
                raise WikimediaRateLimitError(
                    f"Wikimedia API returned HTTP 429 after "
                    f"{WIKIMEDIA_MAX_RETRIES + 1} attempts for {url}.",
                    response=response,
                )

            retry_after = retry_after_seconds(response)
            backoff = retry_after if retry_after is not None else 2**retry_number
            response.close()
            time.sleep(backoff)

        raise RuntimeError("Wikimedia retry loop exited unexpectedly.")


def load_brands(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    brands = data.get("brands") if isinstance(data, dict) else None
    if not isinstance(brands, list):
        raise ValueError(f"{path} musi zawierać obiekt z tablicą 'brands'.")

    result: dict[str, str] = {}
    for brand in brands:
        if isinstance(brand, dict) and brand.get("id") and brand.get("name"):
            result[str(brand["id"])] = str(brand["name"])
    return result


def create_manifest(path: Path, brands: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for brand_id, name in brands.items():
            writer.writerow(
                {
                    "id": brand_id,
                    "brand": name,
                    "website_url": "",
                    "source_url": "",
                    "status": "",
                }
            )


def load_manifest(path: Path, brands: dict[str, str]) -> tuple[list[dict[str, str]], list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or "id" not in reader.fieldnames or "source_url" not in reader.fieldnames:
            raise ValueError(f"{path} musi zawierać kolumny 'id' i 'source_url'.")

        fields = list(dict.fromkeys([*reader.fieldnames, *MANIFEST_FIELDS]))
        rows: list[dict[str, str]] = []
        seen: set[str] = set()
        for line_number, source_row in enumerate(reader, start=2):
            row = {field: (source_row.get(field) or "").strip() for field in fields}
            brand_id = row["id"]
            if not brand_id:
                raise ValueError(f"{path}:{line_number}: brak id producenta.")
            if brand_id in seen:
                raise ValueError(f"{path}:{line_number}: zduplikowane id producenta '{brand_id}'.")
            if brand_id not in brands:
                raise ValueError(f"{path}:{line_number}: nieznane id producenta '{brand_id}'.")
            seen.add(brand_id)
            row["brand"] = row.get("brand") or brands[brand_id]
            rows.append(row)
    return rows, fields


def save_manifest(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    temp_path = path.with_name(f"{path.name}.tmp")
    with temp_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp_path.replace(path)


def download_image(url: str, session: requests.Session, timeout: int = 30) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("source_url musi być adresem HTTP lub HTTPS.")

    response = session.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    content_type = (response.headers.get("Content-Type") or "").lower()
    if "text/html" in content_type:
        raise ValueError("Adres zwrócił stronę HTML zamiast zdjęcia.")
    return response.content


def normalize_label(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", normalized).strip()


def search_terms(brand: str) -> list[str]:
    ascii_name = unicodedata.normalize("NFKD", brand)
    ascii_name = "".join(char for char in ascii_name if not unicodedata.combining(char))
    plain_name = re.sub(r"[^a-zA-Z0-9]+", " ", ascii_name).strip()
    compact_name = re.sub(r"[^a-zA-Z0-9]", "", ascii_name)
    return list(dict.fromkeys(term for term in (brand, plain_name, compact_name) if term))


def result_aliases(result: dict[str, Any]) -> list[str]:
    aliases = result.get("aliases", [])
    if not isinstance(aliases, list):
        return []
    return [
        alias if isinstance(alias, str) else str(alias.get("value", ""))
        for alias in aliases
        if isinstance(alias, str) or isinstance(alias, dict)
    ]


def brand_name_matches(brand: str, names: list[str]) -> bool:
    target_tokens = set(normalize_label(brand).split())
    target = " ".join(sorted(target_tokens))
    for name in names:
        name_tokens = set(normalize_label(name).split())
        if not name_tokens:
            continue
        normalized_name = " ".join(sorted(name_tokens))
        shared = len(target_tokens & name_tokens)
        if normalized_name == target or (
            target_tokens <= name_tokens
            and all(len(token) >= 3 for token in target_tokens)
        ) or (
            target_tokens and shared / max(len(target_tokens), len(name_tokens)) >= 0.6
        ):
            return True
    return False


def wikidata_entity(entity_id: str, session: requests.Session) -> dict[str, Any]:
    response = session.get(
        f"https://www.wikidata.org/wiki/Special:EntityData/{entity_id}.json",
        headers={"User-Agent": WIKIDATA_USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    entities = response.json().get("entities", {})
    entity = entities.get(entity_id)
    if not isinstance(entity, dict):
        raise ValueError(f"Nie znaleziono danych Wikidata dla {entity_id}.")
    return entity


def claim_entity_ids(entity: dict[str, Any]) -> list[str]:
    claims = entity.get("claims", {})
    ids: list[str] = []
    if not isinstance(claims, dict):
        return ids
    for property_id in ("P31", "P452", "P1056"):
        for statement in claims.get(property_id, []):
            value = (
                statement.get("mainsnak", {})
                .get("datavalue", {})
                .get("value", {})
                .get("id")
            )
            if isinstance(value, str) and value.startswith("Q"):
                ids.append(value)
    return list(dict.fromkeys(ids))


def is_watch_manufacturer(
    entity: dict[str, Any],
    session: requests.Session,
) -> bool:
    descriptions = entity.get("descriptions", {})
    description_text = " ".join(
        str(value.get("value", "")) if isinstance(value, dict) else str(value)
        for value in descriptions.values()
    ) if isinstance(descriptions, dict) else ""
    aliases = entity.get("aliases", {})
    alias_text = " ".join(
        str(alias.get("value", ""))
        for values in aliases.values()
        if isinstance(values, list)
        for alias in values
        if isinstance(alias, dict)
    ) if isinstance(aliases, dict) else ""
    if re.search(
        r"\b(watchmakers?|watch manufacturers?|watch brands?|watchmaking|"
        r"manufacturers? of watches|makers? of watches|horology|horlogerie)\b",
        f"{description_text} {alias_text}",
        re.IGNORECASE,
    ):
        return True

    related_ids = claim_entity_ids(entity)
    if not related_ids:
        return False
    response = session.get(
        WIKIDATA_API_URL,
        params={
            "action": "wbgetentities",
            "ids": "|".join(related_ids),
            "props": "labels",
            "languages": "en",
            "format": "json",
        },
        headers={"User-Agent": WIKIDATA_USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    related = response.json().get("entities", {})
    evidence: list[str] = []
    for entity_id in related_ids:
        labels = related.get(entity_id, {}).get("labels", {})
        label = labels.get("en", {}).get("value") if isinstance(labels, dict) else None
        if isinstance(label, str):
            evidence.append(label)
    return any(
        re.search(r"\b(watch|watches|watchmaking|watchmaker|timepiece|horology)\b", label, re.I)
        for label in evidence
    )


def wikidata_websites(entity: dict[str, Any]) -> list[str]:
    claims = entity.get("claims", {})
    statements = claims.get("P856", []) if isinstance(claims, dict) else []
    websites: list[str] = []
    for statement in statements:
        website = (
            statement.get("mainsnak", {})
            .get("datavalue", {})
            .get("value")
        )
        if isinstance(website, str):
            try:
                websites.append(validate_website_url(website))
            except ValueError:
                continue
    return websites


class InfoboxWebsiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_infobox = False
        self.table_depth = 0
        self.row: list[tuple[str, list[str]]] | None = None
        self.cell_tag: str | None = None
        self.cell_text: list[str] = []
        self.cell_links: list[str] = []
        self.websites: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value for key, value in attrs}
        if tag == "table":
            if not self.in_infobox and "infobox" in (attributes.get("class") or "").split():
                self.in_infobox = True
                self.table_depth = 1
            elif self.in_infobox:
                self.table_depth += 1
        elif self.in_infobox and tag == "tr":
            self.row = []
        elif self.row is not None and tag in ("th", "td"):
            self.cell_tag = tag
            self.cell_text = []
            self.cell_links = []
        elif self.cell_tag is not None and tag == "a":
            href = attributes.get("href")
            if href:
                self.cell_links.append(href)

    def handle_data(self, data: str) -> None:
        if self.cell_tag is not None:
            self.cell_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("th", "td") and self.cell_tag == tag and self.row is not None:
            self.row.append((" ".join(self.cell_text).strip(), self.cell_links))
            self.cell_tag = None
        elif tag == "tr" and self.row is not None:
            label = normalize_label(self.row[0][0]) if self.row else ""
            if label in {"website", "official website"}:
                for _, links in self.row[1:]:
                    self.websites.extend(links)
            self.row = None
        elif tag == "table" and self.in_infobox:
            self.table_depth -= 1
            if self.table_depth == 0:
                self.in_infobox = False


def find_wikipedia_official_website(
    brand: str,
    session: requests.Session,
) -> str:
    article_titles: list[str] = []
    errors: list[str] = []
    rate_limit_error: WikimediaRateLimitError | None = None
    for term in search_terms(brand):
        try:
            response = session.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": term,
                    "srlimit": 5,
                    "format": "json",
                },
                headers={"User-Agent": WIKIDATA_USER_AGENT},
                timeout=20,
            )
            response.raise_for_status()
            results = response.json().get("query", {}).get("search", [])
            for result in results:
                title = result.get("title")
                if (
                    isinstance(title, str)
                    and brand_name_matches(brand, [title])
                    and title not in article_titles
                ):
                    article_titles.append(title)
        except WikimediaRateLimitError as exc:
            rate_limit_error = exc
            break
        except (requests.RequestException, ValueError) as exc:
            errors.append(str(exc))

    for title in article_titles[:10]:
        try:
            response = session.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "parse",
                    "page": title,
                    "prop": "text",
                    "format": "json",
                },
                headers={"User-Agent": WIKIDATA_USER_AGENT},
                timeout=20,
            )
            response.raise_for_status()
            html = response.json().get("parse", {}).get("text", {}).get("*", "")
            parser = InfoboxWebsiteParser()
            parser.feed(html)
            for website in parser.websites:
                absolute_url = urljoin("https://en.wikipedia.org/", website)
                try:
                    parsed = urlparse(validate_website_url(absolute_url))
                except ValueError:
                    continue
                if not (parsed.hostname or "").endswith(("wikipedia.org", "wikimedia.org")):
                    return absolute_url
        except WikimediaRateLimitError as exc:
            rate_limit_error = exc
            break
        except (requests.RequestException, ValueError) as exc:
            errors.append(str(exc))
    if rate_limit_error is not None:
        raise rate_limit_error
    if errors and not article_titles:
        raise ValueError(f"Nie udało się przeszukać Wikipedii: {errors[-1]}")
    detail = errors[-1] if errors else "artykuł nie zawiera oficjalnej strony w infoboxie"
    raise ValueError(f"Nie znaleziono oficjalnej strony w infoboxie Wikipedii dla {brand}: {detail}.")


def validate_website_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Nieprawidłowy adres oficjalnej strony: {url}")
    return url


def load_website_cache(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Nie można odczytać cache stron {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"Cache stron {path} musi być obiektem JSON.")

    cache: dict[str, str] = {}
    for brand, website in payload.items():
        if not isinstance(brand, str) or not isinstance(website, str):
            raise ValueError(f"Nieprawidłowy wpis w cache stron {path}.")
        cache[normalize_label(brand)] = validate_website_url(website)
    return cache


def save_website_cache(path: Path, cache: dict[str, str]) -> None:
    temp_path = path.with_name(f"{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp_path.replace(path)
    except OSError as exc:
        raise WebsiteCacheError(f"Nie można zapisać cache stron {path}: {exc}") from exc


def find_official_website(
    brand: str,
    session: requests.Session,
    website_cache: dict[str, str] | None = None,
) -> str:
    cache_key = normalize_label(brand)
    if website_cache is not None and cache_key in website_cache:
        return validate_website_url(website_cache[cache_key])

    candidates: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    rate_limit_error: WikimediaRateLimitError | None = None
    for term in search_terms(brand):
        try:
            response = session.get(
                WIKIDATA_API_URL,
                params={
                    "action": "wbsearchentities",
                    "search": term,
                    "language": "en",
                    "format": "json",
                    "type": "item",
                    "limit": 10,
                },
                headers={"User-Agent": WIKIDATA_USER_AGENT},
                timeout=20,
            )
            response.raise_for_status()
            for result in response.json().get("search", []):
                entity_id = result.get("id")
                if isinstance(entity_id, str) and entity_id.startswith("Q"):
                    candidates.setdefault(entity_id, result)
        except WikimediaRateLimitError as exc:
            rate_limit_error = exc
            break
        except (requests.RequestException, ValueError) as exc:
            errors.append(str(exc))

    for entity_id, result in candidates.items():
        try:
            entity = wikidata_entity(entity_id, session)
            labels = entity.get("labels", {})
            names = [
                str(value.get("value", ""))
                for value in labels.values()
                if isinstance(value, dict)
            ] if isinstance(labels, dict) else []
            aliases = entity.get("aliases", {})
            if isinstance(aliases, dict):
                names.extend(
                    str(alias.get("value", ""))
                    for values in aliases.values()
                    if isinstance(values, list)
                    for alias in values
                    if isinstance(alias, dict)
                )
            names.extend(result_aliases(result))
            names.extend(
                str(result.get(key, ""))
                for key in ("label",)
                if result.get(key)
            )
            if not brand_name_matches(brand, names):
                continue
            if not is_watch_manufacturer(entity, session):
                continue
            for website in wikidata_websites(entity):
                if website_cache is not None:
                    website_cache[cache_key] = website
                return website
        except WikimediaRateLimitError as exc:
            rate_limit_error = exc
            break
        except (requests.RequestException, ValueError) as exc:
            errors.append(str(exc))

    website = ""
    wiki_error: ValueError | None = None
    try:
        website = find_wikipedia_official_website(brand, session)
    except WikimediaRateLimitError as exc:
        rate_limit_error = rate_limit_error or exc
    except ValueError as exc:
        wiki_error = exc
        errors.append(str(exc))
    if not website:
        if rate_limit_error is not None:
            raise rate_limit_error
        detail = errors[-1] if errors else "nie znaleziono pasującego producenta zegarków"
        raise ValueError(
            f"Nie znaleziono oficjalnej strony producenta {brand} w Wikidata ani Wikipedii: {detail}"
        ) from wiki_error
    if website_cache is not None:
        website_cache[cache_key] = website
    return website


def get_or_find_official_website(
    brand: str,
    current_url: str,
    session: requests.Session,
    website_cache: dict[str, str],
    cache_path: Path,
) -> str:
    cache_key = normalize_label(brand)
    if current_url:
        website = validate_website_url(current_url)
    elif cache_key in website_cache:
        website = validate_website_url(website_cache[cache_key])
    else:
        website = find_official_website(brand, session)
    if website_cache.get(cache_key) != website:
        website_cache[cache_key] = website
        save_website_cache(cache_path, website_cache)
    return website


class PageImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.open_graph_urls: list[str] = []
        self.twitter_urls: list[str] = []
        self.json_ld_documents: list[str] = []
        self._reading_json_ld = False
        self._json_ld_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value for key, value in attrs}
        if tag.lower() == "meta":
            property_name = (attributes.get("property") or attributes.get("name") or "").lower()
            content = attributes.get("content")
            if content and property_name in ("og:image", "og:image:secure_url"):
                self.open_graph_urls.append(content.strip())
            elif content and property_name == "twitter:image":
                self.twitter_urls.append(content.strip())
        elif tag.lower() == "script" and (attributes.get("type") or "").lower() == "application/ld+json":
            self._reading_json_ld = True
            self._json_ld_parts = []

    def handle_data(self, data: str) -> None:
        if self._reading_json_ld:
            self._json_ld_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._reading_json_ld:
            self.json_ld_documents.append("".join(self._json_ld_parts))
            self._reading_json_ld = False
            self._json_ld_parts = []


def json_ld_image_urls(value: Any) -> list[str]:
    image_fields = {"image", "logo", "thumbnailurl", "primaryimageofpage"}
    urls: list[str] = []

    def image_value_urls(image_value: Any) -> None:
        if isinstance(image_value, str):
            urls.append(image_value)
        elif isinstance(image_value, list):
            for item in image_value:
                image_value_urls(item)
        elif isinstance(image_value, dict):
            for key in ("url", "contentUrl", "@id"):
                url = image_value.get(key)
                if isinstance(url, str):
                    urls.append(url)

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            for key, nested in node.items():
                if key.lower() in image_fields:
                    image_value_urls(nested)
                else:
                    visit(nested)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(value)
    return urls


def find_page_images(website_url: str, session: requests.Session) -> list[str]:
    response = session.get(
        website_url,
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    page_error: requests.HTTPError | None = None
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        page_error = exc

    parser = PageImageParser()
    parser.feed(response.text)
    candidates = list(parser.open_graph_urls)
    for document in parser.json_ld_documents:
        try:
            candidates.extend(json_ld_image_urls(json.loads(document)))
        except json.JSONDecodeError:
            continue
    candidates.extend(parser.twitter_urls)

    image_urls: list[str] = []
    for candidate in candidates:
        absolute_url = urljoin(website_url, candidate)
        parsed = urlparse(absolute_url)
        if (
            parsed.scheme in ("http", "https")
            and parsed.netloc
            and absolute_url not in image_urls
        ):
            image_urls.append(absolute_url)
    if not image_urls:
        if page_error:
            raise page_error
        raise ValueError(f"Nie znaleziono obrazów Open Graph, JSON-LD ani Twitter na {website_url}.")
    return image_urls


def download_official_page_image(
    website_url: str,
    session: requests.Session,
    skip_urls: set[str] | None = None,
) -> tuple[str, bytes]:
    image_urls = find_page_images(website_url, session)
    errors: list[str] = []
    for image_url in image_urls:
        if skip_urls and image_url in skip_urls:
            continue
        try:
            webp_bytes = to_square_webp(download_image(image_url, session))
            return image_url, webp_bytes
        except (
            requests.RequestException,
            OSError,
            ValueError,
            Image.DecompressionBombError,
        ) as exc:
            errors.append(f"{image_url}: {exc}")
    detail = errors[-1] if errors else "brak poprawnego obrazu"
    raise ValueError(f"Nie udało się pobrać obrazu z metadanych strony: {detail}")


def to_square_webp(raw_bytes: bytes) -> bytes:
    with Image.open(io.BytesIO(raw_bytes)) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            image = Image.alpha_composite(background, rgba).convert("RGB")
        else:
            image = image.convert("RGB")

        cropped = ImageOps.fit(image, TARGET_SIZE, method=Image.Resampling.LANCZOS)
        output = io.BytesIO()
        cropped.save(output, format="WEBP", quality=88, method=6)
        result = output.getvalue()

    with Image.open(io.BytesIO(result)) as check:
        if check.size != TARGET_SIZE or check.format != "WEBP":
            raise ValueError("Konwersja nie utworzyła obrazu WebP 400x400.")
    return result


def upload_to_imagekit(
    image_bytes: bytes,
    file_name: str,
    folder: str,
    private_key: str,
    session: requests.Session,
    timeout: int = 30,
) -> dict[str, Any]:
    response = session.post(
        IMAGEKIT_UPLOAD_URL,
        auth=(private_key, ""),
        files={"file": (file_name, io.BytesIO(image_bytes), "image/webp")},
        data={
            "fileName": file_name,
            "folder": folder,
            "useUniqueFileName": "false",
            "overwriteFile": "true",
        },
        timeout=timeout,
    )
    api_response = api_response_details(response)
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise ImageKitOperationError(
            str(exc),
            api_response=api_response,
        ) from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise ImageKitOperationError(
            f"ImageKit zwrócił niepoprawną odpowiedź JSON: {exc}",
            api_response=api_response,
        ) from exc
    if not isinstance(payload, dict) or not payload.get("fileId") or not payload.get("url"):
        raise ImageKitOperationError(
            "ImageKit nie zwrócił fileId i url.",
            api_response=api_response,
        )
    return payload


def api_response_details(response: requests.Response) -> dict[str, Any]:
    try:
        body: Any = response.json()
    except ValueError:
        body = response.text[:2000]
    return {"status_code": response.status_code, "body": body}


def image_response_details(response: requests.Response) -> dict[str, Any]:
    return {
        "status_code": response.status_code,
        "content_type": response.headers.get("Content-Type", ""),
        "content_length": response.headers.get("Content-Length", str(len(response.content))),
    }


class ImageKitOperationError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        api_response: dict[str, Any] | None = None,
        width: int | None = None,
        height: int | None = None,
        image_format: str | None = None,
    ) -> None:
        super().__init__(message)
        self.api_response = api_response
        self.width = width
        self.height = height
        self.image_format = image_format


def verify_remote_image(url: str, session: requests.Session) -> dict[str, Any]:
    response = session.get(url, timeout=30)
    api_response = (
        api_response_details(response)
        if response.status_code >= 400
        else image_response_details(response)
    )
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise ImageKitOperationError(
            str(exc),
            api_response=api_response,
        ) from exc
    try:
        with Image.open(io.BytesIO(response.content)) as image:
            actual = {
                "width": image.width,
                "height": image.height,
                "format": image.format or "",
            }
    except (OSError, Image.DecompressionBombError) as exc:
        raise ImageKitOperationError(
            f"Nie można odczytać obrazu zwróconego przez ImageKit: {exc}",
            api_response=api_response,
        ) from exc
    if (
        (actual["width"], actual["height"]) != TARGET_SIZE
        or actual["format"] not in REMOTE_IMAGE_FORMATS
    ):
        raise ImageKitOperationError(
            "Weryfikacja pliku w ImageKit nie powiodła się "
            f"(otrzymano {actual['format']} {actual['width']}x{actual['height']}; "
            f"oczekiwano JPEG, PNG lub WEBP {TARGET_SIZE[0]}x{TARGET_SIZE[1]}).",
            api_response=api_response,
            width=actual["width"],
            height=actual["height"],
            image_format=actual["format"],
        )
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Przygotowuje zdjęcia producentów jako WebP 400x400 i wysyła je do ImageKit."
    )
    parser.add_argument("--brands", type=Path, default=Path("data/brands.json"))
    parser.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    parser.add_argument(
        "--website-cache",
        type=Path,
        default=DEFAULT_WEBSITE_CACHE,
        help="Trwały cache oficjalnych stron (domyślnie ~/.cache/dobor-zegarka/official_websites.json).",
    )
    parser.add_argument("--batch-size", type=int, default=50, help="Liczba zdjęć w partii (maksymalnie 50).")
    parser.add_argument("--folder", default="/brands", help="Folder docelowy w ImageKit.")
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.35,
        help="Minimalna pauza między żądaniami HTTP w sekundach.",
    )
    args = parser.parse_args()

    if not 1 <= args.batch_size <= 50:
        parser.error("--batch-size musi mieścić się w zakresie 1-50.")
    if args.sleep < 0:
        parser.error("--sleep nie może być ujemny.")

    try:
        brands = load_brands(args.brands)
        if not args.manifest.exists():
            create_manifest(args.manifest, brands)
            print(
                f"Utworzono {args.manifest} dla {len(brands)} producentów. "
                "Adresy zdjęć będą wyszukiwane na oficjalnych stronach."
            )
        rows, fields = load_manifest(args.manifest, brands)
        website_cache = load_website_cache(args.website_cache)
    except (OSError, json.JSONDecodeError, ValueError, csv.Error) as exc:
        print(f"[ERROR] Nie można przygotować manifestu: {exc}", file=sys.stderr)
        return 1

    pending = [row for row in rows if row.get("status") != "done"][: args.batch_size]
    if not pending:
        print("Brak producentów do przetworzenia.")
        return 0

    private_key = os.environ.get("IMAGEKIT_PRIVATE_KEY", "").strip()
    if not private_key:
        print("[ERROR] Brak zmiennej środowiskowej IMAGEKIT_PRIVATE_KEY.", file=sys.stderr)
        return 1

    done_count = 0
    failed_count = 0
    with ThrottledSession(args.sleep) as session:
        for index, row in enumerate(pending, start=1):
            brand_id = row["id"]
            slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", brand_id).strip("-").lower() or "brand"
            file_name = f"{slug}.webp"
            print(f"[{index}/{len(pending)}] {row['brand']} -> {args.folder}/{file_name}")

            try:
                website_url = row.get("website_url", "")
                source_url = row.get("source_url", "")
                if source_url:
                    try:
                        webp_bytes = to_square_webp(download_image(source_url, session))
                    except (
                        requests.RequestException,
                        OSError,
                        ValueError,
                        Image.DecompressionBombError,
                    ) as source_error:
                        if not website_url:
                            website_url = get_or_find_official_website(
                                row["brand"],
                                website_url,
                                session,
                                website_cache,
                                args.website_cache,
                            )
                            row["website_url"] = website_url
                        try:
                            source_url, webp_bytes = download_official_page_image(
                                website_url,
                                session,
                                skip_urls={source_url},
                            )
                            row["source_url"] = source_url
                        except (
                            requests.RequestException,
                            OSError,
                            ValueError,
                            Image.DecompressionBombError,
                        ) as fallback_error:
                            raise ValueError(
                                f"source_url nie działa ({source_error}); "
                                f"fallback z oficjalnej strony nie powiódł się ({fallback_error})."
                            ) from fallback_error
                else:
                    if not website_url:
                        website_url = get_or_find_official_website(
                            row["brand"],
                            website_url,
                            session,
                            website_cache,
                            args.website_cache,
                        )
                        row["website_url"] = website_url
                    row["source_url"], webp_bytes = download_official_page_image(website_url, session)
            except (
                requests.RequestException,
                OSError,
                ValueError,
                Image.DecompressionBombError,
                WebsiteCacheError,
            ) as exc:
                status = (
                    "error"
                    if isinstance(exc, (WikimediaRateLimitError, WebsiteCacheError))
                    else "missing"
                )
                row.update(
                    status=status,
                    imagekit_file_id="",
                    imagekit_url="",
                    width="",
                    height="",
                    format="",
                    imagekit_response="",
                    error=str(exc)[:300],
                )
                failed_count += 1
                log_level = "ERROR" if status == "error" else "MISSING"
                print(f"  [{log_level}] {brand_id}: {exc}", file=sys.stderr)
            else:
                row.update(
                    imagekit_file_id="",
                    imagekit_url="",
                    width="",
                    height="",
                    format="",
                    imagekit_response="",
                )
                uploaded: dict[str, Any] | None = None
                try:
                    uploaded = upload_to_imagekit(
                        webp_bytes, file_name, args.folder, private_key, session
                    )
                    remote_url = str(uploaded["url"])
                    row.update(
                        imagekit_file_id=str(uploaded["fileId"]),
                        imagekit_url=remote_url,
                        imagekit_response=json.dumps(uploaded, ensure_ascii=False),
                    )
                    actual = verify_remote_image(remote_url, session)
                    row.update(
                        status="done",
                        width=str(actual["width"]),
                        height=str(actual["height"]),
                        format=str(actual["format"]),
                        error="",
                    )
                    done_count += 1
                except (
                    requests.RequestException,
                    OSError,
                    ValueError,
                    Image.DecompressionBombError,
                ) as exc:
                    response_data = getattr(exc, "api_response", None)
                    if uploaded is not None:
                        row["imagekit_response"] = json.dumps(
                            {
                                "upload": uploaded,
                                "verification": response_data,
                            },
                            ensure_ascii=False,
                        )
                    elif response_data is not None:
                        row["imagekit_response"] = json.dumps(response_data, ensure_ascii=False)
                    if isinstance(exc, ImageKitOperationError):
                        if exc.width is not None:
                            row["width"] = str(exc.width)
                        if exc.height is not None:
                            row["height"] = str(exc.height)
                        if exc.image_format is not None:
                            row["format"] = exc.image_format
                    row.update(status="error", error=str(exc)[:300])
                    failed_count += 1
                    print(f"  [ERROR] {brand_id}: {exc}", file=sys.stderr)

            try:
                save_manifest(args.manifest, rows, fields)
            except OSError as exc:
                print(f"[ERROR] Nie można zapisać {args.manifest}: {exc}", file=sys.stderr)
                return 1
    print(f"Gotowe. W tej partii: {len(pending)} | done: {done_count} | failed: {failed_count}")
    return 1 if failed_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
