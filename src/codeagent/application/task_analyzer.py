import json
from typing import Any

from pydantic import ValidationError

from codeagent.domain.model import Message, TaskAnalysis, TaskSpec
from codeagent.domain.ports import LLM
from codeagent.domain.profiles import task_spec_from_analysis


class TaskAnalysisError(Exception):
    """Raised when the LLM response cannot be converted into a valid task analysis."""


class TaskAnalyzer:
    """Analyze a natural-language coding task and produce an approved TaskSpec."""

    SYSTEM_PROMPT = """
You are a task analysis component for a sandboxed coding agent.

Analyze the user's coding task and return ONLY a valid JSON object.

Use this exact schema:
{
    "normalized_task": "A clear, concise description of the task",
    "complexity": "simple | standard | complex",
    "acceptance_criteria": ["criterion 1", "criterion 2"],
    "assumptions": ["assumption 1"],
    "expected_artifacts": ["file or artifact expected"],
    "unresolved_ambiguities": ["unclear requirement"]
}

Rules:
- Do not include Markdown or code fences.
- Do not include explanations outside the JSON object.
- Do not invent requirements that the user did not imply.
- Use "simple", "standard", or "complex" for complexity.
- If important details are unclear, record them in unresolved_ambiguities.
- Never return execution settings such as CPU, memory, timeout,
  network permissions, or retry limits.
"""

    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    def analyze(self, task: str) -> TaskSpec:
        """Analyze a task and convert the result into an application-controlled spec."""

        if not task or not task.strip():
            raise ValueError("Task cannot be empty.")

        cleaned_task = task.strip()

        response = self.llm.complete(
            system=self.SYSTEM_PROMPT,
            messages=[Message(role="user", content=cleaned_task)],
        )

        try:
            analysis_data = self._extract_json(response.text)
            analysis = TaskAnalysis.model_validate(analysis_data)
        except (json.JSONDecodeError, ValueError, ValidationError) as exc:
            raise TaskAnalysisError("The LLM returned an invalid task analysis.") from exc

        return task_spec_from_analysis(analysis, original_task=cleaned_task)

    @staticmethod
    def _extract_json(response_text: str) -> dict[str, Any]:
        """Extract a JSON object from the model response."""

        text = response_text.strip()

        # Support responses wrapped in Markdown code fences.
        if text.startswith("```"):
            lines = text.splitlines()
            if lines[-1].strip() == "```":
                text = "\n".join(lines[1:-1]).strip()

        # Find the beginning of the JSON object if extra text is present.
        start = text.find("{")
        if start == -1:
            raise ValueError("No JSON object found in the model response.")

        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(text[start:])

        if not isinstance(data, dict):
            raise ValueError("Task analysis must be a JSON object.")

        return data
