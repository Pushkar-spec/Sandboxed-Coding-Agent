
import pytest

from codeagent.application.testing.test_generator import (
    TestGenerationError,
    TestGenerator,
)
from codeagent.domain.model import TaskSpec
from codeagent.llm.fake_llm import FakeLLM


@pytest.fixture
def task_spec() -> TaskSpec:
    return TaskSpec(
        task="Create a function that adds two numbers.",
        acceptance_criteria=(
            "The function should return the sum of two numbers.",
            "The function should support negative numbers.",
        ),
        expected_artifacts=("solution.py",),
    )


def test_generate_harness_from_plain_python(
    task_spec: TaskSpec,
) -> None:
    harness = """
from solution import add

def test_add():
    assert add(2, 3) == 5
"""

    llm = FakeLLM(responses=[harness])
    generator = TestGenerator(llm=llm)

    result = generator.generate(
        task_spec=task_spec,
        solution_code="def add(a, b): return a + b",
    )

    assert "def test_add()" in result
    assert "assert add(2, 3) == 5" in result
    assert len(llm.calls) == 1


def test_generate_harness_from_markdown_code_block(
    task_spec: TaskSpec,
) -> None:
    response = """Here are the tests:

```python
from solution import add

def test_add():
    assert add(2, 3) == 5
```
"""

    llm = FakeLLM(responses=[response])
    generator = TestGenerator(llm=llm)

    result = generator.generate(
        task_spec=task_spec,
        solution_code="def add(a, b): return a + b",
    )

    assert result.startswith("from solution import add")
    assert "```" not in result


def test_reject_empty_llm_response(
    task_spec: TaskSpec,
) -> None:
    llm = FakeLLM(responses=[""])
    generator = TestGenerator(llm=llm)

    with pytest.raises(
        TestGenerationError,
        match="invalid test harness",
    ):
        generator.generate(
            task_spec=task_spec,
            solution_code="def add(a, b): return a + b",
        )


def test_reject_multiple_code_blocks(
    task_spec: TaskSpec,
) -> None:
    response = """```python
def test_one():
    assert True
```

```python
def test_two():
    assert True
```
"""

    llm = FakeLLM(responses=[response])
    generator = TestGenerator(llm=llm)

    with pytest.raises(
        TestGenerationError,
        match="invalid test harness",
    ):
        generator.generate(
            task_spec=task_spec,
            solution_code="def add(a, b): return a + b",
        )


def test_reject_empty_solution_before_calling_llm(
    task_spec: TaskSpec,
) -> None:
    llm = FakeLLM(responses=["unused"])
    generator = TestGenerator(llm=llm)

    with pytest.raises(
        TestGenerationError,
        match="empty solution",
    ):
        generator.generate(
            task_spec=task_spec,
            solution_code="   ",
        )

    assert len(llm.calls) == 0


def test_prompt_contains_task_and_solution(
    task_spec: TaskSpec,
) -> None:
    llm = FakeLLM(
        responses=[
            "def test_add():\n    assert True"
        ]
    )
    generator = TestGenerator(llm=llm)

    solution = "def add(a, b): return a + b"

    generator.generate(
        task_spec=task_spec,
        solution_code=solution,
    )

    assert len(llm.calls) == 1

    system_prompt, messages = llm.calls[0]

    user_prompt = messages[0].content

    assert "Create a function that adds two numbers." in user_prompt
    assert "The function should support negative numbers." in user_prompt
    assert solution in user_prompt
    assert "untrusted data" in system_prompt.lower()
