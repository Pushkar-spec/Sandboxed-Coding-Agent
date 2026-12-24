import re
from collections.abc import Iterable

from codeagent.domain.model import SandboxConfig

PACKAGE_SPEC_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9_,.-]+\])?(?:==[A-Za-z0-9_.+-]+)?$"
)


def normalize_package_name(package_spec: str) -> str:
    """Return canonical lowercase package name without extras or version pin."""

    base = package_spec.split("==", 1)[0].split("[", 1)[0]
    return re.sub(r"[-_.]+", "-", base).lower()


def validate_package_spec(package_spec: str) -> None:
    """Validate that a package specifier is a safe PyPI name/pin, not a flag or URL."""

    if not package_spec or package_spec != package_spec.strip():
        raise ValueError(f"Invalid package specification: {package_spec!r}")

    if package_spec.startswith("-") or "://" in package_spec:
        raise ValueError(f"Unsafe package specification: {package_spec!r}")

    if not PACKAGE_SPEC_PATTERN.fullmatch(package_spec):
        raise ValueError(f"Invalid package specification: {package_spec!r}")


class ResourcePolicyError(ValueError):
    """Raised when a sandbox configuration exceeds resource limits."""


class ResourcePolicy:
    """Enforces application-defined limits on sandbox resources."""

    def __init__(
        self,
        max_timeout_s: int = 60,
        max_memory_limit_mb: int = 1024,
        max_cpu_limit: float = 2.0,
        allow_network: bool = False,
        allow_package_installation: bool = False,
        max_package_count: int = 5,
        allowed_packages: Iterable[str] | None = None,
        max_output_chars: int = 100_000,
        max_artifact_count: int = 50,
        max_artifact_bytes: int = 5_000_000,
        max_attempts: int = 4,
        max_cumulative_execution_s: float = 180.0,
    ) -> None:
        self.max_timeout_s = max_timeout_s
        self.max_memory_limit_mb = max_memory_limit_mb
        self.max_cpu_limit = max_cpu_limit
        self.allow_network = allow_network
        self.allow_package_installation = allow_package_installation
        self.max_package_count = max_package_count
        self.allowed_packages: frozenset[str] | None = (
            frozenset(normalize_package_name(pkg) for pkg in allowed_packages)
            if allowed_packages is not None
            else None
        )
        self.max_output_chars = max_output_chars
        self.max_artifact_count = max_artifact_count
        self.max_artifact_bytes = max_artifact_bytes
        self.max_attempts = max_attempts
        self.max_cumulative_execution_s = max_cumulative_execution_s

    def validate(self, config: SandboxConfig) -> SandboxConfig:
        if config.timeout_s > self.max_timeout_s:
            raise ResourcePolicyError(
                f"Requested timeout ({config.timeout_s}s) exceeds "
                f"the maximum allowed timeout ({self.max_timeout_s}s)."
            )

        if config.memory_limit_mb > self.max_memory_limit_mb:
            raise ResourcePolicyError(
                f"Requested memory ({config.memory_limit_mb} MB) exceeds "
                f"the maximum allowed memory ({self.max_memory_limit_mb} MB)."
            )

        if config.cpu_limit > self.max_cpu_limit:
            raise ResourcePolicyError(
                f"Requested CPU limit ({config.cpu_limit}) exceeds "
                f"the maximum allowed CPU limit ({self.max_cpu_limit})."
            )

        if config.network_enabled and not self.allow_network:
            raise ResourcePolicyError("Network access is not permitted by the resource policy.")

        if config.max_output_chars > self.max_output_chars:
            raise ResourcePolicyError(
                f"Requested output limit ({config.max_output_chars}) exceeds "
                f"the maximum allowed output limit ({self.max_output_chars})."
            )

        if config.max_artifact_count > self.max_artifact_count:
            raise ResourcePolicyError(
                f"Requested artifact count limit ({config.max_artifact_count}) exceeds "
                f"the maximum allowed artifact count ({self.max_artifact_count})."
            )

        if config.max_artifact_bytes > self.max_artifact_bytes:
            raise ResourcePolicyError(
                f"Requested artifact size limit ({config.max_artifact_bytes} bytes) exceeds "
                f"the maximum allowed artifact size ({self.max_artifact_bytes} bytes)."
            )

        self._validate_packages(config)

        return config

    def _validate_packages(self, config: SandboxConfig) -> None:
        if not config.packages:
            return

        if not self.allow_package_installation:
            raise ResourcePolicyError(
                "Package installation is not permitted by the resource policy."
            )

        if len(config.packages) > self.max_package_count:
            raise ResourcePolicyError(
                f"Requested package count ({len(config.packages)}) exceeds "
                f"the maximum allowed package count ({self.max_package_count})."
            )

        if not config.network_enabled or not self.allow_network:
            raise ResourcePolicyError(
                "Package installation requires explicit network permission under the current "
                "sandbox policy."
            )

        for package in config.packages:
            try:
                validate_package_spec(package)
            except ValueError as exc:
                raise ResourcePolicyError(str(exc)) from exc

            if self.allowed_packages is not None:
                canonical_name = normalize_package_name(package)
                if canonical_name not in self.allowed_packages:
                    raise ResourcePolicyError(
                        f"Package '{package}' is not in the allowed packages policy."
                    )

    def validate_attempt(self, attempt_number: int) -> None:
        """Validate that the attempt count does not exceed policy limits."""

        if attempt_number <= 0:
            raise ResourcePolicyError("Attempt number must be positive.")

        if attempt_number > self.max_attempts:
            raise ResourcePolicyError(
                f"Attempt {attempt_number} exceeds the maximum allowed attempts "
                f"({self.max_attempts})."
            )

    
    def validate_cumulative_time(
        self,
        elapsed_s: float,
        next_timeout_s: int = 0,
    ) -> None:
        """Validate that the next execution fits within the cumulative time budget."""

        if elapsed_s < 0:
            raise ResourcePolicyError("Elapsed execution time cannot be negative.")

        if next_timeout_s < 0:
            raise ResourcePolicyError("Next execution timeout cannot be negative.")

        if elapsed_s >= self.max_cumulative_execution_s:
            raise ResourcePolicyError(
                f"Cumulative execution time budget "
                f"({self.max_cumulative_execution_s:.2f}s) is exhausted."
            )

        remaining_s = self.max_cumulative_execution_s - elapsed_s

        if next_timeout_s > remaining_s:
            raise ResourcePolicyError(
                f"Next execution timeout ({next_timeout_s}s) exceeds "
                f"the remaining cumulative execution budget ({remaining_s:.2f}s)."
            )
