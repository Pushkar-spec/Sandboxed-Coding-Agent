# defines the data going into and coming out of a sandbox.

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class SandboxConfig(BaseModel):
    """Resource and permission settings for one sandbox execution."""

    timeout_s: int = Field(default=30, gt=0)  # maximum permitted execution time in seconds
    memory_limit_mb: int = Field(default=512, gt=0)  # memory limit for the container in MB
    cpu_limit: float = Field(default=1.0, gt=0)
    network_enabled: bool = False  # Whether network access is requested for this execution.
    # Additional packages requested for the execution environment.
    packages: list[str] = Field(default_factory=list)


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


class RunStatus(StrEnum):
    """Terminal status of an agent run."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EvaluationReport(BaseModel):
    """Result of evaluating generated code against task requirements."""

    passed: bool
    feedback: tuple[str, ...] = ()
    failed_criteria: tuple[str, ...] = ()


class AttemptRecord(BaseModel):
    """Record of one code-generation and execution attempt."""

    attempt_number: int = Field(gt=0)
    generated_code: str | None = None
    sandbox_result: SandboxResult | None = None
    evaluation: EvaluationReport | None = None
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
