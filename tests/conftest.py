"""Test-suite-wide fixtures and helpers."""

from __future__ import annotations

import contextlib

import pytest
from openfeature import api

pytest_plugins = ["pytester"]


@pytest.fixture(autouse=True)
def _reset_openfeature_global_state():
    """Each test gets a clean OpenFeature global registry."""
    _clear_openfeature()
    yield
    _clear_openfeature()


def _clear_openfeature():
    with contextlib.suppress(Exception):
        api.shutdown()
    with contextlib.suppress(Exception):
        api.clear_providers()
    with contextlib.suppress(Exception):
        api.clear_hooks()
    with contextlib.suppress(Exception):
        api.clear_evaluation_context()


@pytest.fixture
def in_memory_provider():
    """Build an InMemoryProvider with the given flags."""
    from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

    def _build(flags: dict[str, dict]) -> InMemoryProvider:
        store = {
            key: InMemoryFlag(spec.get("default_variant", "on"), spec["variants"])
            for key, spec in flags.items()
        }
        return InMemoryProvider(store)

    return _build
