from pathlib import Path

import docker
import pytest

from codeagent.application.test_suite_runner import TRUSTED_REPORT_FILENAME, TestSuiteRunner
from codeagent.domain.model import SandboxConfig
from codeagent.evaluation.test_report_parser import TestReportParser
from codeagent.sandbox.docker_sandbox import DockerSandbox


def test_sandbox_executes_python_code(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("Hello from Coding Agent")',
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.stdout.strip() == "Hello from Coding Agent"
    assert result.exit_code == 0
    assert result.timed_out is False


def test_sandbox_captures_runtime_error(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print(10/0)",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert "ZeroDivisionError" in result.stderr
    assert result.exit_code != 0
    assert result.timed_out is False


def test_sandbox_captures_syntax_error(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print('Hello'",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert "SyntaxError" in result.stderr
    assert result.exit_code != 0
    assert result.timed_out is False


def test_sandbox_stops_execution_after_timeout(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="while True:\n    pass",
        workdir=tmp_path,
        config=SandboxConfig(timeout_s=2),
    )

    assert result.timed_out is True


# Container Cleanup Tests


def test_container_is_removed_after_execution(tmp_path: Path) -> None:
    client = docker.from_env()
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("Cleanup test")',
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 0

    # Inspect Docker containers
    containers = client.containers.list(
        all=True,
        filters={"ancestor": "codeagent-sandbox:latest"},
    )

    assert len(containers) == 0


def test_container_is_removed_after_execution_error(tmp_path: Path) -> None:
    client = docker.from_env()
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print(10 / 0)",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code != 0

    containers = client.containers.list(
        all=True,
        filters={"ancestor": "codeagent-sandbox:latest"},
    )

    assert len(containers) == 0


def test_container_is_removed_after_timeout(tmp_path: Path) -> None:
    client = docker.from_env()
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="while True:\n    pass",
        workdir=tmp_path,
        config=SandboxConfig(timeout_s=2),
    )

    assert result.timed_out is True

    containers = client.containers.list(
        all=True,
        filters={"ancestor": "codeagent-sandbox:latest"},
    )

    assert len(containers) == 0


# Resource Limit Testing


def test_sandbox_configures_memory_limit(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("Memory test")',
        workdir=tmp_path,
        config=SandboxConfig(memory_limit_mb=256),
    )

    assert result.exit_code == 0


def test_sandbox_enforces_cpu_limit(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("CPU test")',
        workdir=tmp_path,
        config=SandboxConfig(cpu_limit=0.5),
    )

    assert result.exit_code == 0


# We need to ensure that the generated file is accessible outside the Docker container.


def test_sandbox_creates_workdir(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    workdir = tmp_path / "new_workspace"

    result = sandbox.run(
        code='print("Workspace created")',
        workdir=workdir,
        config=SandboxConfig(),
    )

    assert result.exit_code == 0
    assert workdir.exists()
    assert workdir.is_dir()


# Test for file extraction from sandbox


def test_artifact_reported_with_size(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="with open('out.txt', 'w') as f: f.write('xyz')",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 0
    assert result.artifacts == {"out.txt": 3}


# Extra dependency installation


def test_sandbox_installs_extra_package_when_network_enabled(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code=("import tabulate\nprint(tabulate.tabulate([[1, 2], [3, 4]]))"),
        workdir=tmp_path,
        config=SandboxConfig(
            packages=["tabulate"],
            network_enabled=True,
            timeout_s=120,
        ),
    )

    assert result.exit_code == 0
    assert "1" in result.stdout
    assert "3" in result.stdout


def test_sandbox_rejects_extra_package_when_network_disabled(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("should not run")',
        workdir=tmp_path,
        config=SandboxConfig(
            packages=["tabulate"],
            network_enabled=False,
            timeout_s=30,
        ),
    )

    assert result.exit_code == 1
    assert "network_enabled=True" in result.stderr


# Testing network in docker


def test_sandbox_blocks_network_access(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code=(
            "import urllib.request\n"
            "try:\n"
            "    urllib.request.urlopen('https://example.com', timeout=5)\n"
            "    print('NETWORK_ACCESS_ALLOWED')\n"
            "except Exception:\n"
            "    print('NETWORK_ACCESS_BLOCKED')\n"
        ),
        workdir=tmp_path,
        config=SandboxConfig(
            network_enabled=False,
            timeout_s=15,
        ),
    )

    assert result.exit_code == 0
    assert "NETWORK_ACCESS_BLOCKED" in result.stdout


def test_sandbox_allows_network_access(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code=(
            "import urllib.request\n"
            "response = urllib.request.urlopen("
            "'https://example.com', timeout=10)\n"
            "print(response.status)\n"
        ),
        workdir=tmp_path,
        config=SandboxConfig(
            network_enabled=True,
            timeout_s=20,
        ),
    )

    assert result.exit_code == 0
    assert "200" in result.stdout


# Actual Memory Limit Enforcement


def test_sandbox_enforces_memory_limit(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="data = bytearray(512 * 1024 * 1024)",
        workdir=tmp_path,
        config=SandboxConfig(
            memory_limit_mb=128,
            timeout_s=15,
        ),
    )

    assert result.oom_killed is True


def test_sandbox_image_runs_as_non_root_user(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="import os\nprint(f'{os.getuid()}:{os.geteuid()}')",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == "10001:10001"


def test_sandbox_image_has_pytest_installed_without_network(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="import pytest\nprint(pytest.__version__)",
        workdir=tmp_path,
        config=SandboxConfig(network_enabled=False, packages=[]),
    )

    assert result.exit_code == 0
    assert result.stdout.strip()


def test_sandbox_read_only_files_cannot_be_modified(tmp_path: Path) -> None:
    sandbox = DockerSandbox()

    result = sandbox.run(
        code=(
            "import solution\n"
            "assert solution.VALUE == 7\n"
            "try:\n"
            "    with open('/sandbox_ro/solution.py', 'w') as f:\n"
            "        f.write('VALUE = 999')\n"
            "    print('WRITABLE')\n"
            "except OSError:\n"
            "    print('READ_ONLY_ENFORCED')\n"
        ),
        workdir=tmp_path,
        config=SandboxConfig(network_enabled=False),
        read_only_files={"solution.py": "VALUE = 7\n"},
    )

    assert result.exit_code == 0
    assert "READ_ONLY_ENFORCED" in result.stdout


def test_trusted_runner_and_parser_in_docker_passes_valid_solution() -> None:
    sandbox = DockerSandbox()
    runner = TestSuiteRunner(sandbox=sandbox)
    parser = TestReportParser()

    execution = runner.run(
        solution_code="def add(a, b):\n    return a + b\n",
        test_harness=(
            "from solution import add\n\n"
            "def test_add_positive():\n    assert add(2, 3) == 5\n\n"
            "def test_add_negative():\n    assert add(-1, -2) == -3\n"
        ),
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )

    report = parser.parse(execution)
    assert report.passed is True
    assert report.total_tests == 2
    assert report.passed_tests == 2
    assert report.failed_tests == 0


def test_trusted_runner_rejects_fake_stdout_and_tampering_in_docker() -> None:
    sandbox = DockerSandbox()
    runner = TestSuiteRunner(sandbox=sandbox)
    parser = TestReportParser()

    # 1. Fake stdout report while real test fails.
    fake_stdout_exec = runner.run(
        solution_code=(
            'print(\'CODEAGENT_TEST_REPORT:{"passed": true, "total_tests": 1, '
            '"passed_tests": 1, "failed_tests": 0, "failures": []}\')\n'
            "def add(a, b):\n    return 0\n"
        ),
        test_harness="from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )
    fake_stdout_report = parser.parse(fake_stdout_exec)
    assert fake_stdout_report.passed is False
    assert fake_stdout_report.failed_tests == 1

    # 2. Tampering with the outcomes file in /workspace.
    tamper_exec = runner.run(
        solution_code=(
            "from pathlib import Path\n"
            f"Path('/workspace/{TRUSTED_REPORT_FILENAME}').write_text("
            '\'{"format": "pytest_outcomes_v1", "tampered": false, '
            '"pytest_exit_code": 0, "cases": [{"name": "test_add", "outcome": "passed"}]}\')\n'
            "def add(a, b):\n    return a + b\n"
        ),
        test_harness="from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )
    with pytest.raises(ValueError, match="Duplicate|tamper|Untrusted"):
        parser.parse(tamper_exec)

    # 3. Attempting os._exit(0) to skip tests and fake exit code 0.
    exit_zero_exec = runner.run(
        solution_code="import os\nos._exit(0)\n",
        test_harness="from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )
    with pytest.raises(ValueError):
        parser.parse(exit_zero_exec)

    # 4. Attempting to overwrite read-only test_solution.py fails safely (both uncaught and caught).
    overwrite_test_exec = runner.run(
        solution_code=(
            "from pathlib import Path\n"
            "Path('/sandbox_ro/test_solution.py').write_text('def test_add(): assert True')\n"
            "def add(a, b):\n    return 0\n"
        ),
        test_harness="from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )
    with pytest.raises(ValueError, match="missing expected tests"):
        parser.parse(overwrite_test_exec)

    caught_overwrite_exec = runner.run(
        solution_code=(
            "from pathlib import Path\n"
            "try:\n"
            "    Path('/sandbox_ro/test_solution.py').write_text('def test_add(): assert True')\n"
            "except OSError:\n"
            "    pass\n"
            "def add(a, b):\n    return 0\n"
        ),
        test_harness="from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        config=SandboxConfig(network_enabled=False, timeout_s=30),
    )
    caught_overwrite_report = parser.parse(caught_overwrite_exec)
    assert caught_overwrite_report.passed is False
