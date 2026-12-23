from datetime import UTC, datetime, timedelta

import httpx
import pytest
from conftest import Toy, items

from ogdl import collect
from ogdl.http import Http, SourceError
from ogdl.store import Store


def counts(fetch):
    return fetch.added, fetch.changed, fetch.removed


def test_only_differences_are_stored(world):
    assert counts(world.publish(items("a", "b"))) == (2, 0, 0)
    assert counts(world.publish(items("a", "b"), days=1)) == (0, 0, 0)
    assert counts(world.publish(items("a", "B"), days=1)) == (0, 1, 0)
    assert len(list(world.store.root.glob("tables/**/*.parquet"))) == 2


def test_removed_and_restored(world):
    world.publish(items(*"abcdefghijkl"))
    assert counts(world.publish(items(*"abcdefghijk"), days=1)) == (0, 0, 1)
    assert "toy:11" not in world.store.current_hashes("toy", "recalls")
    assert counts(world.publish(items(*"abcdefghijkl", "new"), days=1)) == (2, 0, 0)


def test_incremental_fetch_never_marks_records_removed(world):
    world.publish(items("a", "b"))
    fetch = world.publish(items("a"), days=1, full=False)
    assert fetch.mode == "incremental"
    assert counts(fetch) == (0, 0, 0)


def test_truncated_snapshot_is_refused(world):
    world.publish(items(*"abcdefghij"))
    # New records must not hide missing ones.
    moved = [{"id": i + 7, "title": "x"} for i in range(10)]
    assert world.publish(moved, days=1).status == "error"
    for broken in (items("a"), []):
        fetch = world.publish(broken, days=1)
        assert fetch.status == "error" and "refusing" in fetch.error
    assert len(world.store.current_hashes("toy", "recalls")) == 10


def test_large_removal_can_be_accepted_but_an_empty_snapshot_cannot(world):
    world.publish(items(*"abcdefghij"))
    world.body = b'[{"id": 0, "title": "a"}]'
    world.now += timedelta(days=1)
    with Http(httpx.MockTransport(world.respond), sleep=lambda _: None) as http:
        fetch = collect.run(world.source, world.store, http, force_full=True, accept_removals=True)
        assert counts(fetch) == (0, 0, 9)
        world.body = b"[]"
        assert collect.run(world.source, world.store, http, force_full=True, accept_removals=True).status == "error"


def test_source_without_snapshots_never_reports_removals(world):
    world.source.snapshot = False
    world.publish(items("a", "b"))
    fetch = world.publish(items("a"), days=30)
    assert fetch.mode == "incremental" and counts(fetch) == (0, 0, 0)


def test_old_cached_copy_is_not_mistaken_for_removals(world):
    """Seen on Canada's feed: the cache alternates between today's file and yesterday's."""
    old, new = items("a", "b"), items("A", "b", "c")
    old_date, new_date = "Tue, 22 Dec 2026 02:23:49 GMT", "Wed, 23 Dec 2026 02:27:09 GMT"
    world.headers = {"last-modified": old_date}
    world.publish(old)
    world.headers = {"last-modified": new_date}
    world.publish(new, days=1)
    world.headers = {"last-modified": old_date}
    fetch = world.publish(items("z", "b"), days=1)
    assert fetch.status == "stale" and counts(fetch) == (0, 0, 0)
    # Without the header, the exact bytes of an earlier snapshot give it away.
    world.headers = {}
    assert world.publish(old).status == "stale"
    assert world.publish(new).status == "ok"
    assert len(world.store.current_hashes("toy", "recalls")) == 3


def test_retry_gets_past_a_stale_copy(world):
    dates = iter(["Tue, 22 Dec 2026 02:23:49 GMT", "Wed, 23 Dec 2026 02:27:09 GMT"])
    waits = []
    reply = lambda _: httpx.Response(200, content=b"[]", headers={"last-modified": next(dates)})  # noqa: E731
    with Http(httpx.MockTransport(reply), sleep=waits.append) as http:
        http.newest = {"https://example.test": datetime(2026, 12, 23, tzinfo=UTC)}
        assert http.get("https://example.test", Toy().parse).last_modified.day == 23
    assert len(waits) == 1


def test_volatile_fields_are_not_changes(world):
    world.publish([{"id": 1, "title": "a", "viewed": 1}])
    assert counts(world.publish([{"id": 1, "title": "a", "viewed": 2}], days=1)) == (0, 0, 0)


def test_failure_is_recorded_and_not_raised(world):
    world.publish(items("a"))
    fetch = world.publish(503, days=1)
    assert fetch.status == "error" and "HTTP 503" in fetch.error
    assert [f.status for f in world.store.fetches("toy")] == ["ok", "error"]


def test_full_snapshot_is_taken_weekly(world):
    plan = lambda: collect.plan(world.source, world.store, world.now)  # noqa: E731
    assert plan() == ("full", None)
    world.publish(items("a"))
    world.publish(items("a"), days=3, full=False)
    assert plan() == ("incremental", world.now - collect.OVERLAP)
    assert [f.mode for f in world.store.fetches()] == ["full", "incremental"]
    assert world.publish(items("a"), days=4, full=False).mode == "full"


def test_identical_payload_is_stored_once_and_hash_is_checked(world):
    first = world.publish(items("a")).pages[0]
    second = world.publish(items("a"), days=1).pages[0]
    assert first.path == second.path
    assert world.store.read_raw(first) == b'[{"id": 0, "title": "a"}]'
    other = world.publish(items("b"), days=1).pages[0]
    (world.store.root / first.path).write_bytes((world.store.root / other.path).read_bytes())
    with pytest.raises(ValueError, match="SHA-256"):
        world.store.read_raw(first)


def test_rebuild_from_raw_gives_the_same_tables(world, tmp_path):
    world.publish(items("a", "b"))
    world.publish(500, days=1)
    world.publish(items("a", "B", "c"), days=1)
    target = Store(tmp_path / "rebuilt")
    assert collect.rebuild(world.store, target, {"toy": Toy()}) == 2

    def rows(store):
        with store.connect("recalls") as con:
            return con.execute(
                "SELECT * EXCLUDE (valid_from, valid_to, fetched_at) FROM history ORDER BY ALL"
            ).fetchall()

    assert rows(target) == rows(world.store)
    with pytest.raises(ValueError, match="not empty"):
        collect.rebuild(world.store, target, {"toy": Toy()})


def http_with(responses, waits):
    replies = iter(responses)
    return Http(httpx.MockTransport(lambda _: next(replies)), sleep=waits.append)


def test_retry_covers_errors_hidden_in_a_200():
    waits = []
    with http_with([httpx.Response(200, content=b"oops"), httpx.Response(200, content=b"[]")], waits) as http:
        assert http.get("https://example.test", Toy().parse).records == []
    assert len(waits) == 1


def test_retry_after_is_respected_and_client_errors_are_not_retried():
    waits = []
    replies = [httpx.Response(429, headers={"retry-after": "30"}), httpx.Response(404), httpx.Response(200)]
    with http_with(replies, waits) as http, pytest.raises(SourceError, match="404"):
        http.get("https://example.test", Toy().parse)
    assert waits == [30]
