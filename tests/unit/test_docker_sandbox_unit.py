from pathlib import Path
from unittest.mock import MagicMock, patch

import docker
import pytest

from codeagent.domain.model import SandboxConfig
from codeagent.sandbox.docker_sandbox import DockerSandbox


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_passes_memory_limit_to_docker(mock_from_env: MagicMock, tmp_path: Path) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    # Simulate a container that finishes successfully.
    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.logs.return_value = b"Memory test"

    sandbox = DockerSandbox()

    sandbox.run(
        code='print("Memory test")',
        workdir=tmp_path,
        config=SandboxConfig(memory_limit_mb=256),
    )

    docker_args = mock_client.containers.run.call_args.kwargs

    assert docker_args["mem_limit"] == "256m"


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_passes_cpu_limit_to_docker(mock_from_env: MagicMock, tmp_path: Path) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.logs.return_value = b"CPU test"

    sandbox = DockerSandbox()

    sandbox.run(
        code='print("CPU test")',
        workdir=tmp_path,
        config=SandboxConfig(cpu_limit=0.5),
    )

    docker_args = mock_client.containers.run.call_args.kwargs

    assert docker_args["nano_cpus"] == 500_000_000


# Network isolation tests


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_disables_network_by_default(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.logs.return_value = b"Network disabled"

    sandbox = DockerSandbox()

    sandbox.run(
        code='print("Network disabled")',
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    docker_args = mock_client.containers.run.call_args.kwargs

    assert docker_args["network_mode"] == "none"


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_enables_network_when_configured(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.logs.return_value = b"Network enabled"

    sandbox = DockerSandbox()

    sandbox.run(
        code='print("Network enabled")',
        workdir=tmp_path,
        config=SandboxConfig(network_enabled=True),
    )

    docker_args = mock_client.containers.run.call_args.kwargs

    assert docker_args["network_mode"] == "bridge"


# Output Handling Testing


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_captures_stdout_and_stderr(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.attrs = {"State": {"OOMKilled": False}}

    def mock_logs(stdout: bool, stderr: bool) -> bytes:
        if stdout:
            return b"Hello from stdout"
        if stderr:
            return b"Warning from stderr"
        return b""

    mock_container.logs.side_effect = mock_logs

    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print('Hello from stdout')",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.stdout == "Hello from stdout"
    assert result.stderr == "Warning from stderr"


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_truncates_large_output(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}

    large_output = b"A" * 150_000
    mock_container.logs.side_effect = [
        large_output,
        b"",
    ]

    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print('A' * 150000)",
        workdir=tmp_path,
        config=SandboxConfig(),
    )
    assert len(result.stdout) == 100_000


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_returns_correct_exit_code(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()

    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 1}
    mock_container.logs.return_value = b""

    sandbox = DockerSandbox()

    result = sandbox.run(
        code="raise RuntimeError('Test failure')",
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 1


# Docker Failure Handling


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_handles_missing_image(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_client.containers.run.side_effect = docker.errors.ImageNotFound("Image not found")

    sandbox = DockerSandbox(image="nonexistent-image:latest")

    result = sandbox.run(
        code='print("Hello")',
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 1
    assert "Docker image not found" in result.stderr


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_handles_docker_unavailable(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_from_env.side_effect = docker.errors.DockerException("Docker Engine unavailable")

    with pytest.raises(docker.errors.DockerException):
        DockerSandbox()


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_rejects_packages_without_network_enabled(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("hello")',
        workdir=tmp_path,
        config=SandboxConfig(packages=["tabulate"], network_enabled=False),
    )

    assert result.exit_code == 1
    assert "network_enabled=True" in result.stderr
    mock_client.containers.run.assert_not_called()


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_rejects_unsafe_package_specifier(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("hello")',
        workdir=tmp_path,
        config=SandboxConfig(
            packages=["--index-url=https://evil.example/simple"],
            network_enabled=True,
        ),
    )

    assert result.exit_code == 1
    assert "Unsafe package specification" in result.stderr
    mock_client.containers.run.assert_not_called()


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_uses_explicit_network_mode_with_packages(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()
    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.attrs = {"State": {"OOMKilled": False}}
    mock_container.logs.return_value = b""

    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("ok")',
        workdir=tmp_path,
        config=SandboxConfig(packages=["tabulate"], network_enabled=True),
    )

    assert result.exit_code == 0
    docker_args = mock_client.containers.run.call_args.kwargs
    assert docker_args["network_mode"] == "bridge"
    assert "--" in docker_args["command"][2]


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_rejects_git_repo_root_workdir(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    (tmp_path / ".git").mkdir()
    mock_client = mock_from_env.return_value
    sandbox = DockerSandbox()

    result = sandbox.run(
        code='print("hello")',
        workdir=tmp_path,
        config=SandboxConfig(),
    )

    assert result.exit_code == 1
    assert ".git" in result.stderr
    mock_client.containers.run.assert_not_called()


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_enforces_artifact_limits(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()
    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.attrs = {"State": {"OOMKilled": False}}
    mock_container.logs.return_value = b""

    (tmp_path / "a.txt").write_text("1234", encoding="utf-8")
    (tmp_path / "b.txt").write_text("5678", encoding="utf-8")

    sandbox = DockerSandbox()
    result = sandbox.run(
        code='print("ok")',
        workdir=tmp_path,
        config=SandboxConfig(max_artifact_count=1),
    )

    assert result.exit_code == 1
    assert "artifact count" in result.stderr.lower()
    assert result.artifacts == {}


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_applies_hardening_options_and_readonly_mount(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    mock_container = MagicMock()
    mock_client.containers.run.return_value = mock_container
    mock_container.status = "exited"
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.attrs = {"State": {"OOMKilled": False}}
    mock_container.logs.return_value = b""

    sandbox = DockerSandbox()
    result = sandbox.run(
        code="import solution\nprint(solution.VAL)",
        workdir=tmp_path,
        config=SandboxConfig(),
        read_only_files={"solution.py": "VAL = 42\n"},
    )

    assert result.exit_code == 0
    docker_args = mock_client.containers.run.call_args.kwargs
    assert docker_args["user"] == "10001:10001"
    assert docker_args["ipc_mode"] == "none"
    assert docker_args["init"] is True
    assert docker_args["read_only"] is True
    assert docker_args["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in docker_args["security_opt"]
    assert docker_args["tmpfs"] == {"/tmp": "rw,noexec,nosuid,nodev,size=64m"}

    ro_mounts = [
        mount for mount in docker_args["volumes"].values() if mount["bind"] == "/sandbox_ro"
    ]
    assert len(ro_mounts) == 1
    assert ro_mounts[0]["mode"] == "ro"
    assert "/sandbox_ro/main.py" in docker_args["command"][2]


@patch("codeagent.sandbox.docker_sandbox.docker.from_env")
def test_sandbox_rejects_unsafe_readonly_file_paths(
    mock_from_env: MagicMock,
    tmp_path: Path,
) -> None:
    mock_client = mock_from_env.return_value
    sandbox = DockerSandbox()

    result = sandbox.run(
        code="print('ok')",
        workdir=tmp_path,
        config=SandboxConfig(),
        read_only_files={"../escape.py": "x = 1"},
    )

    assert result.exit_code == 1
    mock_client.containers.run.assert_not_called()
