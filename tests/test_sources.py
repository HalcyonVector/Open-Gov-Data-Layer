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


def test_uk_fields_come_from_headings_in_the_text():
    owlet, with_barcode, undated = load("uk_product_safety")
    assert owlet.published_at == datetime(2026, 12, 23, tzinfo=UTC)
    assert owlet.fields["brand"] == "Owlet"
    assert owlet.fields["product_names"] == ["Owlet Baby Monitors OC1A, OC2A, and OC3A"]
    assert owlet.fields["risk_level"] is None
    assert owlet.fields["manufacturer_countries"] == []
    assert owlet.fields["url"].startswith("https://www.gov.uk/product-safety-alerts-reports-recalls/")
    assert len(with_barcode.fields["barcodes"][0]) == 13
    assert undated.published_at is None and undated.fields["last_updated"]


@pytest.mark.parametrize(("total", "fails"), [(2, False), (3, True)])
def test_uk_pages_must_add_up(monkeypatch, total, fails):
    monkeypatch.setattr("ogdl.sources.uk_product_safety.PAGE_SIZE", 1)

    def respond(request):
        start = int(request.url.params["start"])
        results = [{"content_id": str(start), "link": "/x"}] if start < 2 else []
        return httpx.Response(200, json={"results": results, "total": total})

    with Http(httpx.MockTransport(respond), sleep=lambda _: None) as http:
        pages = SOURCES["uk_product_safety"].fetch(http, None)
        if fails:
            with pytest.raises(SourceError, match="counts 3"):
                list(pages)
        else:
            assert len(list(pages)) == 3


def test_india_fields():
    water, bad_date = load("india_bis_recalls")
    assert water.native_id == "2026/04/product-recall-SV.pdf"
    assert water.published_at == datetime(2026, 4, 2, tzinfo=UTC)
    assert water.fields["brand"] == "Everyday, Zale & Varuna"
    assert water.fields["licence_number"] == "6300072704"
    assert bad_date.published_at is None


@pytest.mark.parametrize(("old", "new"), [("Brand Name", "Batch"), ("<table", "<div"), ("<td>1</td>", "")])
def test_india_layout_change_is_an_error(old, new):
    page = (FIXTURES / "india_bis_recalls.html").read_text(encoding="utf-8")
    assert old in page
    with pytest.raises(SourceError):
        SOURCES["india_bis_recalls"].parse(page.replace(old, new).encode())


def test_france_merges_the_rows_of_one_notice():
    source = SOURCES["france_rappelconso"]
    rows = json.loads((FIXTURES / "france_rappelconso.json").read_bytes())
    several, without_barcode = load("france_rappelconso")
    assert len(rows) == 3
    assert len(several.fields["barcodes"]) == 2 and several.fields["publisher_version"] > 1
    assert without_barcode.fields["barcodes"] == []
    # The order of the rows must not look like an edit.
    assert source.parse(json.dumps(rows[::-1]).encode())[-1]["gtin"] == several.fields["barcodes"]


def test_uk_food_fields():
    vodka, update = load("uk_food_alerts")
    assert vodka.native_id == "FSA-FAFA-04-2026"
    assert vodka.published_at == datetime(2026, 12, 22, tzinfo=UTC)
    assert vodka.fields["category"] == "food alert for action"
    assert update.fields["allergens"] and update.fields["related_notice_urls"]


def test_fda_fields():
    first, ongoing = load("us_fda_food")
    assert first.native_id == "F-0276-2017"
    assert first.published_at == datetime(2016, 11, 2, tzinfo=UTC)
    assert first.fields["recall_started"] == "2016-08-08"
    assert first.fields["barcodes"] == ["632687615989"]
    assert ongoing.fields["status"] == "Ongoing"


def test_uk_food_list_order_is_not_an_edit():
    parse = SOURCES["uk_food_alerts"].parse
    names = [{"commonName": "Asda"}, {"commonName": "Tesco"}]
    bodies = [json.dumps({"items": [{"notation": "1", "otherBusiness": order}]}) for order in (names, names[::-1])]
    assert parse(bodies[0].encode()) == parse(bodies[1].encode())


@pytest.mark.parametrize("name", ["uk_food_alerts", "us_fda_food", "france_rappelconso"])
def test_an_error_page_is_not_data(name):
    with pytest.raises(SourceError):
        SOURCES[name].parse(b"<html>Service unavailable</html>")
