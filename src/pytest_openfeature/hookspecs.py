"""Hook specifications exposed by pytest-openfeature."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from openfeature.evaluation_context import EvaluationContext
    from openfeature.flag_evaluation import FlagEvaluationDetails
    from openfeature.provider import AbstractProvider


@pytest.hookspec(firstresult=True)
def pytest_openfeature_provider(config: pytest.Config) -> AbstractProvider | None:
    """Return an OpenFeature provider to install for the session.

    First non-None result wins. Return ``None`` to defer to other resolution
    mechanisms (config table, env vars).
    """


@pytest.hookspec(firstresult=True)
def pytest_openfeature_context(
    config: pytest.Config, context: EvaluationContext
) -> EvaluationContext | None:
    """Mutate or replace the evaluation context built by the plugin.

    Return ``None`` to keep the supplied context (mutated in place is fine),
    or return a fresh ``EvaluationContext`` to replace it.
    """


def pytest_openfeature_resolved(
    config: pytest.Config,
    resolutions: dict[str, FlagEvaluationDetails],
) -> None:
    """Called after all flags have been resolved and applied.

    ``resolutions`` is keyed by pytest option dest name.
    """
