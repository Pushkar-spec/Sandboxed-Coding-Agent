import copy
from collections.abc import Callable
from typing import Any

import pytest
from workspace_provisioner import ProvisioningError, RollbackError, provision_workspace


def _make_operations(
    log: list[tuple[str, Any]],
    *,
    fail_forward: dict[str, Exception] | None = None,
    fail_rollback: dict[str, Exception] | None = None,
) -> dict[str, Callable[..., Any]]:
    forward_errors = fail_forward or {}
    rollback_errors = fail_rollback or {}

    def create_user(user_data: dict[str, Any]) -> str:
        log.append(("create_user", dict(user_data)))
        if "create_user" in forward_errors:
            raise forward_errors["create_user"]
        return "u-100"

    def create_workspace(workspace_data: dict[str, Any]) -> str:
        log.append(("create_workspace", dict(workspace_data)))
        if "create_workspace" in forward_errors:
            raise forward_errors["create_workspace"]
        return "ws-200"

    def assign_user(user_id: str, workspace_id: str) -> None:
        log.append(("assign_user", (user_id, workspace_id)))
        if "assign_user" in forward_errors:
            raise forward_errors["assign_user"]

    def activate_billing(workspace_id: str) -> None:
        log.append(("activate_billing", workspace_id))
        if "activate_billing" in forward_errors:
            raise forward_errors["activate_billing"]

    def deactivate_billing(workspace_id: str) -> None:
        log.append(("deactivate_billing", workspace_id))
        if "deactivate_billing" in rollback_errors:
            raise rollback_errors["deactivate_billing"]

    def remove_user(user_id: str, workspace_id: str) -> None:
        log.append(("remove_user", (user_id, workspace_id)))
        if "remove_user" in rollback_errors:
            raise rollback_errors["remove_user"]

    def delete_workspace(workspace_id: str) -> None:
        log.append(("delete_workspace", workspace_id))
        if "delete_workspace" in rollback_errors:
            raise rollback_errors["delete_workspace"]

    def delete_user(user_id: str) -> None:
        log.append(("delete_user", user_id))
        if "delete_user" in rollback_errors:
            raise rollback_errors["delete_user"]

    return {
        "create_user": create_user,
        "create_workspace": create_workspace,
        "assign_user": assign_user,
        "activate_billing": activate_billing,
        "deactivate_billing": deactivate_billing,
        "remove_user": remove_user,
        "delete_workspace": delete_workspace,
        "delete_user": delete_user,
    }


def test_successful_provisioning_executes_forward_steps_in_order() -> None:
    log: list[tuple[str, Any]] = []
    ops = _make_operations(log)

    result = provision_workspace({"name": "Asha"}, {"plan": "pro"}, ops)

    assert result["status"] == "success"
    assert result["user_id"] == "u-100"
    assert result["workspace_id"] == "ws-200"
    assert list(result["completed_steps"]) == [
        "create_user",
        "create_workspace",
        "assign_user",
        "activate_billing",
    ]
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "activate_billing",
    ]


def test_failure_at_assign_user_compensates_completed_steps_in_reverse_order() -> None:
    log: list[tuple[str, Any]] = []
    boom = RuntimeError("assignment blocked")
    ops = _make_operations(log, fail_forward={"assign_user": boom})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({"name": "Asha"}, {"plan": "pro"}, ops)

    err = exc_info.value
    assert err.failed_step == "assign_user"
    assert err.original_error is boom
    assert err.__cause__ is boom
    assert err.completed_steps == ("create_user", "create_workspace")
    assert err.rollback_errors == ()
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "delete_workspace",
        "delete_user",
    ]


def test_compensation_failure_continues_remaining_rollbacks_and_preserves_original_error() -> None:
    log: list[tuple[str, Any]] = []
    orig = RuntimeError("billing gateway down")
    rb_err = OSError("failed to delete workspace")
    ops = _make_operations(
        log,
        fail_forward={"activate_billing": orig},
        fail_rollback={"delete_workspace": rb_err},
    )

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({"name": "Asha"}, {"plan": "pro"}, ops)

    err = exc_info.value
    assert err.failed_step == "activate_billing"
    assert err.original_error is orig
    assert err.__cause__ is orig
    assert err.completed_steps == ("create_user", "create_workspace", "assign_user")
    assert len(err.rollback_errors) == 1
    assert isinstance(err.rollback_errors[0], RollbackError)
    assert err.rollback_errors[0].operation == "delete_workspace"
    assert err.rollback_errors[0].error is rb_err
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "activate_billing",
        "remove_user",
        "delete_workspace",
        "delete_user",
    ]


def test_failure_at_first_step_runs_no_compensations() -> None:
    log: list[tuple[str, Any]] = []
    orig = ValueError("duplicate email")
    ops = _make_operations(log, fail_forward={"create_user": orig})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({"name": "Asha"}, {"plan": "pro"}, ops)

    assert exc_info.value.failed_step == "create_user"
    assert exc_info.value.completed_steps == ()
    assert [step for step, _ in log] == ["create_user"]


def test_invalid_operations_fails_before_executing_any_step() -> None:
    log: list[tuple[str, Any]] = []
    ops = _make_operations(log)
    del ops["delete_user"]

    with pytest.raises((TypeError, ValueError, KeyError)):
        provision_workspace({"name": "Asha"}, {"plan": "pro"}, ops)

    assert log == []


def test_input_dictionaries_not_mutated() -> None:
    user = {"name": "Asha", "meta": {"tier": "team"}}
    workspace = {"slug": "acme", "tags": ["prod"]}
    user_before = copy.deepcopy(user)
    ws_before = copy.deepcopy(workspace)
    ops = _make_operations([])

    provision_workspace(user, workspace, ops)

    assert user == user_before
    assert workspace == ws_before
