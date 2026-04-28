"""Tests for the evaluation-context builder and hook."""

from __future__ import annotations

from unittest import mock

import pytest

from pytest_openfeature._context import build_context, detect_ci


def test_detect_ci_github(monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert detect_ci() == "github_actions"


def test_detect_ci_generic(monkeypatch):
    for var in ("GITHUB_ACTIONS", "GITLAB_CI", "CIRCLECI", "BUILDKITE", "JENKINS_URL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CI", "1")
    assert detect_ci() == "generic"


def test_detect_ci_none(monkeypatch):
    for var in ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "CIRCLECI", "BUILDKITE", "JENKINS_URL"):
        monkeypatch.delenv(var, raising=False)
    assert detect_ci() is None


def test_build_context_has_targeting_key():
    config = mock.Mock()
    config.hook = mock.Mock(spec=[])
    ctx = build_context(config)
    assert ctx.targeting_key
    assert ctx.attributes["pytest_version"]


def test_pytest_openfeature_context_hook(pytester: pytest.Pytester):
    pytester.makeconftest(
        """
        from openfeature.provider.in_memory_provider import InMemoryFlag, InMemoryProvider

        def pytest_addoption(parser):
            parser.addoption('--team', dest='team', default='unset')

        def pytest_openfeature_provider(config):
            def evaluator(flag, ctx):
                from openfeature.flag_evaluation import FlagResolutionDetails
                team = ctx.attributes.get('team', 'no-team') if ctx else 'no-ctx'
                return FlagResolutionDetails(value=team)
            return InMemoryProvider({
                'team': InMemoryFlag('on', {'on': 'fallback'}, context_evaluator=evaluator),
            })

        def pytest_openfeature_context(config, context):
            context.attributes['team'] = 'platform'
            return context
        """
    )
    pytester.makepyfile(
        """
        def test_team(pytestconfig):
            assert pytestconfig.option.team == 'platform'
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)
