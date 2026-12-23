# docker_sandbox.py will contain the concrete implementation of our Sandbox port.

import contextlib
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path

import docker
from docker.errors import DockerException, ImageNotFound
from docker.models.containers import Container

from codeagent.application.execution.resource_policy import validate_package_spec
from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.domain.model import SandboxConfig, SandboxResult


class ArtifactLimitError(ValueError):
    """Raised when sandbox artifacts exceed configured limits or escape the workspace."""


class DockerSandbox:  # it is the adapter for the port we created in port.py
    """Execute Python code inside a Docker container."""

    DEFAULT_USER = "10001:10001"

    def __init__(
        self,
        image: str = "codeagent-sandbox:latest",
        *,
        user: str | None = DEFAULT_USER,
        seccomp_profile: str | None = None,
        apparmor_profile: str | None = None,
    ) -> None:
        self.image = image
        self.user = user
        self.seccomp_profile = seccomp_profile
        self.apparmor_profile = apparmor_profile
        self.client = docker.from_env()
        # Think of self.client as the Python application's connection to Docker.
        #  Through it, we can create containers, retrieve their logs, stop them, and remove them.

    def _discover_artifacts(
        self,
        workdir: Path,
        code_file: Path | None,
        config: SandboxConfig,
    ) -> dict[str, int]:
        """Discover and bound files generated during sandbox execution."""
        artifacts: dict[str, int] = {}
        total_bytes = 0

        for path in sorted(workdir.rglob("*")):
            if path.is_symlink() or (code_file is not None and path == code_file):
                continue

            if not path.is_file():
                continue

            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(workdir):
                raise ArtifactLimitError(f"Artifact path escapes workspace: {path.name}")

            size = path.stat().st_size
            total_bytes += size

            if len(artifacts) >= config.max_artifact_count:
                raise ArtifactLimitError(
                    f"Generated artifact count exceeds limit ({config.max_artifact_count})."
                )

            if total_bytes > config.max_artifact_bytes:
                raise ArtifactLimitError(
                    f"Generated artifacts exceed size limit ({config.max_artifact_bytes} bytes)."
                )

            relative_path = path.relative_to(workdir).as_posix()
            artifacts[relative_path] = size

        return artifacts

    def run(
        self,
        code: str,
        workdir: Path,
        config: SandboxConfig,
        *,
        read_only_files: Mapping[str, str] | None = None,
    ) -> SandboxResult:
        start_time = time.monotonic()

        if workdir.exists() and workdir.is_symlink():
            return SandboxResult(
                stderr="Refusing to mount a symlinked workspace into the sandbox.",
                duration_s=time.monotonic() - start_time,
                exit_code=1,
            )

        workdir = workdir.resolve()
        if (workdir / ".git").exists():
            return SandboxResult(
                stderr=(
                    "Refusing to mount a repository root containing .git directly into the "
                    "sandbox; use an isolated execution workspace."
                ),
                duration_s=time.monotonic() - start_time,
                exit_code=1,
            )

        if config.packages and not config.network_enabled:
            return SandboxResult(
                stderr=(
                    "Package installation requires network_enabled=True; refusing to silently "
                    "enable network access."
                ),
                duration_s=time.monotonic() - start_time,
                exit_code=1,
            )

        for package in config.packages:
            try:
                validate_package_spec(package)
            except ValueError as exc:
                return SandboxResult(
                    stderr=str(exc),
                    duration_s=time.monotonic() - start_time,
                    exit_code=1,
                )

        normalized_ro_files: dict[str, str] = {}
        if read_only_files is not None:
            for raw_name, file_content in read_only_files.items():
                try:
                    normalized_name = normalize_safe_relative_path(raw_name)
                except ValueError as exc:
                    return SandboxResult(
                        stderr=str(exc),
                        duration_s=time.monotonic() - start_time,
                        exit_code=1,
                    )
                if normalized_name == "main.py":
                    return SandboxResult(
                        stderr="read_only_files cannot override entrypoint 'main.py'.",
                        duration_s=time.monotonic() - start_time,
                        exit_code=1,
                    )
                normalized_ro_files[normalized_name] = file_content

        workdir.mkdir(parents=True, exist_ok=True)

        ro_temp_dir: tempfile.TemporaryDirectory[str] | None = None
        volumes: dict[str, dict[str, str]] = {
            str(workdir): {
                "bind": "/workspace",
                "mode": "rw",
            }
        }

        if read_only_files is not None:
            ro_temp_dir = tempfile.TemporaryDirectory(prefix="codeagent-ro-")
            ro_root = Path(ro_temp_dir.name).resolve()
            (ro_root / "main.py").write_text(code, encoding="utf-8")
            for rel_name, file_content in normalized_ro_files.items():
                target_path = ro_root / rel_name
                target_path.parent.mkdir(parents=True, exist_ok=True)
                target_path.write_text(file_content, encoding="utf-8")
            volumes[str(ro_root)] = {
                "bind": "/sandbox_ro",
                "mode": "ro",
            }
            code_file: Path | None = None
            entrypoint = "/sandbox_ro/main.py"
            extra_sys_path = "/sandbox_ro"
        else:
            code_file = workdir / "main.py"
            code_file.write_text(code, encoding="utf-8")
            entrypoint = "/workspace/main.py"
            extra_sys_path = ""

        container: Container | None = None
        network_mode = "bridge" if config.network_enabled else "none"
        security_opt = ["no-new-privileges:true"]
        if self.seccomp_profile is not None:
            security_opt.append(f"seccomp={self.seccomp_profile}")
        if self.apparmor_profile is not None:
            security_opt.append(f"apparmor={self.apparmor_profile}")

        try:
            container = self.client.containers.run(
                image=self.image,
                command=[
                    "python",
                    "-c",
                    (
                        "import os, runpy, subprocess, sys; "
                        "packages = sys.argv[2:]; "
                        "extra_path = sys.argv[1]; "
                        "target = '/tmp/python-packages'; "
                        "os.makedirs(target, exist_ok=True); "
                        "subprocess.run("
                        "[sys.executable, '-m', 'pip', 'install', "
                        "'--disable-pip-version-check', '--no-cache-dir', "
                        "'--target', target, '--', *packages], "
                        "check=True"
                        ") if packages else None; "
                        "sys.path.insert(0, target); "
                        "sys.path.insert(0, extra_path) if extra_path else None; "
                        f"runpy.run_path({entrypoint!r}, run_name='__main__')"
                    ),
                    extra_sys_path,
                    *config.packages,
                ],
                working_dir="/workspace",
                volumes=volumes,
                detach=True,
                network_mode=network_mode,
                mem_limit=f"{config.memory_limit_mb}m",
                nano_cpus=int(config.cpu_limit * 1_000_000_000),
                pids_limit=64,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,nodev,size=64m"},
                security_opt=security_opt,
                cap_drop=["ALL"],
                ipc_mode="none",
                init=True,
                user=self.user,
            )

            try:
                deadline = time.monotonic() + config.timeout_s

                while True:
                    container.reload()

                    if container.status == "exited":
                        break
                    if time.monotonic() >= deadline:
                        container.kill()
                        container.wait()

                        return SandboxResult(
                            stderr=f"Execution timed out after {config.timeout_s} seconds.",
                            duration_s=time.monotonic() - start_time,
                            timed_out=True,
                        )
                    time.sleep(0.1)

                result = container.wait()

                container.reload()
                oom_killed = container.attrs.get("State", {}).get("OOMKilled", False)

            except DockerException as exc:
                return SandboxResult(
                    stderr=f"Docker execution failed: {exc}",
                    duration_s=time.monotonic() - start_time,
                    exit_code=1,
                )

            logs = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            error_logs = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")

            exit_code = result.get("StatusCode", 1)
            if oom_killed:
                error_logs += "\nContainer terminated due to memory limit (OOM)."

            try:
                artifacts = self._discover_artifacts(workdir, code_file, config)
            except ArtifactLimitError as exc:
                error_message = error_logs[: config.max_output_chars]
                error_message = f"{error_message}\n{exc}" if error_message else str(exc)
                return SandboxResult(
                    stdout=logs[: config.max_output_chars],
                    stderr=error_message[: config.max_output_chars],
                    exit_code=1,
                    duration_s=time.monotonic() - start_time,
                    artifacts={},
                    oom_killed=oom_killed,
                )

            return SandboxResult(
                stdout=logs[: config.max_output_chars],
                stderr=error_logs[: config.max_output_chars],
                exit_code=exit_code,
                duration_s=time.monotonic() - start_time,
                artifacts=artifacts,
                oom_killed=oom_killed,
            )

        except ImageNotFound:
            return SandboxResult(
                stderr=f"Docker image not found: {self.image}",
                duration_s=time.monotonic() - start_time,
                exit_code=1,
            )
        except DockerException as exc:
            return SandboxResult(
                stderr=f"Docker execution failed: {exc}",
                duration_s=time.monotonic() - start_time,
                exit_code=1,
            )
        finally:
            if container is not None:
                with contextlib.suppress(DockerException):
                    container.remove(force=True)
            if ro_temp_dir is not None:
                ro_temp_dir.cleanup()
