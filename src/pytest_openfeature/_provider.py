"""OpenFeature provider bootstrap."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

import pytest
from openfeature import api

if TYPE_CHECKING:
    from openfeature.provider import AbstractProvider

    from pytest_openfeature._config import PluginSettings


# Shorthand -> "module:attr" import paths for built-in providers shipped with
# the OpenFeature SDK. Third-party providers must be referenced via fully
# qualified import paths.
_SHORTHANDS: dict[str, str] = {
    "noop": "openfeature.provider.no_op_provider:NoOpProvider",
    "no_op": "openfeature.provider.no_op_provider:NoOpProvider",
    "inmemory": "openfeature.provider.in_memory_provider:InMemoryProvider",
    "in_memory": "openfeature.provider.in_memory_provider:InMemoryProvider",
}


def existing_provider_is_user_supplied() -> bool:
    """True if a non-NoOp provider has already been installed (e.g. by conftest)."""
    metadata = api.get_provider_metadata()
    is_default = getattr(metadata, "is_default_provider", None)
    if is_default is False:
        return True
    name = getattr(metadata, "name", "") or ""
    return "no-op" not in name.lower() and "noop" not in name.lower()


def bootstrap_provider(
    config: pytest.Config | None,
    settings: PluginSettings,
) -> AbstractProvider | None:
    """Install an OpenFeature provider following the documented precedence ladder.

    Returns the active provider (the existing one, or the newly installed one),
    or ``None`` if nothing is configured. Raises on misconfiguration in strict
    mode; otherwise returns ``None`` and lets the caller decide.
    """

    if existing_provider_is_user_supplied():
        return api.get_client().provider  # type: ignore[attr-defined]

    if config is not None:
        hook = getattr(config.hook, "pytest_openfeature_provider", None)
        if hook is not None:
            provider = hook(config=config)
            if provider is not None:
                api.set_provider(provider)
                return provider

    if settings.provider:
        provider = _build_provider_from_table(settings.provider, settings.strict)
        if provider is not None:
            api.set_provider(provider)
            return provider

    return None


def _build_provider_from_table(table: dict[str, Any], strict: bool) -> AbstractProvider | None:
    raw = dict(table)
    type_ref = raw.pop("type", None)
    if not type_ref:
        msg = "[tool.pytest_openfeature.provider] requires a 'type' key"
        if strict:
            raise pytest.UsageError(msg)
        _warn(msg)
        return None

    target = _SHORTHANDS.get(str(type_ref), str(type_ref))
    try:
        cls = _import_target(target)
    except (ImportError, AttributeError, ValueError) as exc:
        msg = f"could not import OpenFeature provider {type_ref!r}: {exc}"
        if strict:
            raise pytest.UsageError(msg) from exc
        _warn(msg)
        return None

    try:
        return cls(**raw)
    except TypeError as exc:
        msg = f"could not instantiate provider {type_ref!r} with kwargs {raw!r}: {exc}"
        if strict:
            raise pytest.UsageError(msg) from exc
        _warn(msg)
        return None


def _import_target(target: str) -> Any:
    if ":" in target:
        module_name, _, attr = target.partition(":")
    elif "." in target:
        module_name, _, attr = target.rpartition(".")
    else:
        raise ValueError(f"cannot resolve provider reference {target!r}")
    module = importlib.import_module(module_name)
    return getattr(module, attr)


def _warn(message: str) -> None:
    import warnings

    warnings.warn(f"pytest-openfeature: {message}", stacklevel=3)
