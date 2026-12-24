"""US food recalls from the FDA enforcement reports, 2012 to today.

File checked 2026-12-24. No key. The complete download is used instead of the search API, because the
API can lag behind the file and mixing them would look like edits.
- `report_date` is when FDA published the recall. The recall itself started on `recall_initiation_date`.
- FDA uses the same recall number for a recall's whole life, and changes its status over time.
"""

import io
import json
import re
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

URL = "https://download.open.fda.gov/food/enforcement/food-enforcement-0001-of-0001.json.zip"
UPC = re.compile(r"\bUPC\D{0,15}(\d[\d \-]{10,18}\d)", re.IGNORECASE)


def _date(text: str | None) -> datetime | None:
    return datetime.strptime(text, "%Y%m%d").replace(tzinfo=UTC) if text else None


def _barcodes(text: str) -> list[str]:
    codes = (re.sub(r"\D", "", match) for match in UPC.findall(text))
    return list(dict.fromkeys(code for code in codes if 12 <= len(code) <= 14))


class UsFdaFood(Source):
    name = "us_fda_food"
    table = "recalls"
    title = "US FDA food recalls"
    homepage = "https://open.fda.gov/apis/food/enforcement/"
    license = "CC0"
    license_url = "https://open.fda.gov/license/"
    #: Added by openFDA from other datasets, not part of the recall.
    volatile_fields = frozenset({"openfda"})

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        yield http.get(URL, self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                (name,) = archive.namelist()
                data = json.loads(archive.read(name))
            records, total = data["results"], data["meta"]["results"]["total"]
        except (zipfile.BadZipFile, ValueError, KeyError, TypeError) as error:
            raise SourceError(f"not an enforcement report archive: {type(error).__name__}") from error
        if len(records) != total:
            # The file is split into parts once it grows, and only the first would be read here.
            raise SourceError(f"read {len(records)} recalls but the publisher counts {total}")
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        product = record.get("product_description") or ""
        number = record["recall_number"]
        return Normalized(
            native_id=number,
            published_at=_date(record.get("report_date")),
            fields={
                "regulator": "US FDA",
                "department": None,
                "country": "US",
                "title": f"{record.get('recalling_firm')}: {product[:150]}",
                "url": f"https://api.fda.gov/food/enforcement.json?search=recall_number:{number}",
                "product_names": [product] if product else [],
                "category": "food",
                "hazard": record.get("reason_for_recall"),
                "risk_level": record.get("classification"),
                "brand": None,
                "model_numbers": [],
                "barcodes": _barcodes(f"{product}\n{record.get('code_info') or ''}"),
                "manufacturer_countries": [record["country"]] if record.get("country") else [],
                "related_notice_urls": [],
                "last_updated": None,
                "status": record.get("status"),
                "recall_started": str(_date(record.get("recall_initiation_date")) or "")[:10] or None,
            },
        )
