"""Tests for the override_addopts early phase."""

from __future__ import annotations

import pytest

_ADDOPTS_CONFTEST_TEMPLATE = """
from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

def pytest_addoption(parser):
    parser.addoption('--seed', dest='seed', type=int, default=0)
    parser.addoption('--label', dest='label', default='base')

def pytest_openfeature_provider(config):
    return InMemoryProvider({
        'pytest.addopts': InMemoryFlag('on', {'on': %(addopts)s}),
        'seed': InMemoryFlag('on', {'on': %(seed)s}),
        'label': InMemoryFlag('on', {'on': %(label)s}),
    })
"""


def test_addopts_disabled_by_default(pytester: pytest.Pytester):
    """Without override_addopts, the early phase doesn't run."""
    pytester.makeconftest(
        _ADDOPTS_CONFTEST_TEMPLATE
        % dict(addopts="['--seed=42']", seed=10, label="'flagged'")
    )
    pytester.makepyfile(
        """
        def test_seed_picks_flag_value(pytestconfig):
            # auto_resolve still drives 'seed' directly; addopts injection is off.
            assert pytestconfig.option.seed == 10
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_override_addopts_injects_tokens(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        override_addopts = true
        """
    )
    pytester.makeconftest(
        _ADDOPTS_CONFTEST_TEMPLATE
        % dict(addopts="['--seed=42']", seed=10, label="'flagged'")
    )
    pytester.makepyfile(
        """
        def test_seed_via_addopts(pytestconfig):
            # The injected --seed=42 wins over the directly-resolved 'seed' flag.
            assert pytestconfig.option.seed == 42
            # 'label' was not in addopts, so direct resolution still applies.
            assert pytestconfig.option.label == 'flagged'
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_local_cli_still_overrides_injected_addopts(pytester: pytest.Pytester):
    """Append mode: explicit CLI tokens after injected ones still win."""
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        override_addopts = true
        addopts_merge = "append"
        """
    )
    pytester.makeconftest(
        _ADDOPTS_CONFTEST_TEMPLATE
        % dict(addopts="['--seed=42']", seed=10, label="'flagged'")
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.seed == 99
        """
    )
    result = pytester.runpytest("--seed=99")
    result.assert_outcomes(passed=1)


def test_addopts_merge_prepend(pytester: pytest.Pytester):
    """Prepend mode: user's CLI args are prepended before OF tokens, so OF wins."""
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        override_addopts = true
        addopts_merge = "prepend"
        """
    )
    pytester.makeconftest(
        _ADDOPTS_CONFTEST_TEMPLATE
        % dict(addopts="['--seed=42']", seed=10, label="'flagged'")
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            # OF-injected --seed=42 wins over user --seed=88 in prepend mode.
            assert pytestconfig.option.seed == 42
        """
    )
    result = pytester.runpytest("--seed=88")
    result.assert_outcomes(passed=1)
