from codeagent.domain.model import Complexity, TaskAnalysis, TaskSpec
from codeagent.domain.profiles import (
    PROFILES,
    default_spec,
    sandbox_config_for_complexity,
    sandbox_config_for_task,
    task_spec_from_analysis,
)


def test_all_complexity_profiles_have_configurations() -> None:
    assert len(PROFILES) == 3

    assert Complexity.SIMPLE in PROFILES
    assert Complexity.STANDARD in PROFILES
    assert Complexity.COMPLEX in PROFILES


def test_simple_complexity_resources() -> None:
    config = PROFILES[Complexity.SIMPLE]

    assert config.timeout_s == 15
    assert config.memory_limit_mb == 256
    assert config.cpu_limit == 0.5


def test_standard_complexity_resources() -> None:
    config = PROFILES[Complexity.STANDARD]

    assert config.timeout_s == 60
    assert config.memory_limit_mb == 512
    assert config.cpu_limit == 1.0


def test_complex_complexity_resources() -> None:
    config = PROFILES[Complexity.COMPLEX]

    assert config.timeout_s == 180
    assert config.memory_limit_mb == 1024
    assert config.cpu_limit == 2.0


def test_default_spec_uses_standard_profile() -> None:
    spec = default_spec("Write a palindrome checker")

    assert spec.task == "Write a palindrome checker"
    assert spec.complexity == Complexity.STANDARD


# def test_default_spec_disables_networking() -> None:
#     spec = default_spec("Write a palindrome checker")

#     assert spec.sandbox.network_enabled is False


def test_task_spec_from_simple_analysis() -> None:
    analysis = TaskAnalysis(
        normalized_task="Build a calculator.",
        complexity=Complexity.SIMPLE,
        acceptance_criteria=("Support addition",),
        assumptions=(),
        expected_artifacts=("calculator.py",),
        unresolved_ambiguities=(),
    )

    spec = task_spec_from_analysis(analysis)

    assert spec.task == "Build a calculator."
    assert spec.complexity == Complexity.SIMPLE
    assert spec.acceptance_criteria == ("Support addition",)


def test_sandbox_config_mapping_uses_complexity_profiles() -> None:
    simple_config = sandbox_config_for_complexity(Complexity.SIMPLE)
    assert simple_config.timeout_s == 15
    assert simple_config.memory_limit_mb == 256
    assert simple_config.cpu_limit == 0.5
    assert simple_config.network_enabled is False
    assert simple_config.packages == []

    complex_spec = TaskSpec(task="Build system", complexity=Complexity.COMPLEX)
    complex_config = sandbox_config_for_task(complex_spec)
    assert complex_config.timeout_s == 180
    assert complex_config.memory_limit_mb == 1024
    assert complex_config.cpu_limit == 2.0
    assert complex_config.network_enabled is False
