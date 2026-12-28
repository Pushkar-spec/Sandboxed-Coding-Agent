from unittest.mock import Mock

import pytest

from codeagent import bootstrap
from codeagent.application.repository_file_applier import RepositoryFileApplier
from codeagent.config import Settings


def test_create_shared_infrastructure(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_llm = Mock()
    fake_sandbox = Mock()
    fake_testing_llm = Mock()

    llm_factory = Mock(return_value=fake_llm)
    sandbox_factory = Mock(return_value=fake_sandbox)
    testing_llm_factory = Mock(return_value=fake_testing_llm)

    monkeypatch.setattr(bootstrap, "create_llm", llm_factory)
    monkeypatch.setattr(bootstrap, "create_testing_llm", testing_llm_factory)
    monkeypatch.setattr(bootstrap, "DockerSandbox", sandbox_factory)

    settings = Settings(_env_file=None)

    infrastructure = bootstrap.create_shared_infrastructure(settings)

    assert infrastructure.llm is fake_llm
    assert infrastructure.sandbox is fake_sandbox
    assert infrastructure.testing_llm is not infrastructure.llm

    assert infrastructure.workspace_manager.sensitive_file_filter is (
        infrastructure.sensitive_file_filter
    )

    llm_factory.assert_called_once_with(settings)
    sandbox_factory.assert_called_once_with()

    assert infrastructure.testing_llm is testing_llm_factory.return_value
    testing_llm_factory.assert_called_once_with(settings)


def test_shared_infrastructure_creates_policy_and_monitor() -> None:
    settings = Settings(_env_file=None)

    infrastructure = bootstrap.create_shared_infrastructure(settings)

    assert infrastructure.resource_policy.max_attempts == 4
    assert infrastructure.runtime_monitor is not None
    assert infrastructure.workspace_manager is not None


def test_create_repository_discovery_uses_shared_dependencies() -> None:
    settings = Settings(_env_file=None)
    infrastructure = bootstrap.create_shared_infrastructure(settings)

    discovery = bootstrap.create_repository_discovery(
        settings=settings,
        infrastructure=infrastructure,
    )

    assert discovery.sensitive_file_filter is infrastructure.sensitive_file_filter

    assert discovery.limits.max_scanned_files == settings.discovery_max_scanned_files
    assert discovery.limits.max_file_size_bytes == (settings.discovery_max_file_size_bytes)
    assert discovery.limits.max_selected_files == (settings.discovery_max_selected_files)


def test_create_test_execution_pipeline_uses_shared_dependencies() -> None:
    settings = Settings(_env_file=None)
    infrastructure = bootstrap.create_shared_infrastructure(settings)

    pipeline = bootstrap.create_test_execution_pipeline(infrastructure)

    assert pipeline.test_generator.llm is infrastructure.testing_llm

    assert isinstance(
        pipeline.test_harness_validator,
        bootstrap.TestHarnessValidator,
    )

    assert pipeline.test_suite_runner.sandbox is infrastructure.sandbox

    assert pipeline.test_suite_runner.workspace_manager is infrastructure.workspace_manager

    assert pipeline.test_suite_runner.resource_policy is infrastructure.resource_policy


def test_create_execution_controller_uses_shared_dependencies() -> None:
    settings = Settings(_env_file=None)
    infrastructure = bootstrap.create_shared_infrastructure(settings)

    controller = bootstrap.create_execution_controller(
        settings=settings,
        infrastructure=infrastructure,
    )

    assert controller.code_generator.llm is infrastructure.llm
    assert controller.sandbox is infrastructure.sandbox
    assert controller.runtime_monitor is infrastructure.runtime_monitor

    assert controller.test_execution_pipeline.test_generator.llm is (infrastructure.testing_llm)

    assert controller.test_execution_pipeline.test_suite_runner.sandbox is (infrastructure.sandbox)

    assert controller.resource_policy is infrastructure.resource_policy
    assert controller.workspace_manager is infrastructure.workspace_manager

    assert controller.sensitive_file_filter is infrastructure.sensitive_file_filter

    assert controller.content_reader.max_file_size_bytes == (settings.discovery_max_file_size_bytes)


def test_create_planning_pipeline_uses_shared_dependencies() -> None:
    settings = Settings(_env_file=None)
    infrastructure = bootstrap.create_shared_infrastructure(settings)

    pipeline = bootstrap.create_planning_pipeline(infrastructure)

    assert pipeline.execution_planner.llm is infrastructure.llm

    assert pipeline.plan_validator.sensitive_file_filter is infrastructure.sensitive_file_filter

    assert pipeline.resource_policy is infrastructure.resource_policy


def test_create_coding_agent_wires_all_dependencies() -> None:
    settings = Settings(_env_file=None)

    agent = bootstrap.create_coding_agent(settings)

    assert agent.task_analyzer.llm is agent.execution_controller.code_generator.llm

    assert agent.task_analyzer.llm is agent.planning_pipeline.execution_planner.llm

    assert (
        agent.task_analyzer.llm
        is not agent.execution_controller.test_execution_pipeline.test_generator.llm
    )

    assert agent.resource_policy is agent.planning_pipeline.resource_policy

    assert agent.resource_policy is agent.execution_controller.resource_policy

    assert agent.repository_discovery is not None
    assert agent.execution_controller is not None
    assert agent.retry_feedback_builder is not None
    assert isinstance(agent.file_applier, RepositoryFileApplier)
    assert (
        agent.file_applier.sensitive_file_filter is agent.execution_controller.sensitive_file_filter
    )
    assert isinstance(agent.file_applier, RepositoryFileApplier)
    assert (
        agent.file_applier.sensitive_file_filter is agent.execution_controller.sensitive_file_filter
    )
