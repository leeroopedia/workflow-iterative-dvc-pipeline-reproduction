"""Tests for the string interpolation engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.interpolate import interpolate_string, resolve_variables


def test_simple_substitution():
    result = interpolate_string("hello ${name}", {"name": "world"})
    assert result == "hello world"


def test_full_variable_preserves_type():
    result = interpolate_string("${lr}", {"lr": 0.001})
    assert result == 0.001
    assert isinstance(result, float)


def test_nested_key():
    context = {"train": {"lr": 0.001, "epochs": 10}}
    result = interpolate_string("${train.lr}", context)
    assert result == 0.001


def test_multiple_substitutions():
    result = interpolate_string(
        "python train.py --lr=${lr} --epochs=${epochs}",
        {"lr": "0.001", "epochs": "10"},
    )
    assert result == "python train.py --lr=0.001 --epochs=10"


def test_unresolved_variable_unchanged():
    result = interpolate_string("${missing}", {})
    assert result == "${missing}"


def test_resolve_variables_dict():
    data = {"cmd": "train --lr=${lr}", "deps": ["${data_file}"]}
    context = {"lr": "0.001", "data_file": "data.csv"}
    result = resolve_variables(data, context)
    assert result == {"cmd": "train --lr=0.001", "deps": ["data.csv"]}


def test_resolve_variables_nested():
    data = {"outer": {"inner": "${val}"}}
    result = resolve_variables(data, {"val": 42})
    assert result == {"outer": {"inner": 42}}


if __name__ == "__main__":
    test_simple_substitution()
    test_full_variable_preserves_type()
    test_nested_key()
    test_multiple_substitutions()
    test_unresolved_variable_unchanged()
    test_resolve_variables_dict()
    test_resolve_variables_nested()
    print("All interpolation tests passed!")
