"""Read side. The HTTP API and the MCP server are thin wrappers around this class."""

import json
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ogdl.sources import SOURCES
from ogdl.store import Store

MAX_LIMIT = 1000
ENVELOPE = (
    "record_id, source, native_id, fetched_at, published_at, source_url, raw_sha256, license, "
    "valid_from, valid_to, payload"
)
CHANGE_KINDS = ("added", "changed", "removed")

#: How long a source may go without a success before it is reported as stale.
#: Two missed daily runs are tolerated, because a cache can serve an old file on any single day.
STALE_AFTER = {"daily": timedelta(days=2, hours=12)}


class NotFound(Exception):
    """The table or record does not exist."""


class BadQuery(Exception):
    """The request cannot be understood."""


def _aware(value: datetime) -> datetime:
    """Read a timestamp without a zone as UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class Layer:
    def __init__(self, store: Store):
        self.store = store

    def list_sources(self) -> dict[str, Any]:
        """Every plugin with its licence and the health of its collector."""
        sources = []
        for source in SOURCES.values():
            fetches = self.store.fetches(source.name)
            succeeded = [f for f in fetches if f.status == "ok"]
            last = succeeded[-1].fetched_at if succeeded else None
            streak = 0
            for fetch in reversed(fetches):
                if fetch.status == "ok":
                    break
                streak += fetch.status == "error"
            sources.append(
                {
                    "source": source.name,
                    "table": source.table,
                    "title": source.title,
                    "homepage": source.homepage,
                    "license": source.license,
                    "license_url": source.license_url,
                    "cadence": source.cadence,
                    "health": {
                        "records": len(self.store.current_hashes(source.name, source.table)),
                        "first_success": succeeded[0].fetched_at if succeeded else None,
                        "last_success": last,
                        "stale": last is None or datetime.now(UTC) - last > STALE_AFTER[source.cadence],
                        "error_streak": streak,
                        "last_error": next(f.error for f in reversed(fetches) if f.status == "error")
                        if streak
                        else None,
                    },
                    "citation": [
                        {
                            "source": source.name,
                            "url": page.url,
                            "fetched_at": succeeded[-1].fetched_at,
                            "license": source.license,
                            "raw_sha256": page.sha256,
                        }
                        for page in (succeeded[-1].pages if succeeded else [])
                    ],
                }
            )
        return {"sources": sources}

    def query(self, table: str, **options: Any) -> dict[str, Any]:
        """The latest version of each record in a table."""
        return self._select(table, "valid_to IS NULL", [], **options)

    def as_of(self, table: str, ts: datetime, **options: Any) -> dict[str, Any]:
        """The table as this layer had it at a moment in the past."""
        ts = _aware(ts)
        result = self._select(table, "valid_from <= ? AND (valid_to IS NULL OR valid_to > ?)", [ts, ts], **options)
        starts = [f.fetched_at for f in self.store.fetches() if f.table_name == table and f.status == "ok"]
        return {"as_of": ts, "observed_since": min(starts, default=None), **result}

    def changes(
        self,
        table: str,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        source: str | None = None,
        kinds: Sequence[str] = ("changed", "removed"),
        silent: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """What publishers edited or removed, newest first, with the text before and after.

        An edit is silent when the publisher's own "last updated" date did not move and is older than
        the edit. For a source without
        such a date this is unknown (None), and those edits are in neither the silent nor the open group.
        """
        self._check(table, limit, offset)
        if not kinds or not set(kinds) <= set(CHANGE_KINDS):
            raise BadQuery(f"kinds must be some of {', '.join(CHANGE_KINDS)}")
        where, params = [f"change IN ({', '.join('?' * len(kinds))})"], list(kinds)
        if source:
            where.append("source = ?")
            params.append(source)
        if since:
            where.append("fetched_at >= ?")
            params.append(_aware(since))
        if until:
            where.append("fetched_at < ?")
            params.append(_aware(until))
        clause = " AND ".join(where)
        picked = (
            # Only touch records with a matching change, so the first collection is not scanned in full.
            "WITH steps AS (SELECT *, lag(payload) OVER versions AS previous, "
            "lag(fetched_at) OVER versions AS previous_at "
            f"FROM changes WHERE record_id IN (SELECT record_id FROM changes WHERE {clause}) "
            "WINDOW versions AS (PARTITION BY record_id ORDER BY fetched_at, fetch_id)), "
            "picked AS (SELECT *, CASE WHEN change = 'changed' THEN "
            "(payload->>'last_updated') = (previous->>'last_updated') "
            # The edit came after the previous fetch, so a date from that day or later is still right.
            "AND try_cast(payload->>'last_updated' AS DATE) < previous_at::DATE END AS silent "
            f"FROM steps WHERE {clause}) "
        )
        params = params * 2
        only = "" if silent is None else f"WHERE silent = {bool(silent)}"
        with self.store.connect(table) as con:
            summary = con.execute(
                f"{picked} SELECT source, change, count(*), count(*) FILTER (silent) FROM picked {only} "
                "GROUP BY ALL ORDER BY ALL",
                params,
            ).fetchall()
            rows = (
                con.sql(
                    f"{picked} SELECT * FROM picked {only} ORDER BY fetched_at DESC, record_id "
                    f"LIMIT {int(limit)} OFFSET {int(offset)}",
                    params=params,
                )
                .to_arrow_table()
                .to_pylist()
            )
        return {
            "table": table,
            "total": sum(row[2] for row in summary),
            "summary": [{"source": s, "change": c, "count": n, "silent": q} for s, c, n, q in summary],
            "limit": limit,
            "offset": offset,
            "changes": [_describe(row) for row in rows],
            "citation": _citations(rows),
        }

    def _check(self, table: str, limit: int, offset: int) -> None:
        if table not in {s.table for s in SOURCES.values()}:
            raise NotFound(f"no table {table!r}")
        if not 1 <= limit <= MAX_LIMIT or offset < 0:
            raise BadQuery(f"limit must be 1 to {MAX_LIMIT} and offset must not be negative")

    def get_record(self, record_id: str) -> dict[str, Any]:
        """One record with every version seen, oldest first, and the fields that changed each time."""
        source = SOURCES.get(record_id.partition(":")[0])
        rows = []
        if source:
            with self.store.connect(source.table) as con:
                sql = f"SELECT {ENVELOPE} FROM history WHERE record_id = $1 ORDER BY valid_from"
                rows = con.sql(sql, params=[record_id]).to_arrow_table().to_pylist()
        if not rows:
            raise NotFound(f"no record {record_id!r}")
        versions = [_present(row, include_original=True) for row in rows]
        for before, after in zip([None, *versions], versions, strict=False):
            after["changed_fields"] = _changed_fields(before, after) if before else []
        return {
            "record_id": record_id,
            "removed_by_publisher": versions[-1]["valid_to"] is not None,
            "versions": versions,
            "citation": _citations(versions),
        }

    def _select(
        self,
        table: str,
        condition: str,
        params: list[Any],
        *,
        source: str | None = None,
        q: str | None = None,
        filters: dict[str, str] | None = None,
        published_after: datetime | None = None,
        published_before: datetime | None = None,
        updated_after: date | None = None,
        updated_before: date | None = None,
        limit: int = 50,
        offset: int = 0,
        include_original: bool = False,
    ) -> dict[str, Any]:
        self._check(table, limit, offset)
        where, params = [condition], list(params)
        if source:
            where.append("source = ?")
            params.append(source)
        if q:
            # Search the text a reader sees, not the JSON around it.
            where.append(
                "contains(lower(concat_ws(' ', payload->>'title', payload->>'product_names', "
                "payload->>'hazard', payload->>'category')), lower(?))"
            )
            params.append(q)
        for name, value in (filters or {}).items():
            if not re.fullmatch(r"[a-z_]+", name):
                raise BadQuery(f"bad filter name {name!r}")
            where.append(f"contains(lower(payload->>'{name}'), lower(?))")
            params.append(value)

        # A record without a date can match no date range. Count those, so they are not dropped unnoticed.
        dated, date_params, undated = [], [], []
        published, updated = "published_at", "try_cast(payload->>'last_updated' AS DATE)"
        for column, operator, value in (
            (published, ">=", published_after and _aware(published_after)),
            (published, "<", published_before and _aware(published_before)),
            (updated, ">=", updated_after),
            (updated, "<", updated_before),
        ):
            if value:
                dated.append(f"{column} {operator} ?")
                date_params.append(value)
                undated.append(f"{column} IS NULL")
        base, base_params = " AND ".join(f"({w})" for w in where), list(params)
        clause, params = " AND ".join([base, *dated]), params + date_params
        with self.store.connect(table) as con:
            total = con.execute(f"SELECT count(*) FROM history WHERE {clause}", params).fetchall()[0][0]
            skipped = []
            if undated:
                skipped = con.execute(
                    f"SELECT source, count(*) FROM history WHERE {base} AND ({' OR '.join(undated)}) "
                    "GROUP BY source ORDER BY source",
                    base_params,
                ).fetchall()
            for name in filters or {}:
                # An unknown field would otherwise look like a search with no results.
                known = f"SELECT 1 FROM history WHERE json_exists(payload, '$.{name}') LIMIT 1"
                if not total and not con.execute(known).fetchall():
                    raise BadQuery(f"no record has a field named {name!r}")
            rows = (
                con.sql(
                    f"SELECT {ENVELOPE} FROM history WHERE {clause} "
                    "ORDER BY coalesce(published_at, try_cast(payload->>'last_updated' AS DATE)) DESC NULLS LAST, "
                    f"record_id LIMIT {int(limit)} OFFSET {int(offset)}",
                    params=params,
                )
                .to_arrow_table()
                .to_pylist()
            )
        records = [_present(row, include_original) for row in rows]
        return {
            "table": table,
            "total": total,
            "undated_excluded": dict(skipped),
            "limit": limit,
            "offset": offset,
            "records": records,
            "citation": _citations(records),
        }


def _present(row: dict[str, Any], include_original: bool) -> dict[str, Any]:
    payload = json.loads(row["payload"])
    if not include_original:
        payload.pop("original", None)
    return {**row, "payload": payload}


def _describe(row: dict[str, Any]) -> dict[str, Any]:
    """One change, with the publisher's own fields before and after."""
    new, old = json.loads(row["payload"]), json.loads(row["previous"] or "{}")
    before, after = old.get("original", {}), new.get("original", {})
    names = sorted(before.keys() | after.keys()) if row["change"] == "changed" else []
    shown = new if after else old
    return {
        "record_id": row["record_id"],
        "change": row["change"],
        "seen_at": row["fetched_at"],
        "silent": row["silent"],
        "title": shown.get("title"),
        "url": shown.get("url"),
        "fields": {n: {"before": before.get(n), "after": after.get(n)} for n in names if before.get(n) != after.get(n)},
        "raw_sha256": row["raw_sha256"],
    }


def _changed_fields(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Names of the publisher's own fields that differ between two versions."""
    old, new = before["payload"]["original"], after["payload"]["original"]
    return sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))


def _citations(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One citation per raw payload the records came from."""
    unique = {
        (r["raw_sha256"], r["fetched_at"]): {
            "source": r["source"],
            "url": r["source_url"],
            "fetched_at": r["fetched_at"],
            "license": r["license"],
            "raw_sha256": r["raw_sha256"],
        }
        for r in records
    }
    return list(unique.values())
