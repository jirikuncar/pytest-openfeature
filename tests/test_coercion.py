"""Tests for the type-coercion table."""

from __future__ import annotations

from pathlib import Path

import pytest

from pytest_openfeature._coercion import (
    _coerce_path_list,
    _coerce_string_list,
    spec_for_cli_option,
    spec_for_ini_type,
)


@pytest.mark.parametrize(
    ("ini_type", "default", "expected_method"),
    [
        ("string", None, "get_string_details"),
        (None, None, "get_string_details"),
        ("bool", False, "get_boolean_details"),
        ("int", 0, "get_integer_details"),
        ("float", 0.0, "get_float_details"),
        ("linelist", [], "get_object_details"),
        ("args", [], "get_object_details"),
        ("paths", [], "get_object_details"),
        ("pathlist", [], "get_object_details"),
    ],
)
def test_spec_for_ini_type_picks_right_method(ini_type, default, expected_method):
    spec = spec_for_ini_type(ini_type, default)
    assert spec.method == expected_method


def test_spec_for_ini_type_defaults_for_string():
    spec = spec_for_ini_type("string", None)
    assert spec.default == ""


def test_spec_for_ini_type_int_default_coerces():
    spec = spec_for_ini_type("int", "5")
    assert spec.default == 5


def test_spec_for_ini_type_unknown_raises():
    with pytest.raises(ValueError, match="unsupported"):
        spec_for_ini_type("magic", None)


def test_spec_for_cli_option_int():
    spec = spec_for_cli_option(int, 7)
    assert spec.method == "get_integer_details"
    assert spec.default == 7


def test_spec_for_cli_option_str_fallback():
    spec = spec_for_cli_option(None, None)
    assert spec.method == "get_string_details"


def test_coerce_string_list_handles_string_scalar():
    assert _coerce_string_list("foo") == ["foo"]


def test_coerce_string_list_handles_iterable():
    assert _coerce_string_list(["a", 1]) == ["a", "1"]


def test_coerce_string_list_handles_none():
    assert _coerce_string_list(None) == []


def test_coerce_path_list_returns_paths():
    out = _coerce_path_list(["a", "b/c"])
    assert all(isinstance(p, Path) for p in out)
    assert out == [Path("a"), Path("b/c")]
