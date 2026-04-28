"""Type coercion between pytest option types and OpenFeature evaluation methods."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_type_hints

if TYPE_CHECKING:
    from openfeature.client import OpenFeatureClient
    from openfeature.evaluation_context import EvaluationContext
    from openfeature.flag_evaluation import FlagEvaluationDetails


# pytest ini types: 'string', 'paths', 'pathlist', 'args', 'linelist', 'bool',
# 'int', 'float'.

_INI_BOOL = "bool"
_INI_INT = "int"
_INI_FLOAT = "float"
_INI_STRING = "string"
_INI_LINELIST = "linelist"
_INI_ARGS = "args"
_INI_PATHS = "paths"
_INI_PATHLIST = "pathlist"


@dataclass(frozen=True)
class CoercionSpec:
    """Description of how to fetch and coerce a value for one option.

    ``method`` is the name of the OpenFeatureClient method to call
    (``get_boolean_details`` etc.). ``post`` is an optional post-processing
    callable applied to the resolved value.
    """

    method: str
    default: Any
    post: Any = None  # Callable[[Any], Any] | None


def spec_for_ini_type(ini_type: str | None, default: Any) -> CoercionSpec:
    """Return a CoercionSpec for a pytest ini option type."""

    if ini_type in (None, "", _INI_STRING):
        return CoercionSpec("get_string_details", "" if default is None else str(default))
    if ini_type == _INI_BOOL:
        return CoercionSpec("get_boolean_details", bool(default) if default is not None else False)
    if ini_type == _INI_INT:
        return CoercionSpec("get_integer_details", int(default) if default is not None else 0)
    if ini_type == _INI_FLOAT:
        return CoercionSpec("get_float_details", float(default) if default is not None else 0.0)
    if ini_type in (_INI_LINELIST, _INI_ARGS):
        return CoercionSpec(
            "get_object_details",
            list(default) if default else [],
            post=_coerce_string_list,
        )
    if ini_type in (_INI_PATHS, _INI_PATHLIST):
        return CoercionSpec(
            "get_object_details",
            list(default) if default else [],
            post=_coerce_path_list,
        )
    raise ValueError(f"unsupported pytest ini type: {ini_type!r}")


_TYPE_TO_METHOD: dict[type, str] = {
    bool: "get_boolean_details",
    int: "get_integer_details",
    float: "get_float_details",
    str: "get_string_details",
}

_TYPE_TO_DEFAULT: dict[type, Any] = {
    bool: False,
    int: 0,
    float: 0.0,
    str: "",
}


def _input_type(callable_type: Any) -> type | None:
    """Return the first parameter's type annotation from a callable."""
    try:
        hints = get_type_hints(callable_type)
    except Exception:
        return None
    sig = inspect.signature(callable_type)
    for name in sig.parameters:
        return hints.get(name)
    return None


def spec_for_cli_option(option_type: Any, default: Any) -> CoercionSpec:
    """Return a CoercionSpec for an argparse-typed CLI option.

    For custom callables (e.g. ``seed_type(string: str) -> str | int``),
    the *input* type determines the OpenFeature method — mirroring argparse,
    which passes a string to the ``type`` callable.  The callable itself is
    stored as ``post`` so the resolved value is converted the same way.
    """

    if option_type in _TYPE_TO_METHOD:
        method = _TYPE_TO_METHOD[option_type]
        d = _TYPE_TO_DEFAULT.get(option_type) if default is None else default
        return CoercionSpec(method, d)

    if callable(option_type) and option_type is not str:
        in_type = _input_type(option_type)
        method = (
            _TYPE_TO_METHOD.get(in_type, "get_string_details") if in_type else "get_string_details"
        )
        d = _TYPE_TO_DEFAULT.get(in_type, "") if default is None else str(default)
        return CoercionSpec(method, d, post=option_type)

    # str or unknown -> string, no post-processing.
    return CoercionSpec("get_string_details", "" if default is None else str(default))


def _coerce_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value]


def _coerce_path_list(value: Any) -> list[Path]:
    return [Path(s) for s in _coerce_string_list(value)]


def evaluate(
    client: OpenFeatureClient,
    spec: CoercionSpec,
    flag_key: str,
    context: EvaluationContext | None,
) -> FlagEvaluationDetails:
    """Call the right typed evaluation method on ``client``."""
    method = getattr(client, spec.method)
    return method(flag_key, spec.default, evaluation_context=context)
