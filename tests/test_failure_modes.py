"""Tests for graceful and strict failure modes."""

from __future__ import annotations

import pytest

_RAISING_PROVIDER = """
from openfeature.provider.no_op_provider import NoOpProvider

class _RaisingProvider(NoOpProvider):
    def get_metadata(self):
        m = super().get_metadata()
        # Pretend we're not the default so the plugin doesn't skip us.
        try:
            m.is_default_provider = False
        except Exception:
            pass
        return m

    def resolve_integer_details(self, *a, **kw):
        raise RuntimeError("backend exploded")

    resolve_string_details = resolve_integer_details
    resolve_boolean_details = resolve_integer_details
    resolve_float_details = resolve_integer_details
    resolve_object_details = resolve_integer_details
"""


def test_provider_error_non_strict_falls_back(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        auto_resolve = false

        [tool.pytest_openfeature.flags]
        "seed" = "seed"
        """
    )
    pytester.makeconftest(
        _RAISING_PROVIDER
        + """
def pytest_addoption(parser):
    parser.addoption('--seed', dest='seed', type=int, default=42)

def pytest_openfeature_provider(config):
    return _RaisingProvider()
"""
    )
    pytester.makepyfile(
        """
        def test_seed_falls_back(pytestconfig):
            assert pytestconfig.option.seed == 42
        """
    )
    result = pytester.runpytest("-W", "ignore::UserWarning")
    result.assert_outcomes(passed=1)


def test_provider_error_strict_aborts(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        strict = true
        auto_resolve = false

        [tool.pytest_openfeature.flags]
        "seed" = "seed"
        """
    )
    pytester.makeconftest(
        _RAISING_PROVIDER
        + """
def pytest_addoption(parser):
    parser.addoption('--seed', dest='seed', type=int, default=42)

def pytest_openfeature_provider(config):
    return _RaisingProvider()
"""
    )
    pytester.makepyfile("def test_x(): pass")
    result = pytester.runpytest()
    assert result.ret != 0


def test_unknown_mapped_option_strict_aborts(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        strict = true
        auto_resolve = false

        [tool.pytest_openfeature.flags]
        "ci.bogus" = "not_a_real_option"

        [tool.pytest_openfeature.provider]
        type = "noop"
        """
    )
    pytester.makepyfile("def test_x(): pass")
    result = pytester.runpytest()
    assert result.ret != 0


def test_provider_misconfig_non_strict_warns(pytester: pytest.Pytester):
    """Bad provider type with strict=false -> warning, run continues."""
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature.provider]
        type = "definitely.not:Real"
        """
    )
    pytester.makepyfile("def test_passes(): assert True")
    result = pytester.runpytest("-W", "ignore")
    result.assert_outcomes(passed=1)
