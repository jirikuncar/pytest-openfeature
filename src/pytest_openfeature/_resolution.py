"""Resolve flags and apply them to pytest config."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from openfeature import api

from pytest_openfeature._coercion import (
    CoercionSpec,
    evaluate,
    spec_for_cli_option,
    spec_for_ini_type,
)

if TYPE_CHECKING:
    from openfeature.evaluation_context import EvaluationContext
    from openfeature.flag_evaluation import FlagEvaluationDetails

    from pytest_openfeature._config import PluginSettings


@dataclass(frozen=True)
class TrackedOption:
    """A pytest option we plan to (potentially) override from OpenFeature."""

    dest: str  # canonical name used by config.option / config.getini
    flag_key: str
    spec: CoercionSpec
    is_ini: bool
    pytest_default: Any  # default known to pytest, for fallback


def _all_option_groups(parser: Any) -> list[Any]:
    """Return all option groups, including the anonymous group on pytest < 9."""
    groups = list(parser._groups)  # type: ignore[attr-defined]
    anon = getattr(parser, "_anonymous", None)
    if anon is not None and anon not in groups:
        groups.append(anon)
    return groups


def discover_options(config: pytest.Config, settings: PluginSettings) -> dict[str, TrackedOption]:
    """Build the dest -> TrackedOption map this plugin should resolve."""

    parser = config._parser  # type: ignore[attr-defined]
    inverse_flags = {v: k for k, v in settings.flags.items()}
    tracked: dict[str, TrackedOption] = {}

    for ini_name, (help_text, ini_type, default) in parser._inidict.items():  # type: ignore[attr-defined]
        del help_text
        flag_key = _resolve_flag_key(ini_name, inverse_flags, settings.auto_resolve)
        if flag_key is None:
            continue
        try:
            spec = spec_for_ini_type(ini_type, default)
        except ValueError as exc:
            _maybe_strict(settings, str(exc))
            continue
        tracked[ini_name] = TrackedOption(
            dest=ini_name,
            flag_key=flag_key,
            spec=spec,
            is_ini=True,
            pytest_default=default,
        )

    seen_cli_dests: set[str] = set()
    for group in _all_option_groups(parser):
        for opt in group.options:
            dest = getattr(opt, "dest", None)
            if not dest or dest in seen_cli_dests:
                continue
            seen_cli_dests.add(dest)
            if dest in tracked:
                # If both ini and CLI registered the same dest, prefer the CLI
                # path because pytest's getoption reads config.option.<dest>.
                tracked.pop(dest)
            flag_key = _resolve_flag_key(dest, inverse_flags, settings.auto_resolve)
            if flag_key is None:
                continue
            opt_type = getattr(opt, "type", None)
            default = getattr(opt, "default", None)
            spec = spec_for_cli_option(opt_type, default)
            tracked[dest] = TrackedOption(
                dest=dest,
                flag_key=flag_key,
                spec=spec,
                is_ini=False,
                pytest_default=default,
            )

    # Reverse-direction sanity: explicit mappings whose target dest doesn't
    # exist should warn (or fail in strict mode).
    known_dests = set(tracked) | seen_cli_dests | set(parser._inidict)  # type: ignore[attr-defined]
    for flag_key, dest in settings.flags.items():
        if dest not in known_dests:
            _maybe_strict(
                settings,
                f"flag {flag_key!r} maps to unknown pytest option {dest!r}",
            )

    return tracked


def _resolve_flag_key(dest: str, inverse_flags: dict[str, str], auto_resolve: bool) -> str | None:
    """Return the OF flag key for this dest, or None to skip it."""
    if dest in inverse_flags:
        return inverse_flags[dest]
    if auto_resolve:
        return dest
    return None


def detect_explicit(config: pytest.Config, dests: set[str]) -> set[str]:
    """Return dests the user clearly set on the CLI / via PYTEST_ADDOPTS.

    Uses ``config.invocation_params.args`` (the user's argv as passed to
    ``pytest.main``) plus ``PYTEST_ADDOPTS``. Pytest strips both ``addopts``
    and ``PYTEST_ADDOPTS`` from ``invocation_params.args``, so we read the
    env var explicitly.
    """
    import os
    import shlex

    explicit: set[str] = set()
    parser = config._parser  # type: ignore[attr-defined]
    long_option_to_dest: dict[str, str] = {}
    for group in _all_option_groups(parser):
        for opt in group.options:
            dest = getattr(opt, "dest", None)
            if not dest:
                continue
            for name in getattr(opt, "names", lambda: [])():
                if name.startswith("--"):
                    long_option_to_dest[name] = dest

    argv: list[str] = []
    invocation = getattr(config, "invocation_params", None)
    if invocation is not None:
        argv.extend(getattr(invocation, "args", ()) or ())
    pytest_addopts = os.environ.get("PYTEST_ADDOPTS")
    if pytest_addopts:
        argv.extend(shlex.split(pytest_addopts))

    for token in argv:
        if not token.startswith("--"):
            continue
        name = token.split("=", 1)[0]
        dest = long_option_to_dest.get(name)
        if dest and dest in dests:
            explicit.add(dest)
    return explicit


def resolve_all(
    config: pytest.Config,
    context: EvaluationContext,
    settings: PluginSettings,
    skip_dests: set[str] | None = None,
) -> dict[str, FlagEvaluationDetails]:
    """Resolve every tracked option's flag, skipping explicit/injected ones."""

    tracked = discover_options(config, settings)
    if not tracked:
        return {}

    skip = set(skip_dests or ())
    skip |= detect_explicit(config, set(tracked))

    client = api.get_client(domain=settings.domain) if settings.domain else api.get_client()

    resolutions: dict[str, FlagEvaluationDetails] = {}
    for dest, opt in tracked.items():
        if dest in skip:
            continue
        try:
            details = evaluate(client, opt.spec, opt.flag_key, context)
        except Exception as exc:
            _maybe_strict(
                settings,
                f"resolution of {opt.flag_key!r} failed: {exc!r}",
            )
            continue
        if getattr(details, "error_code", None):
            if _is_flag_not_found(details.error_code):
                # No backend override for this option -> use pytest default.
                continue
            _maybe_strict(
                settings,
                f"resolution of {opt.flag_key!r} returned error: "
                f"{details.error_code} {details.error_message or ''}",
            )
            continue
        if _is_default_reason(getattr(details, "reason", None)):
            # Provider had no flag and echoed our default back; leave pytest's
            # own default chain intact.
            continue
        resolutions[dest] = details

    return resolutions


def apply(
    config: pytest.Config,
    resolutions: dict[str, FlagEvaluationDetails],
    settings: PluginSettings,
) -> None:
    """Write resolved values into the live pytest config."""
    tracked = discover_options(config, settings)
    for dest, details in resolutions.items():
        opt = tracked.get(dest)
        if opt is None:
            continue
        try:
            value = _post_process(details.value, opt.spec)
        except (TypeError, ValueError) as exc:
            _maybe_strict(
                settings,
                f"could not coerce value for {opt.flag_key!r}: {exc}",
            )
            continue
        if opt.is_ini:
            _write_ini(config, dest, value)
        else:
            _write_option(config, dest, value)


def _post_process(value: Any, spec: CoercionSpec) -> Any:
    if spec.post is None:
        return value
    return spec.post(value)


def _write_option(config: pytest.Config, dest: str, value: Any) -> None:
    setattr(config.option, dest, value)


def _write_ini(config: pytest.Config, dest: str, value: Any) -> None:
    cache = getattr(config, "_inicache", None)
    if cache is not None:
        cache[dest] = value


def _is_flag_not_found(error_code: Any) -> bool:
    code_str = str(getattr(error_code, "value", error_code))
    return code_str == "FLAG_NOT_FOUND"


def _is_default_reason(reason: Any) -> bool:
    code_str = getattr(reason, "value", reason)
    return str(code_str) == "DEFAULT"


def _maybe_strict(settings: PluginSettings, message: str) -> None:
    full = f"pytest-openfeature: {message}"
    if settings.strict:
        raise pytest.UsageError(full)
    warnings.warn(full, stacklevel=3)
