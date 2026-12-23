import json
from datetime import UTC, datetime

import httpx
import pytest
from conftest import FIXTURES

from ogdl.http import Http, SourceError
from ogdl.sources import SOURCES

SHARED_FIELDS = {
    "regulator", "department", "country", "title", "url", "product_names", "category", "hazard", "risk_level",
    "model_numbers", "barcodes", "manufacturer_countries", "related_notice_urls", "last_updated",
}  # fmt: skip


def load(name: str):
    source = SOURCES[name]
    (fixture,) = FIXTURES.glob(f"{name}.*")
    return [source.normalize(r) for r in source.parse(fixture.read_bytes())]


@pytest.mark.parametrize("name", SOURCES)
def test_every_plugin_has_a_fixture_and_the_shared_fields(name):
    for item in load(name):
        assert item.native_id
        assert SHARED_FIELDS <= item.fields.keys()


def test_cpsc_fields():
    new, old, with_upc = load("cpsc_recalls")
    assert new.native_id == "11101"
    assert new.published_at == datetime(2026, 12, 17, tzinfo=UTC)
    assert new.fields["manufacturer_countries"] == ["China"]
    assert new.fields["related_notice_urls"][0].startswith("https://recalls-rappels.canada.ca/")
    assert old.published_at.year == 1999 and old.fields["last_updated"].startswith("2026-12")
    assert with_upc.fields["barcodes"]


def test_cpsc_outage_with_http_200_is_an_error():
    with pytest.raises(SourceError, match="underlying provider failed"):
        SOURCES["cpsc_recalls"].parse((FIXTURES / "cpsc_outage.json").read_bytes())


def test_canada_has_no_publication_date_and_blanks_are_cleaned():
    zero_width, undated, dashes = load("canada_recalls")
    assert all(item.published_at is None for item in (zero_width, undated, dashes))
    assert not zero_width.fields["title"].startswith("\u200b")
    assert undated.fields["last_updated"] is None
    assert dashes.fields["risk_level"] is None


def test_canada_regulator_is_an_agency():
    source = SOURCES["canada_recalls"]
    for organization, agency in [("TC", "Transport Canada"), ("Medical devices", "Health Canada"), ("New", None)]:
        fields = source.normalize({"NID": "1", "Organization": organization}).fields
        assert (fields["regulator"], fields["department"]) == (agency, organization)


def test_eu_fields():
    helmet, _ = load("eu_safety_gate")
    assert helmet.native_id == "SR/03768/26"
    assert helmet.published_at == datetime(2026, 12, 15, tzinfo=UTC)
    assert helmet.fields["country"] == "IE"
    assert helmet.fields["title"] == "Bicycle helmet: VERVE Bike Helmet"
    assert helmet.fields["model_numbers"] == ["207089"]
    assert helmet.fields["barcodes"] == ["5390946202602"]
    assert helmet.fields["manufacturer_countries"] == []


def test_eu_reads_recent_reports_only_after_the_first_run():
    asked, waits = [], []

    def respond(request):
        asked.append(str(request.url))
        name = "eu_index.xml" if "/list/" in asked[-1] else "eu_safety_gate.xml"
        return httpx.Response(200, content=(FIXTURES / name).read_bytes())

    source = SOURCES["eu_safety_gate"]
    with Http(httpx.MockTransport(respond), sleep=waits.append) as http:
        assert len(list(source.fetch(http, None))) == 8
        assert "search=WEB_REPORT" in asked[-1]
        assert waits == [1] * 8
        assert len(list(source.fetch(http, datetime(2026, 12, 17, tzinfo=UTC)))) == 5


def test_eu_error_page_is_rejected():
    with pytest.raises(SourceError):
        SOURCES["eu_safety_gate"].parse(b"<html><body>Oops</body></html>")


@pytest.mark.parametrize("body", [b"<html>", b"{}", json.dumps([1]).encode()])
def test_unusable_bodies_are_rejected(body):
    with pytest.raises(SourceError):
        SOURCES["canada_recalls"].parse(body)
