# TEST001: Write unit tests for a calculator module

## Task ID

test001

## Category

Test engineering

## Difficulty

Easy

## Language

Python

## Problem description

`calculator.py` implements four arithmetic functions (`add`, `subtract`, `multiply`, `divide`) with strict input validation and error handling. The existing `test_calculator.py` file contains only minimal placeholder tests.

Your task is to write a comprehensive unit test suite in `test_calculator.py` that verifies all specified behaviour of `calculator.py` and detects buggy calculator implementations without modifying `calculator.py`.

## Requirements

1. Edit **only** `test_calculator.py`. Do **not** modify `calculator.py`.
2. Preserve compatibility with the existing `calculator.py` public interface:
   - `add(a, b) -> float`
   - `subtract(a, b) -> float`
   - `multiply(a, b) -> float`
   - `divide(a, b) -> float`
3. Cover all specified behaviour in `test_calculator.py`:
   - positive and negative integers and floating-point numbers,
   - zero operands (including `0`, `0.0`, and `-0.0`),
   - fractional division without truncation (e.g., `5 / 2 == 2.5`),
   - division by zero raising `ZeroDivisionError`,
   - invalid input types (`bool`, `str`, `None`, collections, etc.) raising `TypeError`,
   - non-finite float values (`float("nan")`, `float("inf")`, `float("-inf")`) raising `ValueError`,
   - boundary cases (large/small finite floats, negative pairs, order-sensitive operations such as `subtract` and `divide`).

## Constraints

- Edit only `test_calculator.py`. Do not modify production code.
- Use only Python standard library utilities and `pytest`.
- Keep all tests deterministic and self-contained.

## Expected calculator behaviour

- All four functions accept `int` or `float` (excluding `bool`) operands and reject `bool` or non-numeric types with `TypeError`.
- Non-finite floats (`nan`, `inf`, `-inf`) raise `ValueError` for all four functions.
- `add(a, b)` returns `float(a) + float(b)`.
- `subtract(a, b)` returns `float(a) - float(b)`.
- `multiply(a, b)` returns `float(a) * float(b)`.
- `divide(a, b)` returns `float(a) / float(b)`, raising `ZeroDivisionError` when `b == 0`.

## Acceptance criteria

- `calculator.py` remains byte-for-byte unmodified.
- All tests in `test_calculator.py` pass against `calculator.py`.
- Submitted tests detect all seeded calculator behavioural defects during evaluation.
