"""Tests for provider bootstrap precedence."""

from __future__ import annotations

import pytest


def test_provider_hook_takes_precedence(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature.provider]
        type = "noop"
        """
    )
    pytester.makeconftest(
        """
        from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

        def pytest_addoption(parser):
            parser.addoption('--seed', dest='seed', type=int, default=0)

        def pytest_openfeature_provider(config):
            return InMemoryProvider({
                'seed': InMemoryFlag('on', {'on': 7777}),
            })
        """
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.seed == 7777
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_existing_user_provider_left_alone(pytester: pytest.Pytester):
    pytester.makeconftest(
        """
        from openfeature import api
        from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

        api.set_provider(InMemoryProvider({
            'preset': InMemoryFlag('on', {'on': 'preset-value'}),
        }))

        def pytest_addoption(parser):
            parser.addoption('--preset', dest='preset', default='unset')
        """
    )
    pytester.makepyfile(
        """
        def test_preset(pytestconfig):
            assert pytestconfig.option.preset == 'preset-value'
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_pyproject_provider_via_shorthand(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature.provider]
        type = "noop"
        """
    )
    pytester.makepyfile(
        """
        def test_noop(pytestconfig):
            from openfeature import api
            assert 'no-op' in api.get_provider_metadata().name.lower()
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_no_provider_no_error(pytester: pytest.Pytester):
    """No provider configured -> tracked options keep their pytest defaults."""
    pytester.makeconftest(
        """
        def pytest_addoption(parser):
            parser.addoption('--seed', dest='seed', type=int, default=42)
        """
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.seed == 42
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)
