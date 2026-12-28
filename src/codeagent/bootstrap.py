from dataclasses import dataclass

from codeagent.application.code_generator import CodeGenerator
from codeagent.application.coding_agent import CodingAgent
from codeagent.application.execution.execution_controller import (
    ExecutionController,
)
from codeagent.application.execution.execution_planner import (
    ExecutionPlanner,
)
from codeagent.application.execution.plan_validator import PlanValidator
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.retry_feedback_builder import (
    RetryFeedbackBuilder,
)
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.execution.workspace_manager import (
    ExecutionWorkspaceManager,
)
from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.application.repository_file_applier import RepositoryFileApplier
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.application.test_suite_runner import TestSuiteRunner
from codeagent.application.testing.test_execution_pipeline import (
    TestExecutionPipeline,
)
from codeagent.application.testing.test_generator import TestGenerator
from codeagent.application.testing.test_harness_validator import (
    TestHarnessValidator,
)
from codeagent.config import Settings
from codeagent.domain.ports import LLM
from codeagent.evaluation.evaluator import Evaluator
from codeagent.evaluation.test_report_parser import TestReportParser
from codeagent.llm.llm_factory import create_llm, create_testing_llm
from codeagent.sandbox.docker_sandbox import DockerSandbox


@dataclass(frozen=True)
class SharedInfrastructure:
    """Shared infrastructure dependencies used by the application."""

    llm: LLM
    testing_llm: LLM
    sandbox: DockerSandbox
    sensitive_file_filter: SensitiveFileFilter
    resource_policy: ResourcePolicy
    workspace_manager: ExecutionWorkspaceManager
    runtime_monitor: RuntimeMonitor


def create_shared_infrastructure(
    settings: Settings,
) -> SharedInfrastructure:
    """Construct shared infrastructure dependencies."""

    llm = create_llm(settings)
    testing_llm = create_testing_llm(settings)
    sandbox = DockerSandbox()

    sensitive_file_filter = SensitiveFileFilter()
    resource_policy = ResourcePolicy()

    workspace_manager = ExecutionWorkspaceManager(
        sensitive_file_filter=sensitive_file_filter,
    )

    runtime_monitor = RuntimeMonitor()

    return SharedInfrastructure(
        llm=llm,
        testing_llm=testing_llm,
        sandbox=sandbox,
        sensitive_file_filter=sensitive_file_filter,
        resource_policy=resource_policy,
        workspace_manager=workspace_manager,
        runtime_monitor=runtime_monitor,
    )


def create_repository_discovery(
    settings: Settings,
    infrastructure: SharedInfrastructure,
) -> RepositoryDiscovery:
    """Construct repository discovery using application configuration."""

    return RepositoryDiscovery(
        limits=settings.discovery_limits(),
        sensitive_file_filter=infrastructure.sensitive_file_filter,
    )


def create_test_execution_pipeline(
    infrastructure: SharedInfrastructure,
) -> TestExecutionPipeline:
    """Construct the test generation, validation and execution pipeline."""

    test_generator = TestGenerator(
        llm=infrastructure.testing_llm,
    )

    test_harness_validator = TestHarnessValidator()

    test_suite_runner = TestSuiteRunner(
        sandbox=infrastructure.sandbox,
        workspace_manager=infrastructure.workspace_manager,
        resource_policy=infrastructure.resource_policy,
    )

    return TestExecutionPipeline(
        test_generator=test_generator,
        test_harness_validator=test_harness_validator,
        test_suite_runner=test_suite_runner,
    )


def create_execution_controller(
    settings: Settings,
    infrastructure: SharedInfrastructure,
) -> ExecutionController:
    """Construct the execution controller and its dependencies."""

    test_execution_pipeline = create_test_execution_pipeline(infrastructure)

    code_generator = CodeGenerator(
        llm=infrastructure.llm,
    )

    content_reader = FileContentReader(
        max_file_size_bytes=settings.discovery_max_file_size_bytes,
        max_files_to_read=settings.discovery_max_selected_files,
        max_total_content_bytes=settings.discovery_max_total_content_bytes,
        limit_policy=settings.discovery_limit_policy,
    )

    test_report_parser = TestReportParser()
    evaluator = Evaluator()

    return ExecutionController(
        code_generator=code_generator,
        sandbox=infrastructure.sandbox,
        runtime_monitor=infrastructure.runtime_monitor,
        test_execution_pipeline=test_execution_pipeline,
        test_report_parser=test_report_parser,
        evaluator=evaluator,
        content_reader=content_reader,
        sensitive_file_filter=infrastructure.sensitive_file_filter,
        resource_policy=infrastructure.resource_policy,
        workspace_manager=infrastructure.workspace_manager,
    )


def create_planning_pipeline(
    infrastructure: SharedInfrastructure,
) -> PlanningPipeline:
    """Construct the planning pipeline."""

    execution_planner = ExecutionPlanner(
        llm=infrastructure.llm,
    )

    plan_validator = PlanValidator(
        sensitive_file_filter=infrastructure.sensitive_file_filter,
    )

    return PlanningPipeline(
        execution_planner=execution_planner,
        plan_validator=plan_validator,
        resource_policy=infrastructure.resource_policy,
    )


def create_coding_agent(settings: Settings) -> CodingAgent:
    """Construct the fully configured coding agent."""

    infrastructure = create_shared_infrastructure(settings)

    task_analyzer = TaskAnalyzer(
        llm=infrastructure.llm,
    )

    repository_discovery = create_repository_discovery(
        settings=settings,
        infrastructure=infrastructure,
    )

    planning_pipeline = create_planning_pipeline(
        infrastructure=infrastructure,
    )

    execution_controller = create_execution_controller(
        settings=settings,
        infrastructure=infrastructure,
    )

    retry_feedback_builder = RetryFeedbackBuilder()

    file_applier = RepositoryFileApplier(
        sensitive_file_filter=infrastructure.sensitive_file_filter,
    )

    return CodingAgent(
        task_analyzer=task_analyzer,
        repository_discovery=repository_discovery,
        planning_pipeline=planning_pipeline,
        execution_controller=execution_controller,
        retry_feedback_builder=retry_feedback_builder,
        resource_policy=infrastructure.resource_policy,
        file_applier=file_applier,
    )
