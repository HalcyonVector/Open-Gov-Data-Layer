"""US Consumer Product Safety Commission recalls, 1973 to today.

Endpoint checked 2026-12-24. No key.
- A request with no date filter fails, so a full snapshot asks for everything since 1970.
- When its database is down the API answers HTTP 200 with a single fake recall whose RecallID is 0
  and whose Title holds the error text. That must never reach the tables.
- LastPublishDate moves when CPSC republishes an old recall, which makes it the incremental key.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

API = "https://www.saferproducts.gov/RestWebServices/Recall?format=json"


def _values(record: dict[str, Any], key: str, field: str) -> list[str]:
    """Collect one field from a nested list, dropping blanks and repeats but keeping order."""
    values = (str(item.get(field) or "").strip() for item in record.get(key) or [])
    return list(dict.fromkeys(v for v in values if v))


class CpscRecalls(Source):
    name = "cpsc_recalls"
    table = "recalls"
    title = "US CPSC consumer product recalls"
    homepage = "https://www.cpsc.gov/Recalls/CPSC-Recalls-Application-Program-Interface-API-Information"
    license = "US-PD"
    license_url = "https://www.usa.gov/government-copyright"
    incremental = True

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        if since is None:
            yield http.get(f"{API}&RecallDateStart=1970-01-01", self.parse)
        else:
            yield http.get(f"{API}&LastPublishDateStart={since:%Y-%m-%d}", self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        records = super().parse(body)
        for record in records:
            if not record.get("RecallID"):
                raise SourceError(f"error reported in the body: {record.get('Title')}")
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        date = record.get("RecallDate")
        return Normalized(
            native_id=str(record["RecallID"]),
            published_at=datetime.fromisoformat(date).replace(tzinfo=UTC) if date else None,
            fields={
                "regulator": "US CPSC",
                "department": None,
                "country": "US",
                "title": record.get("Title"),
                "url": record.get("URL"),
                "product_names": _values(record, "Products", "Name"),
                "category": "; ".join(_values(record, "Products", "Type")) or None,
                "hazard": "; ".join(_values(record, "Hazards", "Name")) or None,
                "risk_level": None,
                "model_numbers": _values(record, "Products", "Model"),
                "barcodes": _values(record, "ProductUPCs", "UPC"),
                "manufacturer_countries": _values(record, "ManufacturerCountries", "Country"),
                "related_notice_urls": _values(record, "Inconjunctions", "URL"),
                "last_updated": (record.get("LastPublishDate") or "")[:10] or None,
            },
        )
