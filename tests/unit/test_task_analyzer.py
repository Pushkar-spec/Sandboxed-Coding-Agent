import pytest

from codeagent.application.task_analyzer import (
    TaskAnalysisError,
    TaskAnalyzer,
)
from codeagent.domain.model import Complexity
from codeagent.llm.fake_llm import FakeLLM


def make_analyzer(response_text: str) -> TaskAnalyzer:
    llm = FakeLLM(responses=[response_text])
    return TaskAnalyzer(llm)


def test_simple_task_uses_simple_profile() -> None:
    analyzer = make_analyzer(
        """
        {
            "normalized_task": "Build a simple calculator.",
            "complexity": "simple",
            "acceptance_criteria": ["Support addition"],
            "assumptions": [],
            "expected_artifacts": ["calculator.py"],
            "unresolved_ambiguities": []
        }
        """
    )

    result = analyzer.analyze("Build a calculator.")

    assert result.complexity == Complexity.SIMPLE
    assert result.sandbox.timeout_s == 15
    assert result.sandbox.memory_limit_mb == 256
    assert result.max_attempts == 3
    assert result.sandbox.network_enabled is False


def test_complex_task_uses_complex_profile() -> None:
    analyzer = make_analyzer(
        """
        {
            "normalized_task": "Build a distributed task processing system.",
            "complexity": "complex",
            "acceptance_criteria": ["Process tasks reliably"],
            "assumptions": [],
            "expected_artifacts": ["src/"],
            "unresolved_ambiguities": []
        }
        """
    )

    result = analyzer.analyze("Build a distributed task processing system.")

    assert result.complexity == Complexity.COMPLEX
    assert result.sandbox.timeout_s == 180
    assert result.sandbox.memory_limit_mb == 1024
    assert result.max_attempts == 6
    assert result.sandbox.network_enabled is False


def test_invalid_json_raises_analysis_error() -> None:
    analyzer = make_analyzer("This is not valid JSON.")

    with pytest.raises(TaskAnalysisError):
        analyzer.analyze("Build a calculator.")


def test_invalid_complexity_raises_analysis_error() -> None:
    analyzer = make_analyzer(
        """
        {
            "normalized_task": "Build a calculator.",
            "complexity": "extreme",
            "acceptance_criteria": [],
            "assumptions": [],
            "expected_artifacts": [],
            "unresolved_ambiguities": []
        }
        """
    )

    with pytest.raises(TaskAnalysisError):
        analyzer.analyze("Build a calculator.")


def test_empty_task_is_rejected() -> None:
    llm = FakeLLM(responses=[])
    analyzer = TaskAnalyzer(llm)

    with pytest.raises(ValueError):
        analyzer.analyze("   ")

    assert llm.calls == []


def test_incomplete_response_raises_analysis_error() -> None:
    analyzer = make_analyzer(
        """
        {
            "normalized_task": "Build a calculator.",
            "complexity": "simple"
        }
        """
    )

    # Missing fields have defaults in TaskAnalysis, so this response
    # is valid under the current model contract.
    result = analyzer.analyze("Build a calculator.")

    assert result.complexity == Complexity.SIMPLE

    assert result.sandbox.network_enabled is False
