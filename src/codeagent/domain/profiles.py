from dataclasses import dataclass

from codeagent.domain.model import Complexity, SandboxConfig, TaskAnalysis, TaskSpec


@dataclass(frozen=True)
class Profile:
    max_attempts: int
    timeout_s: int
    memory_limit_mb: int
    cpu_limit: float


"""
frozen=True simply means:Once you create a profile, you cannot change its values.
"""

PROFILES: dict[Complexity, Profile] = {
    Complexity.SIMPLE: Profile(
        max_attempts=3,
        timeout_s=15,
        memory_limit_mb=256,
        cpu_limit=0.5,
    ),
    Complexity.STANDARD: Profile(
        max_attempts=4,
        timeout_s=60,
        memory_limit_mb=512,
        cpu_limit=1.0,
    ),
    Complexity.COMPLEX: Profile(
        max_attempts=6,
        timeout_s=180,
        memory_limit_mb=1024,
        cpu_limit=2.0,
    ),
}


def default_spec(task: str) -> TaskSpec:  # for fallback -> if analyzer fails.
    """Return a standard fallback specification when task analysis is unavailable."""

    return TaskSpec(
        task=task,
        complexity=Complexity.STANDARD,
        original_task=task,
    )


def task_spec_from_analysis(
    analysis: TaskAnalysis,
    *,
    original_task: str | None = None,
) -> TaskSpec:
    """Convert validated task analysis into an application-controlled TaskSpec."""

    return TaskSpec(
        task=analysis.normalized_task,
        complexity=analysis.complexity,
        acceptance_criteria=analysis.acceptance_criteria,
        assumptions=analysis.assumptions,
        expected_artifacts=analysis.expected_artifacts,
        unresolved_ambiguities=analysis.unresolved_ambiguities,
        original_task=original_task,
    )


def sandbox_config_for_complexity(complexity: Complexity) -> SandboxConfig:
    """Derive a least-privilege SandboxConfig from a complexity profile."""

    profile = PROFILES[complexity]
    return SandboxConfig(
        timeout_s=profile.timeout_s,
        memory_limit_mb=profile.memory_limit_mb,
        cpu_limit=profile.cpu_limit,
        network_enabled=False,
        packages=[],
    )


def sandbox_config_for_task(task_spec: TaskSpec) -> SandboxConfig:
    """Derive the initial SandboxConfig for a validated TaskSpec."""

    return sandbox_config_for_complexity(task_spec.complexity)
