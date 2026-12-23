"""The plugin contract. One file in this folder = one source."""

import json
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from ogdl.http import Http, Page, SourceError


@dataclass(frozen=True)
class Normalized:
    """What a plugin extracts from one publisher record."""

    native_id: str
    published_at: datetime | None
    fields: dict[str, Any] = field(default_factory=dict)


class Source(ABC):
    name: ClassVar[str]
    table: ClassVar[str]
    title: ClassVar[str]
    homepage: ClassVar[str]
    license: ClassVar[str]
    license_url: ClassVar[str]
    cadence: ClassVar[str] = "daily"

    #: Incremental sources can ask only for records touched since a date. A full snapshot is still
    #: taken every `full_every_days`, because only a full snapshot can reveal a deleted record.
    incremental: ClassVar[bool] = False
    full_every_days: ClassVar[int] = 7

    #: False when the publisher offers no complete download. Such a source never reports deletions.
    snapshot: ClassVar[bool] = True

    #: Publisher fields that change without the record changing. Left out of the content hash.
    volatile_fields: ClassVar[frozenset[str]] = frozenset()

    @abstractmethod
    def fetch(self, http: Http, since: datetime | None) -> Iterator[Page]:
        """Yield every page. `since` is None for a full snapshot."""

    @abstractmethod
    def normalize(self, record: dict[str, Any]) -> Normalized:
        """Map one publisher record to the shared field names."""

    def parse(self, body: bytes) -> list[dict[str, Any]]:
        """Turn raw bytes into publisher records. The default handles a plain JSON array."""
        try:
            records = json.loads(body)
        except ValueError as error:
            raise SourceError(f"not valid JSON: {error}") from error
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            raise SourceError("expected a JSON array of objects")
        return records
