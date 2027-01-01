import copy
from collections.abc import Callable
from typing import Any

import pytest
from workspace_provisioner import ProvisioningError, RollbackError, provision_workspace


def _build_ops(
    log: list[tuple[str, Any]],
    *,
    user_id: str = "usr-1",
    workspace_id: str = "ws-1",
    fail_forward: dict[str, Exception] | None = None,
    fail_rollback: dict[str, Exception] | None = None,
) -> dict[str, Callable[..., Any]]:
    fwd = fail_forward or {}
    rbs = fail_rollback or {}

    def create_user(user_data: dict[str, Any]) -> str:
        log.append(("create_user", copy.deepcopy(user_data)))
        if "create_user" in fwd:
            raise fwd["create_user"]
        return user_id

    def create_workspace(workspace_data: dict[str, Any]) -> str:
        log.append(("create_workspace", copy.deepcopy(workspace_data)))
        if "create_workspace" in fwd:
            raise fwd["create_workspace"]
        return workspace_id

    def assign_user(uid: str, wid: str) -> None:
        log.append(("assign_user", (uid, wid)))
        if "assign_user" in fwd:
            raise fwd["assign_user"]

    def activate_billing(wid: str) -> None:
        log.append(("activate_billing", wid))
        if "activate_billing" in fwd:
            raise fwd["activate_billing"]

    def deactivate_billing(wid: str) -> None:
        log.append(("deactivate_billing", wid))
        if "deactivate_billing" in rbs:
            raise rbs["deactivate_billing"]

    def remove_user(uid: str, wid: str) -> None:
        log.append(("remove_user", (uid, wid)))
        if "remove_user" in rbs:
            raise rbs["remove_user"]

    def delete_workspace(wid: str) -> None:
        log.append(("delete_workspace", wid))
        if "delete_workspace" in rbs:
            raise rbs["delete_workspace"]

    def delete_user(uid: str) -> None:
        log.append(("delete_user", uid))
        if "delete_user" in rbs:
            raise rbs["delete_user"]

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


def test_complete_successful_workflow_and_exact_arguments() -> None:
    log: list[tuple[str, Any]] = []
    ops = _build_ops(log, user_id="u-77", workspace_id="w-88")

    res = provision_workspace({"email": "dev@org.io"}, {"region": "ap-south-1"}, ops)

    assert res == {
        "status": "success",
        "user_id": "u-77",
        "workspace_id": "w-88",
        "completed_steps": [
            "create_user",
            "create_workspace",
            "assign_user",
            "activate_billing",
        ],
    }
    assert log == [
        ("create_user", {"email": "dev@org.io"}),
        ("create_workspace", {"region": "ap-south-1"}),
        ("assign_user", ("u-77", "w-88")),
        ("activate_billing", "w-88"),
    ]


def test_failure_in_create_user_triggers_no_compensation() -> None:
    log: list[tuple[str, Any]] = []
    orig = RuntimeError("user store unavailable")
    ops = _build_ops(log, fail_forward={"create_user": orig})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({"email": "dev@org.io"}, {"region": "us"}, ops)

    err = exc_info.value
    assert err.failed_step == "create_user"
    assert err.completed_steps == ()
    assert err.original_error is orig
    assert err.__cause__ is orig
    assert err.rollback_errors == ()
    assert log == [("create_user", {"email": "dev@org.io"})]


def test_failure_in_create_workspace_compensates_delete_user_only() -> None:
    log: list[tuple[str, Any]] = []
    orig = OSError("quota exceeded")
    ops = _build_ops(log, user_id="u-12", fail_forward={"create_workspace": orig})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({"name": "n"}, {"slug": "s"}, ops)

    err = exc_info.value
    assert err.failed_step == "create_workspace"
    assert err.completed_steps == ("create_user",)
    assert log == [
        ("create_user", {"name": "n"}),
        ("create_workspace", {"slug": "s"}),
        ("delete_user", "u-12"),
    ]


def test_failure_in_assign_user_compensates_in_reverse_order() -> None:
    log: list[tuple[str, Any]] = []
    orig = PermissionError("policy denied")
    ops = _build_ops(log, user_id="u-3", workspace_id="w-9", fail_forward={"assign_user": orig})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({}, {}, ops)

    err = exc_info.value
    assert err.failed_step == "assign_user"
    assert err.completed_steps == ("create_user", "create_workspace")
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "delete_workspace",
        "delete_user",
    ]


def test_failure_in_activate_billing_compensates_all_completed_steps_in_reverse() -> None:
    log: list[tuple[str, Any]] = []
    orig = TimeoutError("billing timeout")
    ops = _build_ops(
        log,
        user_id="u-5",
        workspace_id="w-6",
        fail_forward={"activate_billing": orig},
    )

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({}, {}, ops)

    err = exc_info.value
    assert err.failed_step == "activate_billing"
    assert err.completed_steps == ("create_user", "create_workspace", "assign_user")
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "activate_billing",
        "remove_user",
        "delete_workspace",
        "delete_user",
    ]


def test_exact_arguments_passed_to_every_compensation_function() -> None:
    log: list[tuple[str, Any]] = []
    ops = _build_ops(
        log,
        user_id="user-exact-1",
        workspace_id="ws-exact-2",
        fail_forward={"activate_billing": RuntimeError("declined")},
    )

    with pytest.raises(ProvisioningError):
        provision_workspace({}, {}, ops)

    compensation_log = log[4:]
    assert compensation_log == [
        ("remove_user", ("user-exact-1", "ws-exact-2")),
        ("delete_workspace", "ws-exact-2"),
        ("delete_user", "user-exact-1"),
    ]


def test_multiple_compensation_failures_recorded_without_aborting_rollback() -> None:
    log: list[tuple[str, Any]] = []
    orig = RuntimeError("billing rejected")
    rb_remove = RuntimeError("remove failed")
    rb_delete_ws = OSError("delete workspace failed")
    ops = _build_ops(
        log,
        user_id="u-1",
        workspace_id="w-1",
        fail_forward={"activate_billing": orig},
        fail_rollback={
            "remove_user": rb_remove,
            "delete_workspace": rb_delete_ws,
        },
    )

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({}, {}, ops)

    err = exc_info.value
    assert len(err.rollback_errors) == 2
    assert isinstance(err.rollback_errors, tuple)
    assert err.rollback_errors[0] == RollbackError(operation="remove_user", error=rb_remove)
    assert err.rollback_errors[1] == RollbackError(operation="delete_workspace", error=rb_delete_ws)
    assert [step for step, _ in log] == [
        "create_user",
        "create_workspace",
        "assign_user",
        "activate_billing",
        "remove_user",
        "delete_workspace",
        "delete_user",
    ]


def test_original_exception_preserved_and_chained_even_when_all_rollbacks_fail() -> None:
    log: list[tuple[str, Any]] = []
    orig = ValueError("root provisioning defect")
    ops = _build_ops(
        log,
        fail_forward={"activate_billing": orig},
        fail_rollback={
            "remove_user": RuntimeError("rb1"),
            "delete_workspace": RuntimeError("rb2"),
            "delete_user": RuntimeError("rb3"),
        },
    )

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({}, {}, ops)

    err = exc_info.value
    assert err.original_error is orig
    assert err.__cause__ is orig
    assert len(err.rollback_errors) == 3
    assert [item.operation for item in err.rollback_errors] == [
        "remove_user",
        "delete_workspace",
        "delete_user",
    ]


def test_failed_step_and_completed_steps_attributes_and_types() -> None:
    log: list[tuple[str, Any]] = []
    ops = _build_ops(log, fail_forward={"assign_user": KeyError("bad role")})

    with pytest.raises(ProvisioningError) as exc_info:
        provision_workspace({}, {}, ops)

    err = exc_info.value
    assert err.failed_step == "assign_user"
    assert isinstance(err.completed_steps, tuple)
    assert err.completed_steps == ("create_user", "create_workspace")
    assert isinstance(err.rollback_errors, tuple)


def test_no_duplicate_compensation_and_failed_step_never_compensated() -> None:
    log: list[tuple[str, Any]] = []
    ops = _build_ops(log, fail_forward={"activate_billing": RuntimeError("card invalid")})

    with pytest.raises(ProvisioningError):
        provision_workspace({}, {}, ops)

    invoked_ops = [step for step, _ in log]
    assert "deactivate_billing" not in invoked_ops
    assert invoked_ops[-4] == "activate_billing"
    compensations = invoked_ops[4:]
    assert len(compensations) == len(set(compensations))


@pytest.mark.parametrize(
    "bad_arg",
    ["user_data", "workspace_data", "operations", "missing_key", "non_callable"],
)
def test_invalid_inputs_and_operations_fail_before_any_forward_step(bad_arg: str) -> None:
    log: list[tuple[str, Any]] = []
    ops = _build_ops(log)
    user_data: Any = {"name": "Asha"}
    workspace_data: Any = {"slug": "acme"}

    if bad_arg == "user_data":
        user_data = ["not-a-dict"]
    elif bad_arg == "workspace_data":
        workspace_data = "not-a-dict"
    elif bad_arg == "operations":
        ops = "not-a-dict"  # type: ignore[assignment]
    elif bad_arg == "missing_key":
        del ops["deactivate_billing"]
    elif bad_arg == "non_callable":
        ops["delete_workspace"] = "not-callable"  # type: ignore[assignment]

    with pytest.raises((TypeError, ValueError, KeyError)):
        provision_workspace(user_data, workspace_data, ops)

    assert log == []


def test_input_immutability_and_independent_sequential_executions() -> None:
    user_in = {"profile": {"name": "Asha"}, "roles": ["owner"]}
    ws_in = {"settings": {"quota": 10}, "tags": ["a", "b"]}
    user_snapshot = copy.deepcopy(user_in)
    ws_snapshot = copy.deepcopy(ws_in)

    log1: list[tuple[str, Any]] = []

    def mutating_create_user(u: dict[str, Any]) -> str:
        log1.append(("create_user", copy.deepcopy(u)))
        u["profile"]["name"] = "MUTATED"
        return "u-first"

    ops1 = _build_ops(
        log1,
        user_id="u-first",
        workspace_id="w-first",
        fail_forward={"activate_billing": RuntimeError("first fail")},
        fail_rollback={"remove_user": OSError("rb fail")},
    )
    ops1["create_user"] = mutating_create_user

    with pytest.raises(ProvisioningError) as exc1:
        provision_workspace(user_in, ws_in, ops1)

    assert user_in == user_snapshot
    assert ws_in == ws_snapshot
    assert exc1.value.completed_steps == ("create_user", "create_workspace", "assign_user")
    assert len(exc1.value.rollback_errors) == 1

    log2: list[tuple[str, Any]] = []
    ops2 = _build_ops(log2, user_id="u-second", workspace_id="w-second")
    res2 = provision_workspace({"name": "Vikram"}, {"slug": "beta"}, ops2)

    assert res2 == {
        "status": "success",
        "user_id": "u-second",
        "workspace_id": "w-second",
        "completed_steps": [
            "create_user",
            "create_workspace",
            "assign_user",
            "activate_billing",
        ],
    }

    log3: list[tuple[str, Any]] = []
    ops3 = _build_ops(
        log3,
        user_id="u-third",
        workspace_id="w-third",
        fail_forward={"assign_user": RuntimeError("third fail")},
    )
    with pytest.raises(ProvisioningError) as exc3:
        provision_workspace({"name": "Neha"}, {"slug": "gamma"}, ops3)

    assert exc3.value.rollback_errors == ()
    assert exc3.value.completed_steps == ("create_user", "create_workspace")
    assert len(exc1.value.rollback_errors) == 1
