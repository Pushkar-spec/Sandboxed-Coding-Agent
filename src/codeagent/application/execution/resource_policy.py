
from codeagent.domain.model import SandboxConfig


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
    ) -> None:
        self.max_timeout_s = max_timeout_s
        self.max_memory_limit_mb = max_memory_limit_mb
        self.max_cpu_limit = max_cpu_limit
        self.allow_network = allow_network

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
            raise ResourcePolicyError(
                "Network access is not permitted by the resource policy."
            )

        return config
