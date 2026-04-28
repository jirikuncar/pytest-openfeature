"""Tests for settings parsing."""

from __future__ import annotations

import pytest


def test_pyproject_table_parses(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        auto_resolve = false
        strict = true
        domain = "pytest"

        [tool.pytest_openfeature.flags]
        "ci.seed" = "randomly_seed"
        """
    )
    pytester.makepyfile(
        test_settings="""
        from pytest_openfeature._config import load_settings
        from pytest_openfeature._plugin import SETTINGS_STASH

        def test_loaded(pytestconfig):
            settings = pytestconfig.stash[SETTINGS_STASH]
            assert settings.auto_resolve is False
            assert settings.strict is True
            assert settings.domain == "pytest"
            assert settings.flags == {"ci.seed": "randomly_seed"}
        """
    )
    result = pytester.runpytest("-p", "pytest_openfeature")
    result.assert_outcomes(passed=1)


def test_ini_lines_parse(pytester: pytest.Pytester):
    pytester.makeini(
        """
        [pytest]
        openfeature_flags =
            ci.seed=randomly_seed
            ci.fail_fast=maxfail
        openfeature_strict = true
        """
    )
    pytester.makepyfile(
        test_settings="""
        from pytest_openfeature._plugin import SETTINGS_STASH

        def test_loaded(pytestconfig):
            settings = pytestconfig.stash[SETTINGS_STASH]
            assert settings.flags == {
                "ci.seed": "randomly_seed",
                "ci.fail_fast": "maxfail",
            }
            assert settings.strict is True
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_env_overrides_pyproject(pytester: pytest.Pytester, monkeypatch):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        domain = "pyproject"
        """
    )
    monkeypatch.setenv("PYTEST_OPENFEATURE_DOMAIN", "from-env")
    pytester.makepyfile(
        test_settings="""
        from pytest_openfeature._plugin import SETTINGS_STASH

        def test_env_wins(pytestconfig):
            settings = pytestconfig.stash[SETTINGS_STASH]
            assert settings.domain == "from-env"
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)


def test_invalid_addopts_merge_raises(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest_openfeature]
        addopts_merge = "wat"
        """
    )
    pytester.makepyfile("def test_x(): pass")
    result = pytester.runpytest()
    assert result.ret != 0
    result.stderr.fnmatch_lines(["*addopts_merge*"])
