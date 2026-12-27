import json

import pytest

from codeagent.application.execution.execution_planner import (
    ExecutionPlanner,
    ExecutionPlanningError,
)
from codeagent.application.repository_discovery.models import (
    FileContent,
    RepositoryContext,
)
from codeagent.domain.model import (
    ExecutionPlan,
    ExecutionStepType,
    FailureKind,
    RetryFeedback,
    TaskSpec,
)
from codeagent.llm.fake_llm import FakeLLM


def create_task_spec() -> TaskSpec:
    return TaskSpec(
        task="Add a login endpoint using JWT authentication",
        acceptance_criteria=[
            "Users can log in with valid credentials",
            "The endpoint returns a JWT token",
        ],
        expected_artifacts=["login.py"],
    )


def create_repository_context() -> RepositoryContext:
    return RepositoryContext(
        root="project",
        task="Add a login endpoint using JWT authentication",
        relevant_files=("src/app.py", "src/auth.py"),
        file_contents=(
            FileContent(
                path="src/app.py",
                content="from auth import authenticate",
                size_bytes=32,
            ),
            FileContent(
                path="src/auth.py",
                content="def authenticate(username, password): pass",
                size_bytes=45,
            ),
        ),
        read_failures=(),
    )


def create_valid_plan_response() -> str:
    return json.dumps(
        {
            "plan_summary": "Implement and test the login endpoint.",
            "steps": [
                {
                    "step_id": "step_1",
                    "step_type": "inspect",
                    "description": "Inspect the existing authentication code.",
                    "target_files": ["src/auth.py"],
                    "depends_on": [],
                },
                {
                    "step_id": "step_2",
                    "step_type": "generate",
                    "description": "Implement the login endpoint.",
                    "target_files": ["src/app.py"],
                    "depends_on": ["step_1"],
                },
                {
                    "step_id": "step_3",
                    "step_type": "execute",
                    "description": "Execute the login endpoint code.",
                    "target_files": [],
                    "depends_on": ["step_2"],
                },
                {
                    "step_id": "step_4",
                    "step_type": "test",
                    "description": "Test the login endpoint.",
                    "target_files": ["src/app.py"],
                    "depends_on": ["step_3"],
                },
            ],
        }
    )


def create_planner(response: str) -> tuple[ExecutionPlanner, FakeLLM]:
    fake_llm = FakeLLM(responses=[response])
    planner = ExecutionPlanner(llm=fake_llm)
    return planner, fake_llm


def test_plan_returns_valid_execution_plan() -> None:
    planner, _ = create_planner(create_valid_plan_response())

    plan = planner.plan(
        task_spec=create_task_spec(),
        repository_context=create_repository_context(),
    )

    assert isinstance(plan, ExecutionPlan)
    assert plan.plan_summary == "Implement and test the login endpoint."
    assert len(plan.steps) == 4
    assert plan.steps[0].step_type == ExecutionStepType.INSPECT
    assert plan.steps[1].depends_on == ("step_1",)
    assert plan.steps[2].depends_on == ("step_2",)
    assert plan.steps[3].depends_on == ("step_3",)


def test_plan_handles_markdown_wrapped_json() -> None:
    response = f"```json\n{create_valid_plan_response()}\n```"
    planner, _ = create_planner(response)

    plan = planner.plan(
        task_spec=create_task_spec(),
        repository_context=create_repository_context(),
    )

    assert isinstance(plan, ExecutionPlan)
    assert len(plan.steps) == 4


def test_plan_raises_error_for_invalid_json() -> None:
    planner, _ = create_planner("This is not valid JSON")

    with pytest.raises(ExecutionPlanningError):
        planner.plan(
            task_spec=create_task_spec(),
            repository_context=create_repository_context(),
        )


def test_plan_raises_error_for_invalid_step_type() -> None:
    response_data = json.loads(create_valid_plan_response())
    response_data["steps"][0]["step_type"] = "delete"
    planner, _ = create_planner(json.dumps(response_data))

    with pytest.raises(ExecutionPlanningError):
        planner.plan(
            task_spec=create_task_spec(),
            repository_context=create_repository_context(),
        )


def test_plan_raises_error_for_circular_dependencies() -> None:
    response_data = json.loads(create_valid_plan_response())

    response_data["steps"][0]["depends_on"] = ["step_3"]

    planner, _ = create_planner(json.dumps(response_data))

    with pytest.raises(ExecutionPlanningError):
        planner.plan(
            task_spec=create_task_spec(),
            repository_context=create_repository_context(),
        )


def test_plan_raises_error_for_empty_response() -> None:
    planner, _ = create_planner("")

    with pytest.raises(ExecutionPlanningError):
        planner.plan(
            task_spec=create_task_spec(),
            repository_context=create_repository_context(),
        )


def test_plan_sends_task_and_repository_context_to_llm() -> None:
    planner, fake_llm = create_planner(create_valid_plan_response())

    planner.plan(
        task_spec=create_task_spec(),
        repository_context=create_repository_context(),
    )

    assert len(fake_llm.calls) == 1

    _, messages = fake_llm.calls[0]
    payload = json.loads(messages[0].content)

    assert payload["task_spec"]["task"] == ("Add a login endpoint using JWT authentication")

    assert payload["repository_context"]["root"] == "project"

    assert "src/app.py" in payload["repository_context"]["relevant_files"]

    file_contents = payload["repository_context"]["file_contents"]

    assert any(file["path"] == "src/app.py" for file in file_contents)


def test_plan_respects_file_content_size_limit() -> None:
    planner, fake_llm = create_planner(create_valid_plan_response())

    planner.plan(
        task_spec=create_task_spec(),
        repository_context=create_repository_context(),
    )

    _, messages = fake_llm.calls[0]
    payload = json.loads(messages[0].content)

    file_contents = payload["repository_context"]["file_contents"]

    for file in file_contents:
        assert len(file["content"]) <= planner.MAX_FILE_CONTENT_CHARS


def test_build_payload_includes_retry_feedback() -> None:
    planner, _ = create_planner(create_valid_plan_response())
    task_spec = create_task_spec()
    repository_context = create_repository_context()

    feedback = RetryFeedback(
        attempt_number=1,
        failure_kind=FailureKind.EXECUTION_ERROR,
        failure_message="TypeError occurred",
    )

    payload = planner._build_payload(
        task_spec,
        repository_context,
        retry_feedback=(feedback,),
    )

    assert len(payload["retry_feedback"]) == 1
    assert payload["retry_feedback"][0]["failure_message"] == "TypeError occurred"


def test_build_payload_keeps_only_latest_two_feedbacks() -> None:
    planner, _ = create_planner(create_valid_plan_response())
    task_spec = create_task_spec()
    repository_context = create_repository_context()

    feedback = tuple(
        RetryFeedback(
            attempt_number=i,
            failure_message=f"Failure {i}",
        )
        for i in range(1, 4)
    )

    payload = planner._build_payload(
        task_spec,
        repository_context,
        retry_feedback=feedback,
    )

    assert len(payload["retry_feedback"]) == 2
    assert payload["retry_feedback"][0]["attempt_number"] == 2
    assert payload["retry_feedback"][1]["attempt_number"] == 3


def test_build_payload_without_feedback_returns_empty_list() -> None:
    planner, _ = create_planner(create_valid_plan_response())
    task_spec = create_task_spec()
    repository_context = create_repository_context()

    payload = planner._build_payload(
        task_spec,
        repository_context,
    )

    assert payload["retry_feedback"] == []


def test_planner_prompt_specifies_mandatory_stages_and_ordering() -> None:
    prompt = ExecutionPlanner.SYSTEM_PROMPT.lower()
    assert "exactly one generate step" in prompt
    assert "one execute step" in prompt
    assert "one test step" in prompt
    assert "execute must depend on generate" in prompt
    assert "test must depend on execute" in prompt
