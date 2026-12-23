import pytest

from codeagent.application.testing.test_harness_validator import (
    TestHarnessValidationError,
    TestHarnessValidator,
)


@pytest.fixture
def validator() -> TestHarnessValidator:
    return TestHarnessValidator()


def test_accepts_valid_test_harness(
    validator: TestHarnessValidator,
) -> None:
    harness = """
from solution import add

def test_add():
    assert add(2, 3) == 5
"""

    validator.validate(harness)


def test_accepts_pytest_import(
    validator: TestHarnessValidator,
) -> None:
    harness = """
import pytest
from solution import add

def test_add():
    assert add(2, 3) == 5
"""

    validator.validate(harness)


def test_rejects_empty_harness(
    validator: TestHarnessValidator,
) -> None:
    with pytest.raises(
        TestHarnessValidationError,
        match="cannot be empty",
    ):
        validator.validate("   ")


def test_rejects_invalid_python_syntax(
    validator: TestHarnessValidator,
) -> None:
    harness = """
def test_add(
    assert 2 + 3 == 5
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="invalid Python syntax",
    ):
        validator.validate(harness)


def test_rejects_blocked_import(
    validator: TestHarnessValidator,
) -> None:
    harness = """
import subprocess

def test_example():
    assert True
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="subprocess",
    ):
        validator.validate(harness)


def test_rejects_blocked_from_import(
    validator: TestHarnessValidator,
) -> None:
    harness = """
from os import system

def test_example():
    assert True
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="os",
    ):
        validator.validate(harness)


def test_rejects_eval_call(
    validator: TestHarnessValidator,
) -> None:
    harness = """
def test_example():
    eval("1 + 1")
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="eval",
    ):
        validator.validate(harness)


def test_rejects_exec_call(
    validator: TestHarnessValidator,
) -> None:
    harness = """
def test_example():
    exec("print('hello')")
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="exec",
    ):
        validator.validate(harness)


def test_rejects_harness_without_test_function(
    validator: TestHarnessValidator,
) -> None:
    harness = """
from solution import add

def add_numbers():
    return add(2, 3)
"""

    with pytest.raises(
        TestHarnessValidationError,
        match="at least one test function",
    ):
        validator.validate(harness)


def test_accepts_multiple_test_functions(
    validator: TestHarnessValidator,
) -> None:
    harness = """
from solution import add

def test_positive_numbers():
    assert add(2, 3) == 5

def test_negative_numbers():
    assert add(-2, -3) == -5
"""

    validator.validate(harness)


def test_accepts_standard_pytest_patterns(
    validator: TestHarnessValidator,
) -> None:
    harness = """
import re
import pytest
from solution import parse_email

@pytest.mark.parametrize("raw", ["a@b.com", "user@example.org"])
def test_valid_emails(raw):
    pattern = re.compile(r".+@.+")
    assert pattern.match(raw)
    assert parse_email(raw) is not None
"""

    validator.validate(harness)


@pytest.mark.parametrize(
    "relative_import",
    [
        "from . import helper\ndef test_x(): assert True",
        "from .helper import run\ndef test_x(): assert True",
        "from ..secret import key\ndef test_x(): assert True",
    ],
)
def test_rejects_relative_imports(
    validator: TestHarnessValidator,
    relative_import: str,
) -> None:
    with pytest.raises(TestHarnessValidationError, match="Relative imports"):
        validator.validate(relative_import)


@pytest.mark.parametrize(
    "suspicious_harness",
    [
        "import builtins\ndef test_x(): builtins.eval('1')",
        "def test_x():\n    return ().__class__.__base__.__subclasses__()",
        "def test_x():\n    return getattr(test_x, '__globals__')",
        "def test_x():\n    return globals()",
    ],
)
def test_rejects_suspicious_reflective_constructs(
    validator: TestHarnessValidator,
    suspicious_harness: str,
) -> None:
    with pytest.raises(TestHarnessValidationError):
        validator.validate(suspicious_harness)
