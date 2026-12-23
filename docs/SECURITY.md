# Security and Threat Model

## 1. Security objective

The system executes LLM-generated and user-influenced code. Treat all task content, generated code, package metadata, workspace files, and model outputs as untrusted. The goal is defense in depth and explicit risk reduction—not an unsupported claim that Docker alone makes arbitrary code safe.

## 2. Assets to protect

- Host machine and Docker daemon.
- API keys and environment variables.
- User files outside the per-run workspace.
- Other runs and tenants.
- Network and internal services.
- CPU, memory, disk, process table and provider budget.
- Source code and benchmark data sent to external observability services.

## 3. Threats and controls

| Threat | Required controls |
|---|---|
| Host filesystem access | Narrow per-run bind mount; path canonicalization; reject symlink/path traversal; never mount home/root or Docker socket |
| Network exfiltration/SSRF | Network disabled by default; explicit allowlist/proxy policy; block metadata/internal networks; separate dependency-fetch phase from execution |
| Container escape | Non-root user, dropped capabilities, seccomp/AppArmor/SELinux where available, no privileged mode, patched runtime; consider stronger isolation (gVisor/Firecracker) for hostile multi-tenant deployment |
| Resource exhaustion | CPU/memory/PID/time limits plus disk, output, artifact, workspace and concurrency quotas |
| Secret theft | Never pass host secrets into container; scoped ephemeral credentials only when required; secret scanning and redaction |
| Dependency supply-chain attack | Pin/lock dependencies, allowlist registries, hashes where practical, package policy, isolated build/download step |
| Prompt injection | Treat files and task content as data; enforce tool and sandbox policy outside the LLM |
| Cross-run leakage | Fresh container and workspace per attempt; cleanup and access control |
| Log/trace leakage | Redact secrets; minimize payloads; opt-in external tracing; retention and access controls |
| Malicious artifacts | Validate paths/types/sizes; do not automatically open or execute returned artifacts |

## 4. Findings from the uploaded implementation snapshot

These are code-review observations, not a penetration-test result:

1. `DockerSandbox` bind-mounts the resolved host workspace read-write. A production implementation needs stronger workspace ownership, path and symlink validation, and quotas.
2. `network_mode` becomes `bridge` when either `network_enabled` **or** `packages` is non-empty. This couples package installation to execution network access. Separate dependency installation from the untrusted execution phase.
3. `default_spec()` currently enables network access. Revisit the default to least privilege.
4. Artifact discovery recursively scans the host workspace and records file sizes, but does not yet enforce artifact count/size/total workspace quotas or robust symlink-race handling.
5. The Docker container is configured with several good hardening options (read-only root filesystem, dropped capabilities, no-new-privileges, PID/memory/CPU limits and tmpfs), but this is not equivalent to a hardened VM boundary.
6. The project archive contained a `.env` file. This documentation copy deliberately excludes it. Verify whether it contained a real credential; if exposed, rotate it. Never share future archives containing `.env`.

## 5. Required sandbox hardening before production claims

- Run as a non-root UID/GID.
- Use a dedicated workspace per run/attempt with strict canonical path checks.
- Ensure no Docker socket, host devices, host PID/IPC namespaces, or privileged mode.
- Configure seccomp and AppArmor/SELinux where supported.
- Separate dependency installation from execution; prefer prebuilt pinned images or a controlled package cache.
- Keep network disabled for execution unless task policy explicitly permits narrowly scoped access.
- Block cloud metadata endpoints and internal/private address ranges if network is allowed.
- Add disk, inode, output, artifact count/size, workspace and concurrency quotas.
- Ensure cancellation and timeout always kill the process/container and remove resources.
- Add adversarial integration tests and periodic security review.
- For public multi-tenant hostile-code execution, evaluate stronger isolation technologies and a dedicated execution host.

## 6. Security test categories

- Attempt to read host files and environment variables.
- Attempt network access, DNS, localhost, private IP and metadata endpoints.
- Attempt fork bombs, memory exhaustion, disk exhaustion and huge stdout/stderr.
- Attempt symlink/path traversal in artifact paths.
- Attempt background process persistence and cleanup bypass.
- Attempt access to Docker socket and Linux capabilities.
- Attempt malicious package install and import behavior.
- Attempt prompt injection through task text and files.
- Verify secrets are absent from prompts, logs, traces and artifacts.

A passing unit test suite is not a security certification.

## Local model and telemetry considerations

Running inference through Ollama keeps model requests on the local machine by default, but it does not make the whole workflow automatically safe. Generated code remains untrusted and must execute only inside the configured sandbox. Do not expose the Ollama API beyond trusted local interfaces unless authentication/network controls are deliberately added. Do not mount host secrets or pass credentials into model prompts or sandbox environments.

LangSmith or other hosted observability may transmit prompts, source code, generated code, traces, and tool outputs outside the machine. Treat tracing as a data-egress boundary: redact secrets, minimize captured payloads, review retention/access settings, and make tracing opt-in for sensitive runs. MLflow tracking location and artifact storage also require access control.

Model provenance matters: record the model tag and digest when available, source, quantization, and runtime version. Treat downloaded model artifacts and their metadata as dependencies to review; local execution is not a substitute for dependency and sandbox security.

## 7. Pre-integration hardening controls (implemented)

The following controls are implemented in the pre-integration codebase and must remain aligned with actual behavior:

### Repository permission separation
`RepositoryContext` ([models.py](src/codeagent/application/repository_discovery/models.py)) separates:
- `discovered_files`: all regular non-symlink files discovered during repository scanning and indexing (grants no read or write access).
- `readable_files`: retrieved candidate paths that passed cross-platform path validation (`normalize_safe_relative_path`) and `SensitiveFileFilter` (`.env`, `.env.*` except templates, `.ssh`/`.gnupg`/`.aws`, keys/certificates). `relevant_files` populated by `RepositoryDiscovery.discover()` mirrors `readable_files` so sensitive files are excluded from LLM context.
- `modifiable_files`: non-sensitive, safe files actually read successfully by `FileContentReader`.
- New output files: permitted in `PlanValidator` ([plan_validator.py](src/codeagent/application/execution/plan_validator.py)) only when explicitly declared in `TaskSpec.expected_artifacts`, validated against the same path-safety and sensitive-file checks. Discovery or unsafe allowlist entries never grant modification rights, and `INSPECT` steps are restricted to `readable_files`.

### Isolated execution workspaces
`ExecutionWorkspaceManager` ([workspace_manager.py](src/codeagent/application/execution/workspace_manager.py)) provisions a per-execution temporary directory (`codeagent-workspace-*`), copies only explicitly approved non-sensitive files while rejecting symlinks and paths escaping `repository_context.root`, validates returned artifacts inside the workspace boundary, and cleans up the temporary workspace on success, failure, and exceptions. `ExecutionController` and `TestSuiteRunner` both use `ExecutionWorkspaceManager` rather than passing the repository root to `DockerSandbox`, and `DockerSandbox.run()` refuses symlinked workspaces or directories containing `.git`.

### Network and package-installation policy
`DockerSandbox.run()` ([docker_sandbox.py](src/codeagent/sandbox/docker_sandbox.py)) sets `network_mode` strictly from `config.network_enabled` (`"bridge"` if `True`, `"none"` by default). Requesting `config.packages` never enables networking; if `config.packages` is non-empty while `config.network_enabled` is `False`, both `ResourcePolicy` and `DockerSandbox` reject the configuration.
`ResourcePolicy` ([resource_policy.py](src/codeagent/application/execution/resource_policy.py)) centrally enforces:
- `allow_package_installation` (default `False`), `max_package_count`, `allowed_packages`, and `validate_package_spec()` (rejecting pip flags, URLs, and invalid package strings; `DockerSandbox` also separates package args with `--`).
- `max_output_chars`, `max_artifact_count`, `max_artifact_bytes` (enforced in `DockerSandbox`).
- `max_attempts` and `max_cumulative_execution_s` (enforced across execution/test steps in `ExecutionController`).

### Role and limitations of AST validation
`TestHarnessValidator` ([test_harness_validator.py](src/codeagent/application/testing/test_harness_validator.py)) performs early static AST filtering on generated pytest harnesses (rejecting syntax errors, blocked modules, all relative imports, blocked built-in calls, and dangerous reflective attributes such as `__globals__` and `__subclasses__`). **AST validation is only an additional pre-execution filter and is not a Python sandbox or security boundary.** Actual execution isolation relies on Docker container boundaries and application-level permissions.

### Trusted test report generation
`TestSuiteRunner` ([test_suite_runner.py](src/codeagent/application/test_suite_runner.py)) stages `main.py` (the host-built runner), `solution.py`, and `test_solution.py` into a separate read-only mount (`/sandbox_ro:ro`) via `DockerSandbox.run(..., read_only_files=...)`, leaving `/workspace` writable only for runtime scratch/artifacts. The runner executes `pytest` (pre-installed in `sandbox-image/Dockerfile` so no runtime network access is needed) in a child subprocess with `close_fds=True`, writes JUnit XML to `/tmp`, checks whether untrusted code touched `/workspace/.codeagent_test_outcomes.json`, and emits raw per-test outcomes without an authoritative verdict. On the host, `TestReportParser` ([test_report_parser.py](src/codeagent/evaluation/test_report_parser.py)) rejects stdout `CODEAGENT_TEST_REPORT:` strings, verifies every expected `test_*` function extracted statically from `test_harness` AST actually executed, rejects skipped/tampered/duplicate/incomplete results, and computes `TestSuiteReport` authoritatively outside the container.
- **Limitation:** Because `test_solution.py` imports `solution.py` inside the child `pytest` subprocess, adversarial `solution.py` code still executes inside that `pytest` process and could theoretically manipulate `pytest` internals or child `/tmp` JUnit output before the child exits. Read-only mounting prevents modifying `main.py`, `solution.py`, or `test_solution.py` on disk, and host-side AST completeness + outcome synthesis prevents `os._exit(0)`, test dropping, and stdout spoofing, but full in-process isolation of imported solution code would require an out-of-process RPC boundary.

### Repository discovery resource limits
`DiscoveryLimits` ([models.py](src/codeagent/application/repository_discovery/models.py)) and `Settings.discovery_limits()` ([config.py](src/codeagent/config.py)) bound `max_scanned_files` (5,000), `max_file_size_bytes` (1,000,000), `max_total_indexed_bytes` (50,000,000), `max_selected_files` (25), `max_total_content_bytes` (500,000), and `max_discovery_time_s` (10.0s), with explicit `limit_policy` (`"error"` raising `RepositoryLimitError`, or `"truncate"` recording explicit `warnings` and `truncated=True`). `RepositoryScanner` deterministically skips generated/cache directories (`.git`, `.venv`, `node_modules`, `dist`, `build`, caches) and symlinks.

### Container runtime hardening and platform-dependent limitations
- `sandbox-image/Dockerfile` creates and defaults to dedicated non-root user `sandbox` (`10001:10001`) and pre-installs `pytest` alongside runtime libraries.
- `DockerSandbox.run()` enforces `user="10001:10001"` (configurable), `read_only=True`, `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`, `ipc_mode="none"`, `init=True`, `pids_limit=64`, `mem_limit`, `nano_cpus`, and `tmpfs={"/tmp": "rw,noexec,nosuid,nodev,size=64m"}`.
- **Platform-dependent security options:** Docker's built-in default `seccomp` profile is active when supported by the daemon (verified `name=seccomp,profile=builtin` on Docker Desktop WSL2). Optional `seccomp_profile` and `apparmor_profile` parameters are supported on `DockerSandbox`, but AppArmor and SELinux are **not** active on Windows/WSL2 Docker Desktop and are not hardcoded so container startup remains portable.
- **Remaining limitations:** Package installation (when explicitly allowed via `ResourcePolicy` and `network_enabled=True`) still runs `pip install` inside the execution container rather than an isolated build stage (ADR 0003); `/workspace` does not enforce a dedicated filesystem disk/inode quota beyond tmpfs and artifact limits; and standard Docker containers are not equivalent to VM/microVM isolation (e.g., gVisor/Firecracker) for hostile multi-tenant workloads.


