"""French product recalls from RappelConso, in French, 2021 to today.

Endpoint checked 2026-12-24. No key.
- The file has one row per barcode, so a notice covering ten barcodes appears ten times. Rows of one
  notice differ only in `gtin` and are merged into one record that lists every barcode.
- `numero_version` counts the publisher's own revisions, but earlier versions are not published.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from ogdl.http import Http, Page, SourceError
from ogdl.sources.base import Normalized, Source

EXPORT = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "rappelconso-v2-gtin-trie/exports/json?order_by=id,gtin"
)


class FranceRappelConso(Source):
    name = "france_rappelconso"
    table = "recalls"
    title = "French product recalls (RappelConso)"
    homepage = "https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-trie/"
    license = "Licence-Ouverte-2.0"
    license_url = "https://www.etalab.gouv.fr/licence-ouverte-open-licence/"
    incremental = True

    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        where = f"&where=date_publication>=date'{since:%Y-%m-%d}'" if since else ""
        yield http.get(EXPORT + where, self.parse)

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        notices: dict[str, dict[str, Any]] = {}
        for row in super().parse(body):
            if not row.get("rappel_guid"):
                raise SourceError("a notice has no rappel_guid")
            notice = notices.setdefault(row["rappel_guid"], {**row, "gtin": []})
            if row.get("gtin"):
                notice["gtin"].append(str(row["gtin"]))
        for notice in notices.values():
            notice["gtin"] = sorted(set(notice["gtin"]))
        return list(notices.values())

    def normalize(self, record: dict[str, Any]) -> Normalized:
        name, brand = record.get("libelle"), record.get("marque_produit")
        published = record.get("date_publication")
        model = record.get("modeles_ou_references")
        return Normalized(
            native_id=record["rappel_guid"],
            published_at=datetime.fromisoformat(published) if published else None,
            fields={
                "regulator": "DGCCRF (RappelConso)",
                "department": None,
                "country": "FR",
                "title": ": ".join(part for part in (brand, name) if part) or None,
                "url": record.get("lien_vers_la_fiche_rappel"),
                "product_names": [name] if name else [],
                "category": record.get("categorie_produit"),
                "hazard": record.get("risques_encourus"),
                "risk_level": None,
                "brand": brand,
                "model_numbers": [model] if model else [],
                "barcodes": record["gtin"],
                "manufacturer_countries": [],
                "related_notice_urls": [],
                "last_updated": None,
                "reason": record.get("motif_rappel"),
                "publisher_version": record.get("numero_version"),
            },
        )
