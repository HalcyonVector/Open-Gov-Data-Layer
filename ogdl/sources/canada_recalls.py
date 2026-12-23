"""Government of Canada recalls and safety alerts (Health Canada, CFIA, Transport Canada).

Endpoint checked 2026-12-24. No key. One JSON file holds every notice and is always a full snapshot.
- The feed has no publication date, only "Last updated", so published_at stays empty rather than
  being filled with a date that means something else. About 8% of notices have no date at all.
- The feed is rebuilt once a day, and its cache alternates between the new build and the previous one.
  Last-Modified tells them apart. See StaleCopy in ogdl/http.py.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

FEED = "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json"


#: "Organization" mixes agencies with Health Canada branches and programmes. This names the agency.
REGULATORS = {
    "TC": "Transport Canada",
    "CFIA": "Canadian Food Inspection Agency",
    "HC": "Health Canada",
    "Medical devices": "Health Canada",
    "Consumer product safety": "Health Canada",
    "Drugs and health products": "Health Canada",
    "Marketed health products": "Health Canada",
    "Controlled substances and cannabis": "Health Canada",
    "Communications and Public Affairs Branch": "Health Canada",
}


def _clean(value: Any) -> str | None:
    """Strip zero-width spaces, whitespace and the feed's '--' placeholder."""
    text = str(value or "").replace("\u200b", "").strip()
    return None if text in ("", "--") else text


class CanadaRecalls(Source):
    name = "canada_recalls"
    table = "recalls"
    title = "Government of Canada recalls and safety alerts"
    homepage = "https://open.canada.ca/data/en/dataset/d38de914-c94c-429b-8ab1-8776c31643e3"
    license = "OGL-Canada"
    license_url = "https://open.canada.ca/en/open-government-licence-canada"

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        yield http.get(FEED, self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        records = super().parse(body)
        if any(not record.get("NID") for record in records):
            raise SourceError("a notice has no NID")
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        department = _clean(record.get("Organization"))
        product = _clean(record.get("Product"))
        return Normalized(
            native_id=str(record["NID"]),
            published_at=None,
            fields={
                # A name not seen before stays empty here and visible in department.
                "regulator": REGULATORS.get(department or ""),
                "department": department,
                "country": "CA",
                "title": _clean(record.get("Title")),
                "url": record.get("URL"),
                "product_names": [product] if product else [],
                "category": _clean(record.get("Category")),
                "hazard": _clean(record.get("Issue")),
                "risk_level": _clean(record.get("Recall class")),
                "model_numbers": [],
                "barcodes": [],
                "manufacturer_countries": [],
                "related_notice_urls": [],
                "last_updated": _clean(record.get("Last updated")),
                "archived": record.get("Archived") == "1",
            },
        )
