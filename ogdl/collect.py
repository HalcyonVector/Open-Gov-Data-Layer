"""Runs a source: fetch, keep the raw bytes, compare with what is stored, append the differences."""

import hashlib
import json
import logging
import time
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from ogdl.http import Http, Page, SourceError, StaleCopy
from ogdl.sources import Source
from ogdl.store import Change, Fetch, RawPage, Store

log = logging.getLogger("ogdl")

#: Incremental fetches look back past the last success, in case the publisher backdates an edit.
OVERLAP = timedelta(days=7)

#: A full snapshot missing more known records than this is treated as a broken download. Without the
#: check a truncated file would mark thousands of records as removed. `accept_removals` overrides it
#: after a person has confirmed that the publisher really did remove them.
MAX_REMOVED_SHARE = 0.02
MAX_REMOVED_FLOOR = 5


def content_hash(record: dict[str, Any], volatile: frozenset[str] = frozenset()) -> str:
    """Hash the publisher's own fields, not ours, so editing a plugin never looks like a data change."""
    stable = {k: v for k, v in record.items() if k not in volatile}
    text = json.dumps(stable, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def plan(
    source: Source, store: Store, now: datetime, force_full: bool = False
) -> tuple[Literal["full", "incremental"], datetime | None]:
    """Decide the mode, and the date to fetch changes since (None means from the start)."""
    succeeded = [f for f in store.fetches(source.name) if f.status == "ok"]
    since = succeeded[-1].fetched_at - OVERLAP if succeeded else None
    if not source.snapshot:
        return "incremental", None if force_full else since
    full = [f for f in succeeded if f.mode == "full"]
    # One hour of slack so a weekly snapshot is not skipped because cron ran slightly early.
    due = not full or now - full[-1].fetched_at >= timedelta(days=source.full_every_days, hours=-1)
    if force_full or not source.incremental or due:
        return "full", None
    return "incremental", since


def diff(
    source: Source,
    store: Store,
    fetch_id: str,
    fetched_at: datetime,
    pages: list[tuple[RawPage, list[dict]]],
    full: bool,
    accept_removals: bool = False,
) -> list[Change]:
    """Compare fetched records with the stored state and return only what is different."""
    known = store.current_hashes(source.name, source.table)
    changes: dict[str, Change] = {}
    seen: set[str] = set()
    for page, records in pages:
        for record in records:
            item = source.normalize(record)
            record_id = f"{source.name}:{item.native_id}"
            if record_id in seen:
                raise SourceError(f"{record_id} appears twice in one fetch")
            seen.add(record_id)
            digest = content_hash(record, source.volatile_fields)
            if known.get(record_id) == digest:
                continue
            changes[record_id] = Change(
                record_id=record_id,
                source=source.name,
                native_id=item.native_id,
                fetched_at=fetched_at,
                published_at=item.published_at,
                source_url=page.url,
                raw_sha256=page.sha256,
                license=source.license,
                payload=json.dumps({**item.fields, "original": record}, ensure_ascii=False),
                content_hash=digest,
                change="changed" if record_id in known else "added",
                fetch_id=fetch_id,
            )
    if full:
        missing = known.keys() - seen
        allowed = max(MAX_REMOVED_FLOOR, len(known) * MAX_REMOVED_SHARE)
        if not seen or (len(missing) > allowed and not accept_removals):
            raise SourceError(f"refusing a snapshot of {len(seen)} records that lacks {len(missing)} known ones")
        page = pages[0][0]
        for record_id in sorted(missing):
            changes[record_id] = Change(
                record_id=record_id,
                source=source.name,
                native_id=record_id.partition(":")[2],
                fetched_at=fetched_at,
                published_at=None,
                source_url=page.url,
                raw_sha256=page.sha256,
                license=source.license,
                payload="{}",
                content_hash="",
                change="removed",
                fetch_id=fetch_id,
            )
    return list(changes.values())


def run(source: Source, store: Store, http: Http, force_full: bool = False, accept_removals: bool = False) -> Fetch:
    """Run one source. Any failure becomes a manifest row with status=error, never an exception."""
    started = time.monotonic()
    fetched_at = datetime.now(UTC)
    mode, since = plan(source, store, fetched_at, force_full)
    fetch = Fetch(
        fetch_id=f"{fetched_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}",
        source=source.name,
        table_name=source.table,
        mode=mode,
        status="ok",
        fetched_at=fetched_at,
    )
    http.newest = _newest(source, store)
    try:
        downloaded: list[Page] = list(source.fetch(http, since))
        for number, page in enumerate(downloaded):
            raw = store.write_raw(source.name, fetch.fetch_id, number, fetched_at, page.url, page.body)
            fetch.pages.append(raw.model_copy(update={"last_modified": page.last_modified}))
        fetch.records = sum(len(p.records) for p in downloaded)
        pairs = [(raw, page.records) for raw, page in zip(fetch.pages, downloaded, strict=True)]
        _apply(source, store, fetch, pairs, accept_removals)
    except StaleCopy as error:
        fetch.status, fetch.error = "stale", str(error)
    except Exception as error:  # noqa: BLE001 - one broken source must not stop the others
        log.debug("fetch failed", exc_info=True)
        fetch.status = "error"
        fetch.error = f"{type(error).__name__}: {error}"[:500]
    fetch.duration_s = round(time.monotonic() - started, 2)
    store.append_fetch(fetch)
    return fetch


def _newest(source: Source, store: Store) -> dict[str, datetime]:
    """The newest Last-Modified stored so far for each URL."""
    newest: dict[str, datetime] = {}
    for fetch in store.fetches(source.name):
        for page in fetch.pages:
            if fetch.status == "ok" and page.last_modified:
                newest[page.url] = max(page.last_modified, newest.get(page.url, page.last_modified))
    return newest


def _refuse_stale(source: Source, store: Store, pages: list[RawPage], full: bool) -> None:
    """Raise StaleCopy if a cache served something older than what is already stored."""
    newest = _newest(source, store)
    for page in pages:
        if page.last_modified and page.last_modified < newest.get(page.url, page.last_modified):
            raise StaleCopy(f"got the copy from {page.last_modified}, already have {newest[page.url]}")
    if full and not any(page.last_modified for page in pages):
        # Without the header, a whole snapshot going back to exactly the bytes of an earlier one is
        # a cache serving an old copy, not a publisher undoing every edit.
        past = [[p.sha256 for p in f.pages] for f in store.fetches(source.name) if (f.status, f.mode) == ("ok", "full")]
        served = [page.sha256 for page in pages]
        if served in past and served != past[-1]:
            raise StaleCopy("this is a snapshot from before the latest one")


def _apply(
    source: Source, store: Store, fetch: Fetch, pages: list[tuple[RawPage, list[dict]]], accept_removals: bool
) -> None:
    full = fetch.mode == "full"
    _refuse_stale(source, store, [page for page, _ in pages], full)
    changes = diff(source, store, fetch.fetch_id, fetch.fetched_at, pages, full, accept_removals)
    store.write_changes(source.table, changes)
    kinds = [c.change for c in changes]
    fetch.added, fetch.changed, fetch.removed = (kinds.count(k) for k in ("added", "changed", "removed"))


def collect(
    sources: Iterable[Source], store: Store, force_full: bool = False, accept_removals: bool = False
) -> list[Fetch]:
    results = []
    with Http() as http:
        for source in sources:
            fetch = run(source, store, http, force_full, accept_removals)
            log.info(
                "%s %s %s: %d records, +%d ~%d -%d in %.1fs%s",
                fetch.source, fetch.mode, fetch.status, fetch.records, fetch.added, fetch.changed,
                fetch.removed, fetch.duration_s, f" ({fetch.error})" if fetch.error else "",
            )  # fmt: skip
            results.append(fetch)
    return results


def rebuild(store: Store, target: Store, sources: dict[str, Source]) -> int:
    """Replay every successful fetch from its raw bytes into an empty store.

    Used after a plugin's normalize() improves, and as proof that the tables follow from the raw files.
    """
    if target.manifest_path.exists() or target.tables():
        raise ValueError(f"{target.root} is not empty")
    replayed = 0
    for fetch in store.fetches():
        if fetch.status == "ok":
            source = sources[fetch.source]
            pages = [(page, source.parse(store.read_raw(page))) for page in fetch.pages]
            # Whatever was accepted when it was collected is accepted again.
            try:
                _apply(source, target, fetch, pages, accept_removals=True)
                replayed += 1
            except StaleCopy as error:
                fetch.status, fetch.error = "stale", str(error)
                fetch.added = fetch.changed = fetch.removed = 0
        target.append_fetch(fetch)
    return replayed
