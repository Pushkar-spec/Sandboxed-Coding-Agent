from pathlib import Path

import pytest

from codeagent.application.code_generator import (
    CodeGenerationError,
    CodeGenerator,
)
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.domain.model import TaskSpec
from codeagent.llm.fake_llm import FakeLLM


def make_generator(response: str) -> CodeGenerator:
    llm = FakeLLM(responses=[response])
    return CodeGenerator(llm)


def make_repository_context() -> RepositoryContext:
    return RepositoryContext(
        root=Path("."),
        task="Test task",
    )


def test_generates_code_from_task_spec() -> None:
    generator = make_generator('print("Hello, World!")')

    task_spec = TaskSpec(
        task="Print Hello World",
        acceptance_criteria=("Print Hello, World!",),
    )

    result = generator.generate(task_spec, make_repository_context())

    assert result == 'print("Hello, World!")'


def test_extracts_code_from_markdown_fence() -> None:
    generator = make_generator(
        """```python
print("Hello,")
print("World!")
```"""
    )

    task_spec = TaskSpec(task="Print Hello World")

    result = generator.generate(task_spec, make_repository_context())

    assert result == 'print("Hello,")\nprint("World!")'


def test_rejects_empty_response() -> None:
    generator = make_generator("   ")

    task_spec = TaskSpec(task="Print Hello World")

    with pytest.raises(CodeGenerationError):
        generator.generate(task_spec, make_repository_context())


def test_rejects_multiple_code_blocks() -> None:
    generator = make_generator(
        """```python
print("First")
```

```
print("Second")
```"""
    )

    task_spec = TaskSpec(task="Print Hello World")

    with pytest.raises(CodeGenerationError):
        generator.generate(task_spec, make_repository_context())


def test_rejects_malformed_code_fence() -> None:
    generator = make_generator('```python\nprint("Hello")')

    task_spec = TaskSpec(task="Print Hello World")

    with pytest.raises(CodeGenerationError):
        generator.generate(task_spec, make_repository_context())
