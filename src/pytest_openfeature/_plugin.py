"""pytest hook implementations for pytest-openfeature."""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING, Any

import pytest
from openfeature import api

from pytest_openfeature import _addopts, _resolution
from pytest_openfeature._config import PluginSettings, load_settings
from pytest_openfeature._context import build_context
from pytest_openfeature._provider import bootstrap_provider

if TYPE_CHECKING:
    from openfeature.client import OpenFeatureClient
    from openfeature.evaluation_context import EvaluationContext
    from openfeature.flag_evaluation import FlagEvaluationDetails


# Stash keys -- typed via pytest.StashKey for safety.
SETTINGS_STASH: pytest.StashKey[PluginSettings] = pytest.StashKey()
EARLY_STATE_STASH: pytest.StashKey[dict[str, Any]] = pytest.StashKey()
RESOLUTIONS_STASH: pytest.StashKey[dict[str, FlagEvaluationDetails]] = pytest.StashKey()
INJECTED_DESTS_STASH: pytest.StashKey[set[str]] = pytest.StashKey()


# ---------------------------------------------------------------------------
# Hook registration
# ---------------------------------------------------------------------------


def pytest_addhooks(pluginmanager: pytest.PytestPluginManager) -> None:
    from pytest_openfeature import hookspecs

    pluginmanager.add_hookspecs(hookspecs)


def pytest_addoption(parser: pytest.Parser) -> None:
    # All ini keys are registered as strings with empty defaults so we can
    # detect "user did not set this" and let pyproject.toml or env vars win.
    parser.addini(
        "openfeature_auto_resolve",
        "Resolve any OpenFeature flag whose key matches a pytest option name.",
        default="",
    )
    parser.addini(
        "openfeature_strict",
        "Fail the run if a tracked flag's resolution errors.",
        default="",
    )
    parser.addini(
        "openfeature_domain",
        "OpenFeature client domain to scope to.",
        default="",
    )
    parser.addini(
        "openfeature_flags",
        "Explicit flag-key=pytest-option mappings, one per line.",
        type="linelist",
        default=[],
    )
    parser.addini(
        "openfeature_resolve_timeout",
        "Per-resolution timeout in seconds.",
        default="",
    )
    parser.addini(
        "openfeature_override_addopts",
        "Allow OpenFeature to inject addopts before CLI parsing.",
        default="",
    )
    parser.addini(
        "openfeature_addopts_merge",
        "How to merge OF-supplied tokens with existing argv: append/prepend/replace.",
        default="",
    )
    parser.addini(
        "openfeature_addopts_flag_key",
        "OpenFeature flag key to consult for the addopts slot.",
        default="",
    )


# ---------------------------------------------------------------------------
# Early phase: only runs work if `override_addopts` is enabled.
# ---------------------------------------------------------------------------


@pytest.hookimpl(trylast=True)
def pytest_load_initial_conftests(
    early_config: pytest.Config,
    parser: pytest.Parser,
    args: list[str],
) -> None:
    del parser
    try:
        settings = load_settings(early_config)
    except (ValueError, pytest.UsageError) as exc:
        # Surfacing here keeps misconfiguration loud even before pytest is up.
        raise pytest.UsageError(str(exc)) from exc

    early_config.stash[SETTINGS_STASH] = settings

    if not settings.override_addopts:
        return

    provider = bootstrap_provider(early_config, settings)
    if provider is None and settings.strict:
        raise pytest.UsageError(
            "pytest-openfeature: override_addopts=true but no provider configured"
        )
    if provider is None:
        return

    context = build_context(early_config)
    tokens = _addopts.resolve_addopts(settings, context)
    if not tokens:
        early_config.stash[EARLY_STATE_STASH] = {
            "context": context,
            "injected_dests": set(),
        }
        return

    _addopts.splice(args, tokens, settings.addopts_merge)
    early_config.stash[EARLY_STATE_STASH] = {
        "context": context,
        "tokens": tokens,
        "injected_long_options": _addopts.long_options_in(tokens),
    }


def _resolve_injected_dests(config: pytest.Config, long_options: set[str]) -> set[str]:
    """Map ``--foo-bar`` style names to dests so the main phase can skip them."""
    from pytest_openfeature._resolution import _all_option_groups

    parser = config._parser  # type: ignore[attr-defined]
    dests: set[str] = set()
    for group in _all_option_groups(parser):
        for opt in group.options:
            for name in opt.names():
                if name in long_options:
                    if opt.dest:
                        dests.add(opt.dest)
                    break
    return dests


# ---------------------------------------------------------------------------
# Main phase: runs after CLI parsing, before any other plugin's configure.
# ---------------------------------------------------------------------------


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    if _is_xdist_worker(config):
        _apply_worker_resolutions(config)
        return

    settings = config.stash.get(SETTINGS_STASH, None)
    if settings is None:
        settings = load_settings(config)
        config.stash[SETTINGS_STASH] = settings

    early = config.stash.get(EARLY_STATE_STASH, None)
    injected_dests: set[str] = set()
    context: EvaluationContext | None = None

    if early is not None:
        context = early.get("context")
        long_options = early.get("injected_long_options", set())
        if long_options:
            injected_dests = _resolve_injected_dests(config, long_options)

    provider = bootstrap_provider(config, settings)
    if provider is None:
        # Nothing to do; record empty resolutions so reporting still works.
        config.stash[RESOLUTIONS_STASH] = {}
        config.stash[INJECTED_DESTS_STASH] = injected_dests
        return

    if context is None:
        context = build_context(config)

    resolutions = _resolution.resolve_all(config, context, settings, skip_dests=injected_dests)
    _resolution.apply(config, resolutions, settings)

    config.stash[RESOLUTIONS_STASH] = resolutions
    config.stash[INJECTED_DESTS_STASH] = injected_dests

    config.hook.pytest_openfeature_resolved(config=config, resolutions=resolutions)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def pytest_report_header(config: pytest.Config) -> list[str] | None:
    if config.option.verbose < 0:
        return None
    resolutions = config.stash.get(RESOLUTIONS_STASH, None)
    if not resolutions:
        return None
    metadata = api.get_provider_metadata()
    provider_name = getattr(metadata, "name", "?") or "?"
    count = len(resolutions)
    plural = "" if count == 1 else "s"
    lines = [f"openfeature: provider={provider_name}, {count} flag{plural} resolved"]
    width = max(len(dest) for dest in resolutions)
    for dest, details in sorted(resolutions.items()):
        reason = getattr(details, "reason", None)
        reason_str = getattr(reason, "value", reason) or "UNKNOWN"
        lines.append(
            f"  {dest:<{width}} <- {details.flag_key:<24} = {details.value!r:<12} ({reason_str})"
        )
    return lines


# ---------------------------------------------------------------------------
# pytest-xdist integration
# ---------------------------------------------------------------------------


def pytest_configure_node(node: Any) -> None:  # pragma: no cover - xdist only
    """Controller hook: ship resolved values to the worker."""
    config = getattr(node, "config", None)
    if config is None:
        return
    resolutions = config.stash.get(RESOLUTIONS_STASH, {})
    settings = config.stash.get(SETTINGS_STASH, None)
    serialised = _serialise(resolutions, settings)
    node.workerinput["pytest_openfeature_resolutions"] = serialised


def _is_xdist_worker(config: pytest.Config) -> bool:
    return hasattr(config, "workerinput")


def _apply_worker_resolutions(config: pytest.Config) -> None:  # pragma: no cover - xdist only
    payload = getattr(config, "workerinput", {}).get("pytest_openfeature_resolutions")
    if not payload:
        config.stash[RESOLUTIONS_STASH] = {}
        return
    settings = load_settings(config)
    resolutions = _deserialise(payload)
    _resolution.apply(config, resolutions, settings)
    config.stash[RESOLUTIONS_STASH] = resolutions
    config.stash[SETTINGS_STASH] = settings


def _serialise(
    resolutions: dict[str, FlagEvaluationDetails],
    settings: PluginSettings | None,
) -> dict[str, dict[str, Any]]:
    del settings
    out: dict[str, dict[str, Any]] = {}
    for dest, details in resolutions.items():
        reason = getattr(details, "reason", None)
        out[dest] = {
            "flag_key": details.flag_key,
            "value": details.value,
            "variant": getattr(details, "variant", None),
            "reason": getattr(reason, "value", reason),
        }
    return out


def _deserialise(payload: dict[str, dict[str, Any]]):  # pragma: no cover - xdist only
    from openfeature.flag_evaluation import FlagEvaluationDetails

    out: dict[str, FlagEvaluationDetails] = {}
    for dest, raw in payload.items():
        out[dest] = FlagEvaluationDetails(
            flag_key=raw["flag_key"],
            value=raw["value"],
            variant=raw.get("variant"),
            reason=raw.get("reason"),
        )
    return out


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def openfeature_client(pytestconfig: pytest.Config) -> OpenFeatureClient:
    """Session-scoped OpenFeature client sharing the plugin's provider/domain."""
    settings = pytestconfig.stash.get(SETTINGS_STASH, None) or PluginSettings()
    return api.get_client(domain=settings.domain) if settings.domain else api.get_client()


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------


def pytest_unconfigure(config: pytest.Config) -> None:
    del config
    try:
        api.shutdown()
    except Exception as exc:
        warnings.warn(
            f"pytest-openfeature: provider shutdown raised {exc!r}",
            stacklevel=2,
        )
