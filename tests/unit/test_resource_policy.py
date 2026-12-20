
import pytest

from codeagent.application.execution.resource_policy import (
    ResourcePolicy,
    ResourcePolicyError,
)
from codeagent.domain.model import SandboxConfig


@pytest.fixture
def policy() -> ResourcePolicy:
    return ResourcePolicy(
        max_timeout_s=60,
        max_memory_limit_mb=1024,
        max_cpu_limit=2.0,
        allow_network=False,
    )


def test_accepts_valid_configuration(policy: ResourcePolicy) -> None:
    config = SandboxConfig(
        timeout_s=30,
        memory_limit_mb=512,
        cpu_limit=1.0,
        network_enabled=False,
    )

    result = policy.validate(config)

    assert result == config


def test_accepts_configuration_at_resource_limits(
    policy: ResourcePolicy,
) -> None:
    config = SandboxConfig(
        timeout_s=60,
        memory_limit_mb=1024,
        cpu_limit=2.0,
        network_enabled=False,
    )

    result = policy.validate(config)

    assert result == config


def test_rejects_excessive_timeout(policy: ResourcePolicy) -> None:
    config = SandboxConfig(timeout_s=120)

    with pytest.raises(ResourcePolicyError, match="timeout"):
        policy.validate(config)


def test_rejects_excessive_memory(policy: ResourcePolicy) -> None:
    config = SandboxConfig(memory_limit_mb=2048)

    with pytest.raises(ResourcePolicyError, match="memory"):
        policy.validate(config)


def test_rejects_excessive_cpu(policy: ResourcePolicy) -> None:
    config = SandboxConfig(cpu_limit=4.0)

    with pytest.raises(ResourcePolicyError, match="CPU"):
        policy.validate(config)


def test_rejects_network_access_when_disabled(
    policy: ResourcePolicy,
) -> None:
    config = SandboxConfig(network_enabled=True)

    with pytest.raises(ResourcePolicyError, match="Network access"):
        policy.validate(config)


def test_accepts_network_access_when_explicitly_allowed() -> None:
    policy = ResourcePolicy(allow_network=True)
    config = SandboxConfig(network_enabled=True)

    result = policy.validate(config)

    assert result == config


def test_policy_does_not_modify_configuration(
    policy: ResourcePolicy,
) -> None:
    config = SandboxConfig(
        timeout_s=30,
        memory_limit_mb=512,
        cpu_limit=1.0,
        network_enabled=False,
    )

    result = policy.validate(config)

    assert result is config
    assert config.timeout_s == 30
    assert config.memory_limit_mb == 512
    assert config.cpu_limit == 1.0
    assert config.network_enabled is False