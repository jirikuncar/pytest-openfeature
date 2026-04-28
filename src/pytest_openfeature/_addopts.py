"""Inject OpenFeature-driven CLI tokens into ``args`` before pytest parses them."""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

from openfeature import api

from pytest_openfeature._coercion import _coerce_string_list

if TYPE_CHECKING:
    from openfeature.evaluation_context import EvaluationContext

    from pytest_openfeature._config import PluginSettings


def resolve_addopts(
    settings: PluginSettings,
    context: EvaluationContext,
) -> list[str]:
    """Resolve the special ``addopts`` flag (a JSON array of CLI tokens)."""
    client = api.get_client(domain=settings.domain) if settings.domain else api.get_client()
    flag_key = settings.addopts_flag_key

    try:
        details = client.get_object_details(flag_key, [], evaluation_context=context)
    except Exception as exc:
        _maybe_strict(settings, f"resolution of {flag_key!r} failed: {exc!r}")
        return []

    if getattr(details, "error_code", None):
        _maybe_strict(
            settings,
            f"resolution of {flag_key!r} returned error: "
            f"{details.error_code} {details.error_message or ''}",
        )
        return []

    try:
        return _coerce_string_list(details.value)
    except (TypeError, ValueError) as exc:
        _maybe_strict(settings, f"could not coerce addopts value: {exc}")
        return []


def splice(args: list[str], tokens: list[str], merge: str) -> None:
    """Mutate ``args`` in place per the documented merge mode.

    Mode names describe where the user's CLI args sit relative to OF tokens:
    - ``append`` (default): user CLI is appended after OF tokens, so user wins
      for last-wins (store-action) options. We therefore prepend tokens.
    - ``prepend``: user CLI is prepended before OF tokens, so OF wins. We
      therefore append tokens.
    - ``replace``: behaves like ``append`` for argv (we cannot see ini-side
      addopts at this stage to literally replace them).
    """
    if not tokens:
        return
    if merge in ("append", "replace"):
        args[0:0] = tokens
    elif merge == "prepend":
        args.extend(tokens)
    else:  # pragma: no cover - validated upstream
        raise ValueError(f"invalid merge mode: {merge!r}")


def long_options_in(tokens: list[str]) -> set[str]:
    """Return the set of ``--foo`` long-option names present in ``tokens``."""
    seen: set[str] = set()
    for token in tokens:
        if not token.startswith("--"):
            continue
        name = token.split("=", 1)[0]
        seen.add(name)
    return seen


def _maybe_strict(settings: PluginSettings, message: str) -> None:
    full = f"pytest-openfeature: {message}"
    if settings.strict:
        import pytest

        raise pytest.UsageError(full)
    warnings.warn(full, stacklevel=3)
