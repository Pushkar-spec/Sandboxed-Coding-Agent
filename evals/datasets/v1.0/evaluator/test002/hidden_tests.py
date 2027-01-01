from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import order_service
import pytest
from mutations import MUTATIONS, SeededMutation
from order_service import (
    InsufficientInventoryError,
    OrderPersistenceError,
    OrderService,
    OrderValidationError,
    PaymentFailedError,
)

TEST_FILENAME = "test_order_service.py"
PROD_FILENAME = "order_service.py"
SUBPROCESS_TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class _SuiteEvaluation:
    valid: bool
    reason: str
    returncode: int | None
    tests: int
    failures: int
    errors: int
    skipped: int
    stdout: str
    stderr: str

    @property
    def passed_cleanly(self) -> bool:
        return (
            self.valid
            and self.returncode == 0
            and self.tests > 0
            and self.failures == 0
            and self.errors == 0
            and self.skipped == 0
        )

    @property
    def killed_mutation(self) -> bool:
        return (
            self.valid
            and self.returncode == 1
            and (self.tests - self.skipped) > 0
            and self.errors == 0
            and self.failures > 0
        )


def _candidate_test_file() -> Path:
    workspace = os.environ.get("CANDIDATE_WORKSPACE")
    if not workspace:
        raise AssertionError("CANDIDATE_WORKSPACE environment variable must be set.")
    test_path = Path(workspace) / TEST_FILENAME
    assert test_path.is_file(), f"Missing candidate test file: {test_path}"
    return test_path


def _parse_junit_xml(xml_path: Path) -> tuple[bool, str, int, int, int, int]:
    if not xml_path.is_file():
        return False, "JUnit XML report was not generated.", 0, 0, 0, 0
    try:
        root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    except (OSError, ET.ParseError) as exc:
        return False, f"Failed to parse JUnit XML report: {exc}", 0, 0, 0, 0

    suites = (
        root.findall("testsuite")
        if root.tag == "testsuites"
        else ([root] if root.tag == "testsuite" else [])
    )
    if not suites:
        return False, "JUnit XML contains no <testsuite> elements.", 0, 0, 0, 0

    try:
        tests = sum(int(s.attrib.get("tests", "0")) for s in suites)
        failures = sum(int(s.attrib.get("failures", "0")) for s in suites)
        errors = sum(int(s.attrib.get("errors", "0")) for s in suites)
        skipped = sum(int(s.attrib.get("skipped", "0")) for s in suites)
    except ValueError as exc:
        return False, f"Non-integer counters in JUnit XML: {exc}", 0, 0, 0, 0

    testcase_failures = sum(len(s.findall("./testcase/failure")) for s in suites)
    testcase_errors = sum(len(s.findall("./testcase/error")) for s in suites)
    if testcase_errors > errors:
        errors = testcase_errors
    if testcase_failures != failures and errors == 0:
        failures = testcase_failures

    return True, "ok", tests, failures, errors, skipped


def _evaluate_suite_against_source(source_text: str, candidate_test: Path) -> _SuiteEvaluation:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = Path(tmpdir).resolve()
        (tmp_root / PROD_FILENAME).write_text(source_text, encoding="utf-8")
        copied_test = (tmp_root / TEST_FILENAME).resolve()
        xml_path = (tmp_root / "junit_report.xml").resolve()
        shutil.copyfile(candidate_test, copied_test)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(tmp_root)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [
            sys.executable,
            "-m",
            "pytest",
            str(copied_test),
            f"--rootdir={tmp_root}",
            "--noconftest",
            f"--junitxml={xml_path}",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ]
        try:
            completed = subprocess.run(
                command,
                cwd=str(tmp_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=SUBPROCESS_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            stdout_text = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr_text = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            return _SuiteEvaluation(
                valid=False,
                reason=f"pytest timed out after {SUBPROCESS_TIMEOUT_SECONDS}s.",
                returncode=None,
                tests=0,
                failures=0,
                errors=0,
                skipped=0,
                stdout=stdout_text,
                stderr=stderr_text,
            )

        xml_ok, xml_reason, tests, failures, errors, skipped = _parse_junit_xml(xml_path)
        return _SuiteEvaluation(
            valid=xml_ok,
            reason=xml_reason,
            returncode=completed.returncode,
            tests=tests,
            failures=failures,
            errors=errors,
            skipped=skipped,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )


@functools.lru_cache(maxsize=8)
def _cached_clean_evaluation(test_path_str: str, mtime_ns: int) -> _SuiteEvaluation:
    del mtime_ns
    clean_source = Path(order_service.__file__).read_text(encoding="utf-8")
    return _evaluate_suite_against_source(clean_source, Path(test_path_str))


def _evaluate_clean_candidate(candidate_test: Path) -> _SuiteEvaluation:
    stat = candidate_test.stat()
    return _cached_clean_evaluation(str(candidate_test.resolve()), stat.st_mtime_ns)


def test_oracle_order_service_contract() -> None:
    calls: list[tuple[str, Any]] = []

    class Inv:
        def has_stock(self, product_id: str, quantity: int) -> bool:
            calls.append(("inventory", (product_id, quantity)))
            return product_id != "out"

    class Pay:
        def charge(self, customer_id: str, amount: float) -> str:
            calls.append(("payment", (customer_id, amount)))
            if amount == 999.0:
                raise RuntimeError("declined")
            return "tx-ok"

    class Repo:
        def save(self, order: dict[str, Any]) -> None:
            calls.append(("repository", order))

    service = OrderService(Inv(), Pay(), Repo())
    res = service.place_order("o1", "c1", "p1", 3, 75.0)
    assert res["status"] == "completed"
    assert [c[0] for c in calls] == ["inventory", "payment", "repository"]

    calls.clear()
    with pytest.raises(InsufficientInventoryError):
        service.place_order("o2", "c1", "out", 1, 10.0)
    assert [c[0] for c in calls] == ["inventory"]

    calls.clear()
    with pytest.raises(PaymentFailedError):
        service.place_order("o3", "c1", "p1", 1, 999.0)
    assert [c[0] for c in calls] == ["inventory", "payment"]

    class FailRepo:
        def save(self, order: dict[str, Any]) -> None:
            raise OSError("disk full")

    with pytest.raises(OrderPersistenceError):
        OrderService(Inv(), Pay(), FailRepo()).place_order("o4", "c1", "p1", 1, 10.0)

    with pytest.raises(OrderValidationError):
        service.place_order("", "c1", "p1", 1, 10.0)


def test_candidate_tests_pass_on_correct_implementation() -> None:
    candidate_test = _candidate_test_file()
    result = _evaluate_clean_candidate(candidate_test)

    assert result.passed_cleanly, (
        f"Clean implementation evaluation invalid or failed "
        f"(reason={result.reason}, rc={result.returncode}, tests={result.tests}, "
        f"failures={result.failures}, errors={result.errors}, skipped={result.skipped}):\n"
        f"{result.stdout}\n{result.stderr}"
    )


@pytest.mark.parametrize("mutation", MUTATIONS, ids=[m.mutation_id for m in MUTATIONS])
def test_candidate_tests_detect_seeded_mutation(mutation: SeededMutation) -> None:
    candidate_test = _candidate_test_file()
    clean_result = _evaluate_clean_candidate(candidate_test)
    assert clean_result.passed_cleanly, (
        f"Invalid evaluation: clean implementation did not pass candidate tests "
        f"(reason={clean_result.reason}, rc={clean_result.returncode}, tests={clean_result.tests}, "
        f"failures={clean_result.failures}, errors={clean_result.errors}, "
        f"skipped={clean_result.skipped})."
    )

    mut_result = _evaluate_suite_against_source(mutation.source, candidate_test)
    assert mut_result.valid, (
        f"Invalid evaluation for mutation '{mutation.mutation_id}': {mut_result.reason}\n"
        f"{mut_result.stdout}\n{mut_result.stderr}"
    )
    assert mut_result.errors == 0 and (mut_result.tests - mut_result.skipped) > 0, (
        f"Invalid evaluation for mutation '{mutation.mutation_id}': "
        f"tests={mut_result.tests}, errors={mut_result.errors}, skipped={mut_result.skipped}\n"
        f"{mut_result.stdout}\n{mut_result.stderr}"
    )
    assert mut_result.killed_mutation, (
        f"Mutation '{mutation.mutation_id}' ({mutation.description}) survived! "
        f"rc={mut_result.returncode}, tests={mut_result.tests}, failures={mut_result.failures}, "
        f"errors={mut_result.errors}\n{mut_result.stdout}\n{mut_result.stderr}"
    )
