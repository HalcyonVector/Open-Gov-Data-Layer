"""EU Safety Gate alerts on dangerous non-food products, notified by EU and EEA countries.

Endpoint checked 2026-12-24. No key. An index lists weekly reports back to 2005, one XML file each.
- Report URLs only work exactly as the index gives them, including the odd `search` parameter.
- The XML formatting differs between downloads of the same report. The alerts inside do not.
- Reading all 1,100+ reports daily would be impolite, so the first run takes a year and later runs
  re-read the last few weeks to catch edits. There is no full snapshot, so deletions are not detected.
"""

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

INDEX = "https://ec.europa.eu/safety-gate-alerts/api/download/weeklyReport/list/xml/en"
FIRST_RUN_REPORTS = 52
REREAD = timedelta(weeks=4)
PAUSE_SECONDS = 1

COUNTRY_CODES = {
    "Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY", "Czechia": "CZ",
    "Czech Republic": "CZ", "Denmark": "DK", "Estonia": "EE", "Finland": "FI", "France": "FR", "Germany": "DE",
    "Greece": "GR", "Hungary": "HU", "Iceland": "IS", "Ireland": "IE", "Italy": "IT", "Latvia": "LV",
    "Liechtenstein": "LI", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT", "Netherlands": "NL",
    "The Netherlands": "NL", "Norway": "NO", "Poland": "PL", "Portugal": "PT", "Romania": "RO", "Slovakia": "SK",
    "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
    "United Kingdom in respect of Northern Ireland": "GB",
}  # fmt: skip


def _xml(body: bytes) -> ET.Element:
    try:
        root = ET.fromstring(body)
    except ET.ParseError as error:
        raise SourceError(f"not valid XML: {error}") from error
    if root.tag != "Safety-Gate":
        raise SourceError(f"expected a Safety-Gate document, got <{root.tag}>")
    return root


def parse_index(body: bytes) -> list[dict[str, Any]]:
    reports = [
        {
            "url": report.findtext("URL", "").strip(),
            "date": datetime.strptime(report.findtext("publicationDate", ""), "%d/%m/%Y").replace(tzinfo=UTC),
        }
        for report in _xml(body).iter("weeklyReport")
    ]
    if not reports:
        raise SourceError("the index lists no reports")
    return sorted(reports, key=lambda r: r["date"])


def _split(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;\n]", text) if part.strip()]


class EuSafetyGate(Source):
    name = "eu_safety_gate"
    table = "recalls"
    title = "EU Safety Gate alerts"
    homepage = "https://ec.europa.eu/safety-gate-alerts/screen/webReport"
    license = "CC0"
    license_url = "https://creativecommons.org/publicdomain/zero/1.0/"
    incremental = True
    snapshot = False
    #: Position within the weekly report, not a property of the alert.
    volatile_fields = frozenset({"order"})

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        reports = http.get(INDEX, parse_index).records
        if since is None:
            reports = reports[-FIRST_RUN_REPORTS:]
        else:
            reports = [r for r in reports if r["date"] >= since - REREAD]
        for report in reports:
            http.pause(PAUSE_SECONDS)
            yield http.get(report["url"], self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        records = []
        for alert in _xml(body).iter("notifications"):
            record: dict[str, Any] = {
                item.tag: [(p.text or "").strip() for p in item]
                if item.tag == "pictures"
                else (item.text or "").strip()
                for item in alert
            }
            if not record.get("caseNumber"):
                raise SourceError("an alert has no case number")
            records.append(record)
        return records

    def normalize(self, record: dict[str, Any]) -> Normalized:
        def text(key: str) -> str | None:
            return record.get(key) or None

        published = datetime.strptime(record["publicationDate"], "%d-%m-%Y").replace(tzinfo=UTC)
        name = " ".join(filter(None, [text("brand"), text("name")]))
        origin = text("countryOfOrigin")
        return Normalized(
            native_id=record["caseNumber"],
            published_at=published,
            fields={
                "regulator": "EU Safety Gate",
                "department": None,
                "country": COUNTRY_CODES.get(record.get("notifyingCountry", "")),
                "title": ": ".join(filter(None, [text("product"), name])) or None,
                "url": text("reference"),
                "product_names": [name] if name else [],
                "category": text("category"),
                "hazard": ": ".join(filter(None, [text("riskType"), text("danger")])) or None,
                "risk_level": text("level"),
                "model_numbers": _split(record.get("type_numberOfModel", "")),
                "barcodes": [re.sub(r"\s", "", code) for code in _split(record.get("barcode", ""))],
                "manufacturer_countries": [origin] if origin and origin != "Unknown" else [],
                "related_notice_urls": [],
                "last_updated": None,
            },
        )
