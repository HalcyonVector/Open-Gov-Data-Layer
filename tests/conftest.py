import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from ogdl import collect
from ogdl.http import Http
from ogdl.sources.base import Normalized, Source
from ogdl.store import Fetch, Store

FIXTURES = Path(__file__).parent / "fixtures"
START = datetime(2026, 1, 1, tzinfo=UTC)


class Toy(Source):
    """A publisher whose content the test controls."""

    name = "toy"
    table = "recalls"
    title = "Toy"
    homepage = license_url = "https://example.test"
    license = "CC0"
    incremental = True
    volatile_fields = frozenset({"viewed"})

    def fetch(self, http, since) -> Iterator:
        yield http.get("https://example.test/feed", self.parse)

    def normalize(self, record) -> Normalized:
        published = record.get("published")
        return Normalized(
            str(record["id"]),
            datetime.fromisoformat(published).replace(tzinfo=UTC) if published else None,
            {"title": record["title"], "last_updated": record.get("updated")},
        )


class World:
    """A store, a fake publisher and a clock."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch):
        self.store = Store(root)
        self.source = Toy()
        self.now = START
        self.body: bytes | int = b"[]"
        self.headers: dict[str, str] = {}
        world = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return world.now

        monkeypatch.setattr(collect, "datetime", Clock)

    def respond(self, _: httpx.Request) -> httpx.Response:
        if isinstance(self.body, int):
            return httpx.Response(self.body)
        return httpx.Response(200, content=self.body, headers=self.headers)

    def publish(self, records: list[dict] | int, *, days: float = 0, full: bool = True) -> Fetch:
        """Move the clock, change what the publisher serves, and collect."""
        self.now += timedelta(days=days)
        self.body = records if isinstance(records, int) else json.dumps(records).encode()
        with Http(httpx.MockTransport(self.respond), sleep=lambda _: None) as http:
            return collect.run(self.source, self.store, http, force_full=full)


@pytest.fixture
def world(tmp_path, monkeypatch) -> World:
    monkeypatch.setattr("ogdl.query.SOURCES", {"toy": Toy()})
    return World(tmp_path / "data", monkeypatch)


def items(*titles: str) -> list[dict]:
    return [{"id": i, "title": title} for i, title in enumerate(titles)]
