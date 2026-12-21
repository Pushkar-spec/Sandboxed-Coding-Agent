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
