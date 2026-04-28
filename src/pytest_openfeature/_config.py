"""Read pytest-openfeature configuration from ini, pyproject.toml, env vars."""

from __future__ import annotations

import contextlib
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - fallback only on 3.10
    import tomli as tomllib  # type: ignore[no-redef]

if TYPE_CHECKING:
    import pytest


_TRUE = {"1", "true", "True", "TRUE", "yes", "on"}
_FALSE = {"0", "false", "False", "FALSE", "no", "off"}


@dataclass
class PluginSettings:
    """Effective plugin configuration after merging all sources."""

    auto_resolve: bool = True
    strict: bool = False
    domain: str = ""
    flags: dict[str, str] = field(default_factory=dict)
    resolve_timeout: float = 1.0
    override_addopts: bool = False
    addopts_merge: str = "append"
    addopts_flag_key: str = "pytest.addopts"
    provider: dict[str, Any] = field(default_factory=dict)


def load_settings(config: pytest.Config) -> PluginSettings:
    """Read settings from pyproject.toml, ini values, and env vars (env wins)."""

    settings = PluginSettings()

    pyproject = _find_pyproject(config)
    if pyproject is not None:
        _apply_pyproject(settings, pyproject)

    _apply_ini(settings, config)
    _apply_env(settings)
    _validate(settings)
    return settings


def _find_pyproject(config: pytest.Config) -> Path | None:
    rootpath = getattr(config, "rootpath", None)
    if rootpath is None:
        rootpath = Path(getattr(config, "rootdir", "."))
    candidate = Path(rootpath) / "pyproject.toml"
    return candidate if candidate.is_file() else None


def _apply_pyproject(settings: PluginSettings, path: Path) -> None:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return
    table = data.get("tool", {}).get("pytest_openfeature")
    if not isinstance(table, dict):
        return

    if "auto_resolve" in table:
        settings.auto_resolve = bool(table["auto_resolve"])
    if "strict" in table:
        settings.strict = bool(table["strict"])
    if "domain" in table:
        settings.domain = str(table["domain"])
    if "resolve_timeout" in table:
        settings.resolve_timeout = float(table["resolve_timeout"])
    if "override_addopts" in table:
        settings.override_addopts = bool(table["override_addopts"])
    if "addopts_merge" in table:
        settings.addopts_merge = str(table["addopts_merge"])
    if "addopts_flag_key" in table:
        settings.addopts_flag_key = str(table["addopts_flag_key"])
    flags_table = table.get("flags")
    if isinstance(flags_table, dict):
        settings.flags = {str(k): str(v) for k, v in flags_table.items()}
    provider_table = table.get("provider")
    if isinstance(provider_table, dict):
        settings.provider = dict(provider_table)


def _apply_ini(settings: PluginSettings, config: pytest.Config) -> None:
    auto = config.getini("openfeature_auto_resolve")
    if auto:
        parsed = _parse_bool(str(auto))
        if parsed is not None:
            settings.auto_resolve = parsed
    strict = config.getini("openfeature_strict")
    if strict:
        parsed = _parse_bool(str(strict))
        if parsed is not None:
            settings.strict = parsed
    domain = config.getini("openfeature_domain")
    if domain:
        settings.domain = str(domain)
    timeout = config.getini("openfeature_resolve_timeout")
    if timeout:
        with contextlib.suppress(ValueError):
            settings.resolve_timeout = float(timeout)
    override_addopts = config.getini("openfeature_override_addopts")
    if override_addopts:
        parsed = _parse_bool(str(override_addopts))
        if parsed is not None:
            settings.override_addopts = parsed
    addopts_merge = config.getini("openfeature_addopts_merge")
    if addopts_merge:
        settings.addopts_merge = str(addopts_merge)
    addopts_flag_key = config.getini("openfeature_addopts_flag_key")
    if addopts_flag_key:
        settings.addopts_flag_key = str(addopts_flag_key)
    flags_lines = config.getini("openfeature_flags") or []
    if flags_lines:
        merged = dict(settings.flags)
        for line in flags_lines:
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            merged[key.strip()] = value.strip()
        settings.flags = merged


def _apply_env(settings: PluginSettings) -> None:
    bool_vars: dict[str, str] = {
        "PYTEST_OPENFEATURE_AUTO_RESOLVE": "auto_resolve",
        "PYTEST_OPENFEATURE_STRICT": "strict",
        "PYTEST_OPENFEATURE_OVERRIDE_ADDOPTS": "override_addopts",
    }
    for env_key, attr in bool_vars.items():
        raw = os.environ.get(env_key)
        if raw is None:
            continue
        parsed = _parse_bool(raw)
        if parsed is not None:
            setattr(settings, attr, parsed)

    if (raw := os.environ.get("PYTEST_OPENFEATURE_DOMAIN")) is not None:
        settings.domain = raw
    if (raw := os.environ.get("PYTEST_OPENFEATURE_RESOLVE_TIMEOUT")) is not None:
        with contextlib.suppress(ValueError):
            settings.resolve_timeout = float(raw)
    if (raw := os.environ.get("PYTEST_OPENFEATURE_ADDOPTS_MERGE")) is not None:
        settings.addopts_merge = raw
    if (raw := os.environ.get("PYTEST_OPENFEATURE_ADDOPTS_FLAG_KEY")) is not None:
        settings.addopts_flag_key = raw

    provider_type = os.environ.get("PYTEST_OPENFEATURE_PROVIDER")
    if provider_type:
        settings.provider = dict(settings.provider)
        settings.provider["type"] = provider_type
    endpoint = os.environ.get("PYTEST_OPENFEATURE_PROVIDER_ENDPOINT")
    if endpoint:
        settings.provider = dict(settings.provider)
        settings.provider["endpoint"] = endpoint


def _parse_bool(raw: str) -> bool | None:
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    return None


def _validate(settings: PluginSettings) -> None:
    if settings.addopts_merge not in {"append", "prepend", "replace"}:
        raise ValueError(
            f"openfeature_addopts_merge must be 'append', 'prepend' or 'replace'; "
            f"got {settings.addopts_merge!r}"
        )
    if settings.resolve_timeout <= 0:
        raise ValueError(
            f"openfeature_resolve_timeout must be > 0; got {settings.resolve_timeout!r}"
        )
