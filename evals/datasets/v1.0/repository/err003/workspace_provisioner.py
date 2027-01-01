from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RollbackError:
    """Structured record describing a compensation failure during rollback."""

    operation: str
    error: BaseException


class ProvisioningError(Exception):
    """Raised when workspace provisioning fails and rollback has completed."""

    def __init__(
        self,
        *,
        failed_step: str,
        original_error: BaseException,
        rollback_errors: Sequence[RollbackError] = (),
        completed_steps: Sequence[str] = (),
    ) -> None:
        self.failed_step: str = failed_step
        self.original_error: BaseException = original_error
        self.rollback_errors: tuple[RollbackError, ...] = tuple(rollback_errors)
        self.completed_steps: tuple[str, ...] = tuple(completed_steps)
        summary = f"Provisioning failed at step '{failed_step}': {original_error}"
        if self.rollback_errors:
            failed_ops = ", ".join(item.operation for item in self.rollback_errors)
            summary = f"{summary} (rollback errors: {failed_ops})"
        super().__init__(summary)


def provision_workspace(
    user_data: dict[str, Any],
    workspace_data: dict[str, Any],
    operations: dict[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Execute the four-step workspace provisioning workflow with reverse-order rollback."""

    raise NotImplementedError("provision_workspace is not implemented yet.")
