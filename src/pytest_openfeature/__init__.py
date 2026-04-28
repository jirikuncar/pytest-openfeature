"""pytest-openfeature: drive pytest configuration from an OpenFeature provider."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from pytest_openfeature._public import get_resolution

try:
    __version__ = version("pytest-openfeature")
except PackageNotFoundError:  # pragma: no cover - source checkouts only
    __version__ = "0.0.0+unknown"

__all__ = ["__version__", "get_resolution"]
