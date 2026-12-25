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


def test_rejects_packages_when_package_installation_disallowed(
    policy: ResourcePolicy,
) -> None:
    config = SandboxConfig(packages=["tabulate"], network_enabled=False)

    with pytest.raises(ResourcePolicyError, match="Package installation is not permitted"):
        policy.validate(config)


def test_rejects_packages_when_network_disabled() -> None:
    policy = ResourcePolicy(
        allow_network=False,
        allow_package_installation=True,
    )
    config = SandboxConfig(packages=["tabulate"], network_enabled=False)

    with pytest.raises(ResourcePolicyError, match="requires explicit network permission"):
        policy.validate(config)


def test_rejects_packages_exceeding_max_package_count() -> None:
    policy = ResourcePolicy(
        allow_network=True,
        allow_package_installation=True,
        max_package_count=2,
    )
    config = SandboxConfig(
        packages=["pkg1", "pkg2", "pkg3"],
        network_enabled=True,
    )

    with pytest.raises(ResourcePolicyError, match="maximum allowed package count"):
        policy.validate(config)


def test_rejects_unallowed_package_names_and_flags() -> None:
    policy = ResourcePolicy(
        allow_network=True,
        allow_package_installation=True,
        allowed_packages=("tabulate", "pydantic"),
    )

    with pytest.raises(ResourcePolicyError, match="allowed packages"):
        policy.validate(SandboxConfig(packages=["requests"], network_enabled=True))

    with pytest.raises(ResourcePolicyError, match="Unsafe package specification"):
        policy.validate(
            SandboxConfig(
                packages=["--index-url=https://evil.example/simple"],
                network_enabled=True,
            )
        )


def test_accepts_allowed_packages_when_explicitly_permitted() -> None:
    policy = ResourcePolicy(
        allow_network=True,
        allow_package_installation=True,
        allowed_packages=("tabulate",),
    )
    config = SandboxConfig(packages=["Tabulate==0.9.0"], network_enabled=True)

    assert policy.validate(config) == config


def test_rejects_excessive_output_and_artifact_limits(policy: ResourcePolicy) -> None:
    with pytest.raises(ResourcePolicyError, match="output limit"):
        policy.validate(SandboxConfig(max_output_chars=500_000))

    with pytest.raises(ResourcePolicyError, match="artifact count"):
        policy.validate(SandboxConfig(max_artifact_count=500))

    with pytest.raises(ResourcePolicyError, match="artifact size"):
        policy.validate(SandboxConfig(max_artifact_bytes=50_000_000))


def test_enforces_attempt_and_cumulative_time_limits() -> None:
    policy = ResourcePolicy(max_attempts=3, max_cumulative_execution_s=90.0)

    policy.validate_attempt(1)
    policy.validate_attempt(3)
    with pytest.raises(ResourcePolicyError, match="maximum allowed attempts"):
        policy.validate_attempt(4)

    policy.validate_cumulative_time(45.0, next_timeout_s=30)

    with pytest.raises(ResourcePolicyError, match="Projected cumulative execution time"):
        policy.validate_cumulative_time(95.0)

    with pytest.raises(ResourcePolicyError, match="Projected cumulative execution time"):
        policy.validate_cumulative_time(90.0, next_timeout_s=10)
