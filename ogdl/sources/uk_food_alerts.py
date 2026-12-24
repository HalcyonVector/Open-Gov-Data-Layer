"""UK food recalls and allergy alerts from the Food Standards Agency, 2018 to today.

Endpoint checked 2026-12-24. No key. One request returns every alert.
- An update to an alert is a new alert with its own number that points to the earlier one.
- `otherBusiness` comes back in a different order on each request, so it is sorted. Otherwise the same
  alert would look edited every day.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

LIMIT = 10000
URL = f"https://data.food.gov.uk/food-alerts/id?_view=full&_limit={LIMIT}"
KINDS = {"AA": "allergy alert", "PRIN": "product recall", "FAFA": "food alert for action"}


def _many(value: Any) -> list[Any]:
    """The API gives a single value without the list around it."""
    return value if isinstance(value, list) else [] if value is None else [value]


def _links(value: Any) -> list[str]:
    links = (item.get("@id") if isinstance(item, dict) else item for item in _many(value))
    return [link for link in links if link]


class UkFoodAlerts(Source):
    name = "uk_food_alerts"
    table = "recalls"
    title = "UK food recalls and allergy alerts"
    homepage = "https://data.food.gov.uk/food-alerts/ui/reference"
    license = "OGL-UK-3.0"
    license_url = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        yield http.get(URL, self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        try:
            records = json.loads(body)["items"]
        except (ValueError, KeyError, TypeError) as error:
            raise SourceError(f"not a list of alerts: {type(error).__name__}") from error
        if len(records) >= LIMIT:
            raise SourceError(f"the list was cut off at {LIMIT} alerts")
        if any(not record.get("notation") for record in records):
            raise SourceError("an alert has no number")
        for record in records:
            if isinstance(record.get("otherBusiness"), list):
                record["otherBusiness"].sort(key=lambda business: json.dumps(business, sort_keys=True))
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        problems = [p for p in _many(record.get("problem")) if isinstance(p, dict)]
        allergens = [a.get("label") for p in problems for a in _many(p.get("allergen")) if isinstance(a, dict)]
        risks = [p.get("riskStatement") for p in problems]
        products = [p.get("productName") for p in _many(record.get("productDetails")) if isinstance(p, dict)]
        kinds = [KINDS.get(link.rpartition("/")[2]) for link in _links(record.get("type"))]
        business = record.get("reportingBusiness") or {}
        created = record.get("created")
        return Normalized(
            native_id=record["notation"],
            published_at=datetime.fromisoformat(created[:10]).replace(tzinfo=UTC) if created else None,
            fields={
                "regulator": "UK FSA",
                "department": None,
                "country": "GB",
                "title": record.get("title"),
                "url": record.get("alertURL"),
                "product_names": [p for p in products if p],
                "category": next((kind for kind in kinds if kind), None),
                "hazard": "; ".join(r for r in risks if r) or None,
                "risk_level": None,
                "brand": business.get("commonName") if isinstance(business, dict) else None,
                "model_numbers": [],
                "barcodes": [],
                "manufacturer_countries": [],
                "related_notice_urls": _links(record.get("previousAlert")),
                "last_updated": (record.get("modified") or "")[:10] or None,
                "allergens": [a for a in allergens if a],
            },
        )
