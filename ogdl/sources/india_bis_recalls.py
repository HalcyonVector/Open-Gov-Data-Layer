"""Product recalls ordered by the Bureau of Indian Standards (BIS) for failing an Indian Standard.

Page checked 2026-12-24. There is no feed, so this reads the table on a web page.
- Rows have no identifier and are renumbered when one is added. The address of the recall order PDF
  is unique per row, so it is used as the identifier.
- An order date of 01-01-1970 is a blank date shown wrongly by the website. It is treated as missing.
- BIS allows reproduction that is accurate and names the source.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

URL = "https://www.bis.gov.in/public-alert-for-product-recall-on-account-of-non-conformity-of-product/?lang=en"

#: The table's columns in order, with the text each header must contain. A changed layout is an error,
#: because reading the wrong column would look like an edit to every recall.
COLUMNS = {
    "serial": "sr.no",
    "manufacturer": "name",
    "address": "address",
    "licence": "cm/l",
    "product": "product",
    "standard": "indian standard",
    "brand": "brand",
    "order_date": "date of order",
    "manufacturing_date": "date of manufacturing",
}
HEADER_ORDER = ["serial", "order_date", "manufacturing_date"]
SUBHEADER_ORDER = ["manufacturer", "address", "licence", "product", "standard", "brand"]


class _Table(HTMLParser):
    """Collects the text and first link of every cell in the first table."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[dict[str, str]]] = []
        self._cell: dict[str, str] | None = None
        self._state = "before"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table" and self._state == "before":
            self._state = "inside"
        if self._state != "inside":
            return
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._cell = {"text": "", "link": ""}
            self.rows[-1].append(self._cell)
        elif tag == "a" and self._cell is not None and not self._cell["link"]:
            self._cell["link"] = dict(attrs).get("href") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._cell = None
        elif tag == "table" and self._state == "inside":
            self._state = "after"

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell["text"] += data


def _date(text: str) -> datetime | None:
    try:
        date = datetime.strptime(text, "%d-%m-%Y").replace(tzinfo=UTC)
    except ValueError:
        return None
    return date if date.year > 1970 else None


class IndiaBisRecalls(Source):
    name = "india_bis_recalls"
    table = "recalls"
    title = "India BIS product recalls"
    homepage = URL
    license = "BIS-reproduction-with-attribution"
    license_url = "https://www.bis.gov.in/copyright-policy/?lang=en"
    volatile_fields = frozenset({"serial"})

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        yield http.get(URL, self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        table = _Table()
        table.feed(body.decode("utf-8", "replace"))
        rows = [[{**cell, "text": " ".join(cell["text"].split())} for cell in row] for row in table.rows]
        if len(rows) < 3:
            raise SourceError("the recall table is missing")
        top, sub = ([cell["text"].lower() for cell in row] for row in rows[:2])
        found = [top[i] for i in (0, 3, 4)] + sub if len(top) == 6 else []
        expected = [COLUMNS[name] for name in HEADER_ORDER + SUBHEADER_ORDER]
        if len(found) != len(expected) or any(e not in f for e, f in zip(expected, found, strict=True)):
            raise SourceError(f"the table's columns have changed: {top} {sub}")

        records = []
        for row in rows[2:]:
            if len(row) == 1:  # the hidden "No record found" row
                continue
            if len(row) != len(COLUMNS) + 1 or not row[-1]["link"]:
                raise SourceError(f"unexpected row: {[cell['text'] for cell in row]}")
            record = {name: cell["text"] for name, cell in zip(COLUMNS, row, strict=False)}
            records.append({**record, "order_url": row[-1]["link"]})
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        brand = record["brand"] or None
        product = record["product"]
        return Normalized(
            native_id=record["order_url"].partition("/uploads/")[2] or record["order_url"],
            published_at=_date(record["order_date"]),
            fields={
                "regulator": "Bureau of Indian Standards",
                "department": None,
                "country": "IN",
                "title": f"{product}: {brand}" if brand else product,
                "url": record["order_url"],
                "product_names": [product],
                "category": record["standard"] or None,
                "hazard": "Does not conform to the Indian Standard",
                "risk_level": None,
                "brand": brand,
                "model_numbers": [],
                "barcodes": [],
                "manufacturer_countries": [],
                "related_notice_urls": [],
                "last_updated": None,
                "manufacturer": record["manufacturer"] or None,
                "licence_number": re.sub(r"\D", "", record["licence"]) or None,
            },
        )
