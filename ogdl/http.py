"""HTTP client with retries. Knows nothing about individual sources."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from ogdl.config import user_agent

ATTEMPTS = 4
MAX_WAIT_SECONDS = 60


class SourceError(Exception):
    """The publisher answered, but not with usable data."""


@dataclass(frozen=True)
class Page:
    """One downloaded payload: the exact bytes, plus the records parsed from them."""

    url: str
    body: bytes
    records: list[dict[str, Any]]
    last_modified: datetime | None = None


class StaleCopy(SourceError):
    """A cache handed out an older copy than one already stored."""


def _last_modified(response: httpx.Response) -> datetime | None:
    try:
        return parsedate_to_datetime(response.headers["last-modified"])
    except (KeyError, ValueError):
        return None


class Http:
    def __init__(self, transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep):
        self._client = httpx.Client(
            headers={"User-Agent": user_agent()},
            timeout=httpx.Timeout(120, connect=20),
            follow_redirects=True,
            transport=transport,
        )
        self._sleep = sleep
        #: Newest Last-Modified already stored for each URL. Older copies are retried, then refused.
        self.newest: dict[str, datetime] = {}

    def __enter__(self) -> "Http":
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.close()

    def pause(self, seconds: float) -> None:
        """Space out requests to one publisher."""
        self._sleep(seconds)

    def get(self, url: str, parse: Callable[[bytes], list[dict[str, Any]]]) -> Page:
        """Download and parse a URL.

        Parsing happens inside the retry loop because some publishers report an outage with
        HTTP 200 and an error message in the body.
        """
        for attempt in range(1, ATTEMPTS + 1):
            wait = 2**attempt + random.random()
            try:
                response = self._client.get(url)
                if response.status_code == 429 or response.status_code >= 500:
                    retry_after = response.headers.get("retry-after", "")
                    if retry_after.isdigit():
                        wait = max(wait, int(retry_after))
                    raise SourceError(f"HTTP {response.status_code}")
                if response.status_code >= 400:
                    # A client error will not fix itself, so do not retry it.
                    raise PermanentError(f"HTTP {response.status_code}")
                modified, newest = _last_modified(response), self.newest.get(url)
                if modified and newest and modified < newest:
                    raise StaleCopy(f"got the copy from {modified}, already have {newest}")
                return Page(str(response.url), response.content, parse(response.content), modified)
            except PermanentError:
                raise
            except (httpx.TransportError, SourceError) as error:
                if attempt == ATTEMPTS:
                    if isinstance(error, StaleCopy):
                        raise
                    raise SourceError(f"{error or type(error).__name__} (after {ATTEMPTS} attempts)") from error
                self._sleep(min(wait, MAX_WAIT_SECONDS))
        raise AssertionError("unreachable")


class PermanentError(SourceError):
    """A failure that retrying cannot fix."""
