"""Settings, all read from environment variables."""

import os
from pathlib import Path

from ogdl import __version__


def data_dir() -> Path:
    return Path(os.environ.get("OGDL_DATA", "data"))


def user_agent() -> str:
    """Identify the collector. Set OGDL_CONTACT to an address publishers can write to."""
    contact = os.environ.get("OGDL_CONTACT", "").strip()
    return f"open-gov-data-layer/{__version__}" + (f" (contact: {contact})" if contact else "")
