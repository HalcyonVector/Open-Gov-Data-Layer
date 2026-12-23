"""Finds every Source subclass in this folder. Adding a source means adding one file."""

import importlib
import inspect
import pkgutil

from ogdl.sources.base import Normalized, Source


def _discover() -> dict[str, Source]:
    found: dict[str, Source] = {}
    for module_info in pkgutil.iter_modules(__path__):
        module = importlib.import_module(f"{__name__}.{module_info.name}")
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, Source) and not inspect.isabstract(cls) and cls.__module__ == module.__name__:
                if cls.name in found:
                    raise ValueError(f"two plugins are both named {cls.name!r}")
                found[cls.name] = cls()
    return found


SOURCES: dict[str, Source] = _discover()

__all__ = ["SOURCES", "Normalized", "Source"]
