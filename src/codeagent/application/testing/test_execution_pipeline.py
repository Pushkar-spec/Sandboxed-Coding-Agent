from codeagent.application.test_suite_runner import TestSuiteRunner
from codeagent.application.testing.test_generator import TestGenerator
from codeagent.application.testing.test_harness_validator import (
    TestHarnessValidator,
)
from codeagent.domain.model import SandboxConfig, TaskSpec, TestExecutionResult


class TestExecutionPipeline:
    """Coordinate test generation, validation and sandbox execution."""

    __test__ = False

    def __init__(
        self,
        test_generator: TestGenerator,
        test_harness_validator: TestHarnessValidator,
        test_suite_runner: TestSuiteRunner,
    ) -> None:
        self.test_generator = test_generator
        self.test_harness_validator = test_harness_validator
        self.test_suite_runner = test_suite_runner
        self.last_generated_tests: str | None = None

    def run(
        self,
        task_spec: TaskSpec,
        solution_code: str,
        config: SandboxConfig,
    ) -> TestExecutionResult:
        """Generate, validate and execute tests for a solution."""

        self.last_generated_tests = None
        test_harness = self.test_generator.generate(
            task_spec=task_spec,
            solution_code=solution_code,
        )
        self.last_generated_tests = test_harness

        self.test_harness_validator.validate(test_harness)

        return self.test_suite_runner.run(
            solution_code=solution_code,
            test_harness=test_harness,
            config=config,
        )
