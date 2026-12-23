"""UK product safety alerts, reports and recalls from the Office for Product Safety and Standards.

Endpoint checked 2026-12-24. No key. The GOV.UK search API returns every notice with its full text.
- public_timestamp only moves when an editor marks a change as major, so a smaller edit is silent.
- Details such as brand and barcode are headings inside the text, not fields.
"""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

PAGE_SIZE = 1500
FIELDS = (
    "title,description,link,public_timestamp,content_id,product_alert_type,product_category,"
    "product_risk_level,product_measure_type,product_recall_alert_date,indexable_content"
)
API = (
    "https://www.gov.uk/api/search.json?filter_format=product_safety_alert_report_recall"
    f"&order=public_timestamp&count={PAGE_SIZE}&fields={FIELDS}"
)

#: Headings used in the notices, in lower case.
BRAND = {"brand", "brands"}
MODEL = {"model", "models", "model number", "model numbers"}
BARCODE = {"barcode", "barcodes"}
ORIGIN = {"country of origin"}
OTHER = {
    "type", "hazard", "summary", "corrective action", "additional information", "product information",
    "product description", "product identifiers", "product report and image", "link to product image and pdf",
    "sku", "asin", "amazon asin", "batch", "batch number", "listing name", "sales period",
}  # fmt: skip
HEADINGS = BRAND | MODEL | BARCODE | ORIGIN | OTHER


def _under(text: str, headings: set[str]) -> str | None:
    """The paragraph after a heading, or None if the heading is missing or has nothing under it."""
    blocks = [block.strip() for block in text.split("\n\n") if block.strip()]
    for heading, value in zip(blocks, blocks[1:], strict=False):
        if heading.lower() in headings:
            return None if value.lower() in HEADINGS | {"unknown", "n/a", "none"} else value
    return None


def _summary(text: str, label: str) -> str | None:
    """A 'Label: value' line from the summary at the top of a notice."""
    match = re.search(rf"^{label}:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else None


class UkProductSafety(Source):
    name = "uk_product_safety"
    table = "recalls"
    title = "UK product safety alerts, reports and recalls"
    homepage = "https://www.gov.uk/product-safety-alerts-reports-recalls"
    license = "OGL-UK-3.0"
    license_url = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
    #: Search engine internals, not part of the notice.
    volatile_fields = frozenset({"es_score", "index", "_index", "elasticsearch_type"})

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        ids: list[str] = []
        while True:
            page = http.get(f"{API}&start={len(ids)}", self.parse)
            ids += [record["content_id"] for record in page.records]
            yield page
            if len(page.records) < PAGE_SIZE:
                break
        # A notice edited between two pages can move, and be read twice or missed.
        total = json.loads(page.body)["total"]
        if len(set(ids)) != total:
            raise SourceError(f"read {len(set(ids))} notices but the publisher counts {total}")

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        try:
            records = json.loads(body)["results"]
        except (ValueError, KeyError, TypeError) as error:
            raise SourceError(f"not a search result: {type(error).__name__}") from error
        if any(not record.get("content_id") or not record.get("link") for record in records):
            raise SourceError("a notice has no content_id or link")
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        text = record.get("indexable_content") or ""
        date = record.get("product_recall_alert_date")
        product = _summary(text, "Product")
        origin = _under(text, ORIGIN)
        models = re.split(r"[,;\n]", _under(text, MODEL) or "")
        risk = record.get("product_risk_level")
        return Normalized(
            native_id=record["content_id"],
            published_at=datetime.fromisoformat(date[:10]).replace(tzinfo=UTC) if date else None,
            fields={
                "regulator": "UK OPSS",
                "department": None,
                "country": "GB",
                "title": record.get("title"),
                "url": f"https://www.gov.uk{record['link']}",
                "product_names": [product] if product else [],
                "category": (record.get("product_category") or "").replace("-", " ") or None,
                "hazard": _summary(text, "Hazard") or _under(text, {"hazard"}),
                "risk_level": None if risk == "not-provided" else risk,
                "brand": _under(text, BRAND),
                "model_numbers": [model.strip() for model in models if model.strip()],
                "barcodes": re.findall(r"(?<!\d)\d{8,14}(?!\d)", _under(text, BARCODE) or ""),
                "manufacturer_countries": [origin] if origin else [],
                "related_notice_urls": [],
                "last_updated": (record.get("public_timestamp") or "")[:10] or None,
            },
        )
