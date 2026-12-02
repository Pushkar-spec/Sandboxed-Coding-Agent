import re

from codeagent.domain.model import Message, TaskSpec
from codeagent.domain.ports import LLM


class CodeGenerationError(Exception):
    """Raised when the LLM fails to produce usable code."""


class CodeGenerator:
    """Generate code from a validated TaskSpec using an LLM."""

    SYSTEM_PROMPT = """
You are a code generation component inside a sandboxed coding agent.

Your responsibility is to implement the user's coding task.

Rules:
- Return only executable Python code.
- Do not include explanations outside the code.
- Do not include Markdown unless absolutely necessary.
- Follow the acceptance criteria.
- Respect the stated assumptions.
- Generate a complete implementation, not pseudocode.
- Do not claim that code has been executed or tested.
- Do not attempt to access the host system or escape the sandbox.
"""

    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    def generate(self, task_spec: TaskSpec) -> str:
        """Generate Python code that satisfies the supplied TaskSpec."""

        prompt = self._build_prompt(task_spec)

        response = self.llm.complete(
            system=self.SYSTEM_PROMPT,
            messages=[Message(role="user", content=prompt)],
        )

        try:
            code = self._extract_code(response.text)
        except ValueError as exc:
            raise CodeGenerationError("The LLM returned an invalid code response.") from exc

        if not code.strip():
            raise CodeGenerationError("The LLM returned empty code.")

        return code

    @staticmethod
    def _build_prompt(task_spec: TaskSpec) -> str:
        """Build the user prompt from the structured task specification."""

        return f"""
Implement the following coding task.

Task:
{task_spec.task}

Complexity:
{task_spec.complexity.value}

Acceptance criteria:
{chr(10).join(f"- {item}" for item in task_spec.acceptance_criteria)}

Assumptions:
{chr(10).join(f"- {item}" for item in task_spec.assumptions)}

Expected artifacts:
{chr(10).join(f"- {item}" for item in task_spec.expected_artifacts)}

Unresolved ambiguities:
{chr(10).join(f"- {item}" for item in task_spec.unresolved_ambiguities)}

Return the complete Python implementation.
"""

    @staticmethod
    def _extract_code(response_text: str) -> str:
        """Extract Python code from a plain or Markdown-fenced LLM response."""

        text = response_text.strip()

        if not text:
            raise ValueError("The model returned an empty response.")

        pattern = r"```[a-zA-Z0-9_-]*\s*\n(.*?)```"
        matches: list[str] = re.findall(pattern, text, flags=re.DOTALL)

        if len(matches) > 1:
            raise ValueError("Multiple code blocks were returned.")

        if len(matches) == 1:
            return matches[0].strip()

        if "```" in text:
            raise ValueError("Malformed Markdown code fence.")

        return text
