import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from conftest import START, items
from fastapi.testclient import TestClient
from mcp import Client

from ogdl.api import create_app
from ogdl.mcp_server import create_server
from ogdl.query import Layer


@pytest.fixture
def layer(world):
    """Day 0: a, b. Day 1: b is edited. Day 2: c appears."""
    world.publish(items("a", "b"))
    world.publish(items("a", "B2"), days=1)
    world.publish(items("a", "B2", "c"), days=1)
    return Layer(world.store)


@pytest.fixture
def api(layer):
    return TestClient(create_app(layer))


def titles(response):
    return sorted(r["payload"]["title"] for r in response.json()["records"])


@pytest.mark.parametrize(
    ("hours", "expected"),
    [(-1, []), (0, ["a", "b"]), (23, ["a", "b"]), (24, ["B2", "a"]), (49, ["B2", "a", "c"])],
)
def test_as_of(api, hours, expected):
    # Sent without a zone, so this also checks that bare times mean UTC.
    ts = (START + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    response = api.get("/asof", params={"table": "recalls", "ts": ts})
    assert titles(response) == expected
    assert response.json()["observed_since"].startswith("2026-01-01")


def test_query_filters_and_pages(api):
    assert titles(api.get("/query/recalls")) == ["B2", "a", "c"]
    assert titles(api.get("/query/recalls", params={"q": "b2"})) == ["B2"]
    assert titles(api.get("/query/recalls", params={"filter": "title:C"})) == ["c"]
    page = api.get("/query/recalls", params={"limit": 1, "offset": 1}).json()
    assert page["total"] == 3 and len(page["records"]) == 1
    assert "original" not in page["records"][0]["payload"]


def test_record_history(api):
    body = api.get("/record/toy:1").json()
    assert [v["payload"]["title"] for v in body["versions"]] == ["b", "B2"]
    assert body["versions"][0]["valid_to"] == body["versions"][1]["valid_from"]
    assert body["versions"][1]["changed_fields"] == ["title"]
    assert not body["removed_by_publisher"]


@pytest.mark.parametrize(
    "path",
    ["/sources", "/query/recalls", "/record/toy:1", "/changes?table=recalls", "/asof?table=recalls&ts=2026-01-05"],
)
def test_every_response_is_cited(api, path):
    body = api.get(path).json()
    for citation in body.get("citation") or body["sources"][0]["citation"]:
        assert citation.keys() == {"source", "url", "fetched_at", "license", "raw_sha256"}
        assert len(citation["raw_sha256"]) == 64


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/query/nope", 404),
        ("/query/..%2F..%2Fmanifest", 404),
        ("/record/toy:99", 404),
        ("/record/nope:1", 404),
        ("/query/recalls?limit=0", 422),
        ("/query/recalls?filter=title", 422),
        ("/query/recalls?filter=titel:a", 422),
        ("/changes?table=recalls&kind=edited", 422),
        ("/changes?table=nope", 404),
        ("/query/recalls?filter=x'%20OR%201=1:y", 422),
    ],
)
def test_bad_requests(api, path, status):
    assert api.get(path).status_code == status


def test_health(world, api):
    world.publish(503, days=1)
    health = api.get("/sources").json()["sources"][0]["health"]
    assert health["records"] == 3 and health["error_streak"] == 1 and "503" in health["last_error"]


def test_stale_flag(world, api):
    health = lambda: api.get("/sources").json()["sources"][0]["health"]  # noqa: E731
    assert health()["stale"]
    world.now = datetime.now(UTC)
    world.publish(items("a", "B2", "c"))
    assert not health()["stale"]


def test_undated_records_are_counted_not_dropped_silently(world):
    world.publish(
        [
            {"id": 1, "title": "old", "published": "2020-01-01", "updated": "2025-06-01"},
            {"id": 2, "title": "new", "published": "2025-01-01"},
            {"id": 3, "title": "undated"},
        ]
    )
    api = TestClient(create_app(Layer(world.store)))
    recent = api.get("/query/recalls", params={"published_after": "2024-01-01"})
    assert titles(recent) == ["new"] and recent.json()["undated_excluded"] == {"toy": 1}
    updated = api.get("/query/recalls", params={"updated_after": "2025-01-01"})
    assert titles(updated) == ["old"] and updated.json()["undated_excluded"] == {"toy": 2}
    assert api.get("/query/recalls").json()["undated_excluded"] == {}


def test_changes_show_before_and_after(world):
    def notices(*rows):
        return [{"id": i, "title": title, "updated": updated} for i, (title, updated) in enumerate(rows)]

    world.publish(notices(("a", "2025-01-01"), ("b", "2025-01-01"), ("c", None), ("d", None)))
    # a is edited silently, b with a new date, c has no date, d is removed.
    world.publish(notices(("A", "2025-01-01"), ("B", "2026-01-02"), ("C", None)), days=1)
    layer = Layer(world.store)
    result = layer.changes("recalls")
    assert result["summary"] == [
        {"source": "toy", "change": "changed", "count": 3, "silent": 1},
        {"source": "toy", "change": "removed", "count": 1, "silent": 0},
    ]
    a, b, c, d = result["changes"]
    assert a["silent"] is True and a["fields"] == {"title": {"before": "a", "after": "A"}}
    assert b["silent"] is False and "updated" in b["fields"]
    assert c["silent"] is None
    assert d["change"] == "removed" and d["title"] == "d"
    assert layer.changes("recalls", silent=True)["total"] == 1
    assert layer.changes("recalls", until=START + timedelta(hours=1))["total"] == 0
    assert layer.changes("recalls", kinds=["added"])["total"] == 4
    page = layer.changes("recalls", limit=1, offset=3)
    assert page["total"] == 4 and page["changes"] == [d]


def test_mcp_tools(layer):
    async def session():
        async with Client(create_server(layer)) as client:
            tools = [t.name for t in (await client.list_tools()).tools]
            found = await client.call_tool("query", {"table": "recalls", "q": "b2"})
            missing = await client.call_tool("get_record", {"record_id": "toy:99"})
            return tools, found, missing

    tools, found, missing = asyncio.run(session())
    assert tools == ["list_sources", "query", "changes", "get_record", "as_of"]
    assert found.structured_content["records"][0]["record_id"] == "toy:1"
    assert found.structured_content["citation"]
    assert missing.is_error and "toy:99" in missing.content[0].text


def test_record_id_may_contain_slashes(world):
    world.publish([{"id": "SR/03768/26", "title": "helmet"}])
    response = TestClient(create_app(Layer(world.store))).get("/record/toy:SR/03768/26")
    assert response.status_code == 200 and response.json()["record_id"] == "toy:SR/03768/26"


def test_second_edit_on_the_dated_day_is_not_silent(world):
    world.publish([{"id": 1, "title": "a", "updated": "2026-01-01"}])
    world.publish([{"id": 1, "title": "b", "updated": "2026-01-01"}], days=0.25)
    world.publish([{"id": 1, "title": "c", "updated": "2026-01-01"}], days=2)
    world.publish([{"id": 1, "title": "d", "updated": "2026-01-01"}], days=1)
    assert [c["silent"] for c in Layer(world.store).changes("recalls")["changes"]] == [True, False, False]
