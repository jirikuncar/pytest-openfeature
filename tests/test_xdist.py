"""xdist parity smoke test (controller serialises resolutions to workers)."""

from __future__ import annotations

import pytest

xdist = pytest.importorskip("xdist")


def test_workers_inherit_resolved_seed(pytester: pytest.Pytester):
    pytester.makeconftest(
        """
        from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

        def pytest_addoption(parser):
            parser.addoption('--seed', dest='seed', type=int, default=0)

        def pytest_openfeature_provider(config):
            return InMemoryProvider({
                'seed': InMemoryFlag('on', {'on': 4242}),
            })
        """
    )
    pytester.makepyfile(
        """
        def test_seed_a(pytestconfig):
            assert pytestconfig.option.seed == 4242

        def test_seed_b(pytestconfig):
            assert pytestconfig.option.seed == 4242
        """
    )
    result = pytester.runpytest("-n", "2")
    result.assert_outcomes(passed=2)
