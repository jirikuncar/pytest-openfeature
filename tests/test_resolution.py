"""End-to-end resolution tests using pytester + InMemoryProvider."""

from __future__ import annotations

import pytest


def _conftest_with_inmemory(flags: dict[str, dict]) -> str:
    """Generate conftest content that registers an InMemoryProvider."""
    lines = [
        "from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider",
        "",
    ]
    lines.append("def pytest_openfeature_provider(config):")
    lines.append("    flags = {")
    for key, spec in flags.items():
        lines.append(
            f"        {key!r}: InMemoryFlag({spec['default_variant']!r}, {spec['variants']!r}),"
        )
    lines.append("    }")
    lines.append("    return InMemoryProvider(flags)")
    return "\n".join(lines)


def test_resolves_int_cli_option(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"random_seed": {"default_variant": "on", "variants": {"on": 12345}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=0)\n"
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.random_seed == 12345
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_resolves_bool_ini_option(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"my_ini_bool": {"default_variant": "on", "variants": {"on": True, "off": False}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addini('my_ini_bool', 'help', type='bool', default=False)\n"
    )
    pytester.makepyfile(
        """
        def test_ini(pytestconfig):
            assert pytestconfig.getini('my_ini_bool') is True
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_resolves_string_value(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory({"name": {"default_variant": "on", "variants": {"on": "alice"}}})
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--name', dest='name', default='nobody')\n"
    )
    pytester.makepyfile(
        """
        def test_name(pytestconfig):
            assert pytestconfig.option.name == 'alice'
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_explicit_cli_overrides_openfeature(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"random_seed": {"default_variant": "on", "variants": {"on": 12345}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=0)\n"
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.random_seed == 42
        """
    )
    result = pytester.runpytest("--random-seed=42")
    result.assert_outcomes(passed=1)


def test_explicit_flag_mapping(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        auto_resolve = false

        [tool.pytest_openfeature.flags]
        "ci.test_seed" = "random_seed"
        """
    )
    pytester.makeconftest(
        _conftest_with_inmemory({"ci.test_seed": {"default_variant": "on", "variants": {"on": 99}}})
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=0)\n"
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.random_seed == 99
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_auto_resolve_off_skips_unknown_flag(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        auto_resolve = false
        """
    )
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"random_seed": {"default_variant": "on", "variants": {"on": 12345}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=7)\n"
    )
    pytester.makepyfile(
        """
        def test_seed(pytestconfig):
            assert pytestconfig.option.random_seed == 7
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_resolution_recorded_in_stash(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"random_seed": {"default_variant": "on", "variants": {"on": 1234}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=0)\n"
    )
    pytester.makepyfile(
        """
        from pytest_openfeature import get_resolution

        def test_resolution_recorded(pytestconfig):
            details = get_resolution(pytestconfig, 'random_seed')
            assert details is not None
            assert details.value == 1234
            assert details.flag_key == 'random_seed'
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_terminal_header_lists_resolutions(pytester: pytest.Pytester):
    pytester.makeconftest(
        _conftest_with_inmemory(
            {"random_seed": {"default_variant": "on", "variants": {"on": 1234}}}
        )
        + "\n\n"
        + "def pytest_addoption(parser):\n"
        "    parser.addoption('--random-seed', dest='random_seed', type=int, default=0)\n"
    )
    pytester.makepyfile("def test_x(): pass")
    result = pytester.runpytest("-v")
    result.stdout.fnmatch_lines(
        [
            "openfeature: provider=*1 flag resolved",
            "*random_seed*<- random_seed*= 1234*",
        ]
    )
