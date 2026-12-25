from dataclasses import dataclass

from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.execution.workspace_manager import (
    ExecutionWorkspaceManager,
)
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.config import Settings
from codeagent.domain.ports import LLM
from codeagent.llm.llm_factory import create_llm
from codeagent.sandbox.docker_sandbox import DockerSandbox


@dataclass(frozen=True)
class SharedInfrastructure:
    """Shared infrastructure dependencies used by the application."""

    llm: LLM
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
    sandbox = DockerSandbox()

    sensitive_file_filter = SensitiveFileFilter()
    resource_policy = ResourcePolicy()

    workspace_manager = ExecutionWorkspaceManager(
        sensitive_file_filter=sensitive_file_filter,
    )

    runtime_monitor = RuntimeMonitor()

    return SharedInfrastructure(
        llm=llm,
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
