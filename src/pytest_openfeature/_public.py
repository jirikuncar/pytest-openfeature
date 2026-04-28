"""Public, importable helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest
    from openfeature.flag_evaluation import FlagEvaluationDetails


_RESOLUTIONS_KEY = "pytest_openfeature_resolutions"


def get_resolution(
    config: pytest.Config, dest: str
) -> FlagEvaluationDetails | None:
    """Return the FlagEvaluationDetails for ``dest`` if it was resolved.

    ``dest`` is the pytest option name (e.g. ``randomly_seed``), not the
    OpenFeature flag key.
    """
    resolutions = config.stash.get(_resolutions_stash_key(), {})  # type: ignore[arg-type]
    return resolutions.get(dest)


def _resolutions_stash_key():
    """Lazy import to avoid circular deps with the plugin module."""
    from pytest_openfeature._plugin import RESOLUTIONS_STASH

    return RESOLUTIONS_STASH
