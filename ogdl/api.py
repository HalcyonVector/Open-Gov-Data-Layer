"""HTTP API. Interactive docs are generated at /docs."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from ogdl import __version__
from ogdl.config import data_dir
from ogdl.query import MAX_LIMIT, BadQuery, Layer, NotFound
from ogdl.store import Store

Filters = Annotated[
    list[str],
    Query(description="field:text pairs matched against the payload, for example country:US. Repeatable."),
]
Kinds = Annotated[Sequence[str], Query(description="added, changed or removed. Repeatable.")]
Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Offset = Annotated[int, Query(ge=0)]


def _filters(pairs: list[str]) -> dict[str, str]:
    filters = {}
    for pair in pairs:
        name, separator, value = pair.partition(":")
        if not separator:
            raise BadQuery(f"filter {pair!r} is not in the form field:text")
        filters[name] = value
    return filters


def create_app(layer: Layer | None = None) -> FastAPI:
    layer = layer or Layer(Store(data_dir()))
    app = FastAPI(
        title="Open Gov Data Layer",
        version=__version__,
        description="Public government feeds with every version of every record, and where each one came from.",
    )

    @app.exception_handler(NotFound)
    def not_found(_: Request, error: NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 404)

    @app.exception_handler(BadQuery)
    def bad_query(_: Request, error: BadQuery) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 422)

    @app.get("/sources")
    def sources() -> dict[str, Any]:
        """Every source, its licence, and when it was last collected successfully."""
        return layer.list_sources()

    @app.get("/query/{table}")
    def query(
        table: str,
        source: str | None = None,
        q: str | None = None,
        filter: Filters = [],  # noqa: B006 - FastAPI copies the default
        published_after: datetime | None = None,
        published_before: datetime | None = None,
        updated_after: date | None = None,
        updated_before: date | None = None,
        limit: Limit = 50,
        offset: Offset = 0,
        include_original: bool = False,
    ) -> dict[str, Any]:
        """The latest version of each record. `q` searches title, products, hazard and category."""
        return layer.query(
            table, source=source, q=q, filters=_filters(filter), published_after=published_after,
            published_before=published_before, updated_after=updated_after,
            updated_before=updated_before, limit=limit, offset=offset, include_original=include_original,
        )  # fmt: skip

    @app.get("/changes")
    def changes(
        table: str,
        since: datetime | None = None,
        until: datetime | None = None,
        source: str | None = None,
        kind: Kinds = ("changed", "removed"),
        silent: bool | None = None,
        limit: Limit = 50,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """What publishers edited or removed, with the text before and after.

        `silent=true` keeps only edits whose own "last updated" date did not move.
        """
        return layer.changes(
            table, since=since, until=until, source=source, kinds=kind, silent=silent, limit=limit, offset=offset
        )

    @app.get("/record/{record_id:path}")
    def record(record_id: str) -> dict[str, Any]:
        """One record with its full history and the fields that changed in each version."""
        return layer.get_record(record_id)

    @app.get("/asof")
    def as_of(
        table: str,
        ts: datetime,
        source: str | None = None,
        q: str | None = None,
        filter: Filters = [],  # noqa: B006 - FastAPI copies the default
        limit: Limit = 50,
        offset: Offset = 0,
        include_original: bool = False,
    ) -> dict[str, Any]:
        """The table as it was at `ts`. Times without a zone are read as UTC."""
        return layer.as_of(
            table, ts, source=source, q=q, filters=_filters(filter), limit=limit, offset=offset,
            include_original=include_original,
        )  # fmt: skip

    return app
