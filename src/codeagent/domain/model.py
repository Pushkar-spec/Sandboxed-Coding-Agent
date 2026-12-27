# defines the data going into and coming out of a sandbox.

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


class SandboxConfig(BaseModel):
    """Resource and permission settings for one sandbox execution."""

    timeout_s: int = Field(default=30, gt=0)  # maximum permitted execution time in seconds
    memory_limit_mb: int = Field(default=512, gt=0)  # memory limit for the container in MB
    cpu_limit: float = Field(default=1.0, gt=0)
    network_enabled: bool = False  # Whether network access is requested for this execution.
    # Additional packages requested for the execution environment.
    packages: list[str] = Field(default_factory=list)
    max_output_chars: int = Field(default=100_000, gt=0)
    max_artifact_count: int = Field(default=50, gt=0)
    max_artifact_bytes: int = Field(default=5_000_000, gt=0)


class SandboxResult(BaseModel):
    """Structured outcome of a sandbox execution."""

    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration_s: float = Field(default=0.0, ge=0)
    timed_out: bool = False
    artifacts: dict[str, int] = Field(default_factory=dict)
    oom_killed: bool = False


class Complexity(StrEnum):
    SIMPLE = "simple"
    STANDARD = "standard"
    COMPLEX = "complex"


class Message(BaseModel):
    role: str
    content: str


class LLMResponse(BaseModel):
    text: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


# input_tokens and output_tokens: Help us track API usage and eventually estimate costs.


class TaskSpec(BaseModel):  # for fallback
    task: str
    complexity: Complexity = Complexity.STANDARD
    acceptance_criteria: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    expected_artifacts: tuple[str, ...] = ()
    unresolved_ambiguities: tuple[str, ...] = ()
    original_task: str | None = None


class TaskAnalysis(BaseModel):
    """Structured understanding of a user's coding task."""

    normalized_task: str = Field(min_length=1)
    complexity: Complexity

    acceptance_criteria: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    expected_artifacts: tuple[str, ...] = ()
    unresolved_ambiguities: tuple[str, ...] = ()

    @field_validator("normalized_task")
    @classmethod
    def validate_normalized_task(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("normalized_task cannot be empty")
        return value

    # cls -> refers to taskanalysis class


class FailureKind(StrEnum):
    """Categories of failures during an agent attempt."""

    GENERATION_ERROR = "generation_error"
    EXECUTION_ERROR = "execution_error"
    TIMEOUT = "timeout"
    OUT_OF_MEMORY = "out_of_memory"
    SANDBOX_ERROR = "sandbox_error"
    EVALUATION_FAILED = "evaluation_failed"


class RetryFeedback(BaseModel):
    """Bounded diagnostic information from a previous execution attempt."""

    attempt_number: int = Field(gt=0)

    failure_kind: FailureKind | None = None

    failure_message: str | None = Field(
        default=None,
        max_length=1000,
    )

    stdout_excerpt: str | None = Field(
        default=None,
        max_length=1000,
    )

    stderr_excerpt: str | None = Field(
        default=None,
        max_length=1500,
    )

    failed_tests: tuple[str, ...] = Field(
        default=(),
        max_length=5,
    )

    failed_criteria: tuple[str, ...] = Field(
        default=(),
        max_length=5,
    )


class RunStatus(StrEnum):
    """Terminal status of an agent run."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class RuntimeReport(BaseModel):
    """Monitoring report for one sandbox execution."""

    sandbox_result: SandboxResult

    status: RunStatus

    failure_kind: FailureKind | None = None

    failure_message: str | None = None


class ExecutionStepStatus(StrEnum):
    """Lifecycle status of an individual execution step."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"


class EvaluationReport(BaseModel):
    """Result of evaluating generated code against task requirements."""

    passed: bool
    feedback: tuple[str, ...] = ()
    failed_criteria: tuple[str, ...] = ()


class EvaluationStatus(StrEnum):
    """Explicit lifecycle status of the evaluation stage."""

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    NOT_PERFORMED = "not_performed"
    NOT_REQUIRED = "not_required"


class ExecutionStepType(StrEnum):
    """Allowed operation types in an execution plan."""

    INSPECT = "inspect"
    GENERATE = "generate"
    EXECUTE = "execute"
    TEST = "test"


class ExecutionStepResult(BaseModel):
    """Outcome of one execution-plan step."""

    step_id: str = Field(min_length=1, max_length=64)
    step_type: ExecutionStepType | None = None
    status: ExecutionStepStatus = ExecutionStepStatus.PENDING
    output: str | None = None
    error_message: str | None = None
    failure_kind: FailureKind | None = None
    runtime_report: RuntimeReport | None = None


class AttemptRecord(BaseModel):
    """Record of one code-generation and execution attempt."""

    attempt_number: int = Field(gt=0)
    generated_code: str | None = None
    generated_tests: str | None = None
    solution_target_files: tuple[str, ...] = ()
    sandbox_result: SandboxResult | None = None
    evaluation: EvaluationReport | None = None
    evaluation_status: EvaluationStatus | None = None
    test_report: "TestSuiteReport | None" = None
    step_results: tuple[ExecutionStepResult, ...] = ()
    failure_kind: FailureKind | None = None
    failure_message: str | None = None


class RunResult(BaseModel):
    """Final outcome of a coding-agent run."""

    task_spec: TaskSpec
    status: RunStatus
    attempts: tuple[AttemptRecord, ...] = ()
    final_code: str | None = None
    error_message: str | None = None


class TestFailure(BaseModel):
    __test__ = False
    test: str
    message: str


class TestSuiteReport(BaseModel):
    """Structured test suite execution report."""

    __test__ = False
    passed: bool
    total_tests: int = Field(ge=0)
    passed_tests: int = Field(ge=0)
    failed_tests: int = Field(ge=0)
    failures: tuple[TestFailure, ...] = ()


class ExecutionReport(BaseModel):
    """Overall outcome of executing one execution plan."""

    plan_summary: str = Field(min_length=1, max_length=500)
    status: RunStatus
    step_results: tuple[ExecutionStepResult, ...] = ()

    evaluation_status: EvaluationStatus = EvaluationStatus.NOT_PERFORMED
    evaluation_report: EvaluationReport | None = None
    error_message: str | None = None

    # Attempt-level execution information
    generated_code: str | None = None
    generated_tests: str | None = None
    solution_target_files: tuple[str, ...] = ()
    sandbox_result: SandboxResult | None = None
    test_report: TestSuiteReport | None = None
    failure_kind: FailureKind | None = None
    execution_duration_s: float = Field(default=0.0, ge=0)


class TestExecutionResult(BaseModel):
    """Outcome of running the trusted test runner inside the sandbox."""

    __test__ = False
    sandbox_result: SandboxResult
    generated_tests: str | None = None
    raw_report: str | None = None
    expected_tests: tuple[str, ...] = ()
    expected_token: str | None = None
    duplicate_reports: bool = False
    report_error: str | None = None


class ExecutionStep(BaseModel):
    """Represent one operation in an execution plan."""

    step_id: str = Field(min_length=1, max_length=64)
    step_type: ExecutionStepType
    description: str = Field(min_length=1, max_length=1000)
    target_files: tuple[str, ...] = Field(default=(), max_length=50)
    depends_on: tuple[str, ...] = Field(default=(), max_length=20)

    @field_validator("step_id", "description")
    @classmethod
    def validate_non_empty_strings(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Value cannot be empty")

        return value

    @field_validator("target_files", "depends_on")
    @classmethod
    def validate_string_tuples(
        cls,
        values: tuple[str, ...],
    ) -> tuple[str, ...]:
        normalized = tuple(value.strip() for value in values)

        if any(not value for value in normalized):
            raise ValueError("Values cannot contain empty strings")

        if len(normalized) != len(set(normalized)):
            raise ValueError("Duplicate values are not allowed")

        return normalized


class ExecutionPlan(BaseModel):
    """Structured execution plan proposed by the planning component."""

    plan_summary: str = Field(min_length=1, max_length=500)
    steps: tuple[ExecutionStep, ...] = Field(min_length=1, max_length=20)

    @field_validator("plan_summary")
    @classmethod
    def validate_plan_summary(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Plan summary cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_dependencies(self) -> "ExecutionPlan":
        step_ids = [step.step_id for step in self.steps]

        if len(step_ids) != len(set(step_ids)):
            raise ValueError("Execution step IDs must be unique")

        step_id_set = set(step_ids)

        dependency_graph = {step.step_id: set(step.depends_on) for step in self.steps}

        for step in self.steps:
            for dependency in step.depends_on:
                if dependency not in step_id_set:
                    raise ValueError(f"Unknown dependency '{dependency}' in step '{step.step_id}'")

                if dependency == step.step_id:
                    raise ValueError(f"Step '{step.step_id}' cannot depend on itself")

        visited: set[str] = set()
        visiting: set[str] = set()

        def visit(step_id: str) -> None:
            if step_id in visiting:
                raise ValueError("Execution plan contains a dependency cycle")

            if step_id in visited:
                return

            visiting.add(step_id)

            for dependency in dependency_graph[step_id]:
                visit(dependency)

            visiting.remove(step_id)
            visited.add(step_id)

        for step_id in step_ids:
            visit(step_id)

        return self


class PlanningResult(BaseModel):
    """Contains the validated plan and approved sandbox configuration."""

    plan: ExecutionPlan
    sandbox_config: SandboxConfig
