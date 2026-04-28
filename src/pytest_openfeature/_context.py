"""Build the OpenFeature evaluation context for a pytest session."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest
from openfeature.evaluation_context import EvaluationContext

if TYPE_CHECKING:
    pass


_CI_ENV_FLAGS: dict[str, str] = {
    "GITHUB_ACTIONS": "github_actions",
    "GITLAB_CI": "gitlab",
    "CIRCLECI": "circleci",
    "BUILDKITE": "buildkite",
    "JENKINS_URL": "jenkins",
}


def detect_ci() -> str | None:
    """Identify the CI platform from environment variables."""
    for var, name in _CI_ENV_FLAGS.items():
        if os.environ.get(var):
            return name
    if os.environ.get("CI"):
        return "generic"
    return None


def _ci_run_id() -> str | None:
    for key in ("GITHUB_RUN_ID", "CI_PIPELINE_ID", "BUILDKITE_BUILD_ID", "BUILD_NUMBER"):
        value = os.environ.get(key)
        if value:
            return value
    return None


def _git_branch() -> str | None:
    for key in ("GITHUB_REF_NAME", "CI_COMMIT_REF_NAME", "BUILDKITE_BRANCH", "BRANCH_NAME"):
        value = os.environ.get(key)
        if value:
            return value
    return _git_command(["git", "rev-parse", "--abbrev-ref", "HEAD"])


def _git_sha() -> str | None:
    for key in ("GITHUB_SHA", "CI_COMMIT_SHA", "BUILDKITE_COMMIT", "GIT_COMMIT"):
        value = os.environ.get(key)
        if value:
            return value
    return _git_command(["git", "rev-parse", "HEAD"])


def _git_command(cmd: list[str]) -> str | None:
    try:
        result = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=1.0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    out = result.stdout.strip()
    return out or None


def _targeting_key(user: str, hostname: str) -> str:
    """Stable per-machine targeting key."""
    return f"{user}@{hostname}"


def build_context(config: pytest.Config) -> EvaluationContext:
    """Construct the default evaluation context, calling user hooks if defined."""

    user = os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"
    hostname = socket.gethostname()

    attributes: dict[str, object] = {
        "user": user,
        "hostname": hostname,
        "pytest_version": pytest.__version__,
        "python_version": ".".join(str(p) for p in sys.version_info[:3]),
        "platform": sys.platform,
    }

    ci = detect_ci()
    if ci is not None:
        attributes["ci"] = ci
    run_id = _ci_run_id()
    if run_id:
        attributes["ci_run_id"] = run_id
    branch = _git_branch()
    if branch:
        attributes["branch"] = branch
    sha = _git_sha()
    if sha:
        attributes["git_sha"] = sha

    context = EvaluationContext(
        targeting_key=_targeting_key(user, hostname),
        attributes=attributes,
    )

    hook = getattr(config.hook, "pytest_openfeature_context", None)
    if hook is not None:
        result = hook(config=config, context=context)
        if isinstance(result, EvaluationContext):
            context = result

    return context
