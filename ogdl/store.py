"""Files on disk. Everything except the manifest is written once and never touched again.

raw/<source>/<yyyy>/<mm>/<dd>/<fetch_id>-<page>.json.zst   exact bytes received
tables/<source>/<table>/<fetch_id>.parquet                 records added, changed or removed by a fetch
manifest.parquet                                           one row per fetch, including failures

Current state, history and as-of views are all derived from the change files with DuckDB.
"""

import hashlib
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import zstandard
from pydantic import AwareDatetime, BaseModel

TIMESTAMP = pa.timestamp("us", tz="UTC")

CHANGE_SCHEMA = pa.schema(
    [
        ("record_id", pa.string()),
        ("source", pa.string()),
        ("native_id", pa.string()),
        ("fetched_at", TIMESTAMP),
        ("published_at", TIMESTAMP),
        ("source_url", pa.string()),
        ("raw_sha256", pa.string()),
        ("license", pa.string()),
        ("payload", pa.string()),
        ("content_hash", pa.string()),
        ("change", pa.string()),
        ("fetch_id", pa.string()),
    ]
)

PAGE_TYPE = pa.struct(
    [
        ("url", pa.string()),
        ("sha256", pa.string()),
        ("path", pa.string()),
        ("bytes", pa.int64()),
        ("last_modified", TIMESTAMP),
    ]
)

MANIFEST_SCHEMA = pa.schema(
    [
        ("fetch_id", pa.string()),
        ("source", pa.string()),
        ("table_name", pa.string()),
        ("mode", pa.string()),
        ("status", pa.string()),
        ("fetched_at", TIMESTAMP),
        ("duration_s", pa.float64()),
        ("pages", pa.list_(PAGE_TYPE)),
        ("records", pa.int64()),
        ("added", pa.int64()),
        ("changed", pa.int64()),
        ("removed", pa.int64()),
        ("error", pa.string()),
    ]
)


class Change(BaseModel):
    """The common record envelope, plus what happened to the record in this fetch."""

    record_id: str
    source: str
    native_id: str
    fetched_at: AwareDatetime
    published_at: AwareDatetime | None
    source_url: str
    raw_sha256: str
    license: str
    payload: str
    content_hash: str
    change: Literal["added", "changed", "removed"]
    fetch_id: str


class RawPage(BaseModel):
    url: str
    sha256: str
    path: str
    bytes: int
    #: The publisher's Last-Modified header, when it sends one.
    last_modified: AwareDatetime | None = None


class Fetch(BaseModel):
    """One manifest row."""

    fetch_id: str
    source: str
    table_name: str
    mode: Literal["full", "incremental"]
    #: stale means an outdated cached copy was served, so nothing was stored from it.
    status: Literal["ok", "error", "stale"]
    fetched_at: AwareDatetime
    duration_s: float = 0.0
    pages: list[RawPage] = []
    records: int = 0
    added: int = 0
    changed: int = 0
    removed: int = 0
    error: str | None = None


def _replace(path: Path, write: Any) -> None:
    """Write next to the target, then swap, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    write(temporary)
    os.replace(temporary, path)


def _sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


class Store:
    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.manifest_path = self.root / "manifest.parquet"

    # Raw payloads

    def write_raw(self, source: str, fetch_id: str, page: int, fetched_at: datetime, url: str, body: bytes) -> RawPage:
        """Save the exact bytes, or point at the earlier file if this payload was already stored."""
        sha256 = hashlib.sha256(body).hexdigest()
        path = self._known_raw(source).get(sha256)
        if path is None:
            path = f"raw/{source}/{fetched_at:%Y/%m/%d}/{fetch_id}-{page:03d}.json.zst"
            compressed = zstandard.ZstdCompressor(level=10).compress(body)
            _replace(self.root / path, lambda target: target.write_bytes(compressed))
        return RawPage(url=url, sha256=sha256, path=path, bytes=len(body))

    def read_raw(self, page: RawPage) -> bytes:
        body = zstandard.ZstdDecompressor().decompress((self.root / page.path).read_bytes())
        if hashlib.sha256(body).hexdigest() != page.sha256:
            raise ValueError(f"{page.path} does not match its recorded SHA-256")
        return body

    def _known_raw(self, source: str) -> dict[str, str]:
        return {p.sha256: p.path for f in self.fetches(source) for p in f.pages}

    # Manifest

    def fetches(self, source: str | None = None) -> list[Fetch]:
        """Every fetch, oldest first."""
        if not self.manifest_path.exists():
            return []
        rows = [Fetch(**row) for row in pq.read_table(self.manifest_path).to_pylist()]
        return [row for row in rows if source in (None, row.source)]

    def append_fetch(self, fetch: Fetch) -> None:
        rows = [f.model_dump() for f in [*self.fetches(), fetch]]
        table = pa.Table.from_pylist(rows, schema=MANIFEST_SCHEMA)
        _replace(self.manifest_path, lambda target: pq.write_table(table, target, compression="zstd"))

    # Change files

    def write_changes(self, table: str, changes: list[Change]) -> None:
        if not changes:
            return
        first = changes[0]
        path = self.root / "tables" / first.source / table / f"{first.fetch_id}.parquet"
        data = pa.Table.from_pylist([c.model_dump() for c in changes], schema=CHANGE_SCHEMA)
        _replace(path, lambda target: pq.write_table(data, target, compression="zstd"))

    def tables(self) -> list[str]:
        return sorted({p.parent.name for p in self.root.glob("tables/*/*/*.parquet")})

    def current_hashes(self, source: str, table: str) -> dict[str, str]:
        with self.connect(table) as con:
            query = "SELECT record_id, content_hash FROM history WHERE valid_to IS NULL AND source = ?"
            return dict(con.execute(query, [source]).fetchall())

    def connect(self, table: str) -> duckdb.DuckDBPyConnection:
        """An in-memory DuckDB connection with a `history` view over one table's change files."""
        con = duckdb.connect()
        con.execute("SET TimeZone = 'UTC'")
        files = sorted(self.root.glob(f"tables/*/{table}/*.parquet"))
        if files:
            listing = ", ".join(_sql_string(f.as_posix()) for f in files)
            con.execute(f"CREATE VIEW changes AS SELECT * FROM read_parquet([{listing}])")
        else:
            con.register("changes", CHANGE_SCHEMA.empty_table())
        con.execute(
            """
            CREATE VIEW history AS
            SELECT * EXCLUDE (change, next_at), fetched_at AS valid_from, next_at AS valid_to
            FROM (
                SELECT *, lead(fetched_at) OVER (PARTITION BY record_id ORDER BY fetched_at, fetch_id) AS next_at
                FROM changes
            )
            WHERE change <> 'removed'
            """
        )
        return con
