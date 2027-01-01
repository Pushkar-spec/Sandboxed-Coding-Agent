import pytest
from rbac import RBACManager


def test_multiple_roles_and_multiple_permissions() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("reader", ["repo:read", "issues:read"])
    rbac.create_role("writer", ["repo:write", "issues:write"])

    rbac.assign_role("alice", "reader")
    rbac.assign_role("alice", "writer")

    assert rbac.get_user_roles("alice") == {"reader", "writer"}
    assert rbac.get_user_permissions("alice") == {
        "repo:read",
        "issues:read",
        "repo:write",
        "issues:write",
    }
    assert rbac.has_permission("alice", "repo:write") is True
    assert rbac.has_permission("alice", "repo:admin") is False


def test_missing_users_and_unknown_roles_handling() -> None:
    rbac = RBACManager()
    rbac.create_user("bob")
    rbac.create_role("ops", ["deploy:run"])

    assert rbac.has_permission("unknown", "deploy:run") is False
    assert rbac.has_permission("bob", "") is False

    for bad_call in (
        lambda: rbac.assign_role("unknown", "ops"),
        lambda: rbac.revoke_role("unknown", "ops"),
        lambda: rbac.revoke_role("bob", "unknown_role"),
        lambda: rbac.delete_role("unknown_role"),
        lambda: rbac.remove_permission_from_role("unknown_role", "deploy:run"),
        lambda: rbac.get_user_roles("unknown"),
        lambda: rbac.get_user_permissions("unknown"),
        lambda: rbac.get_role_permissions("unknown_role"),
    ):
        with pytest.raises(KeyError):
            bad_call()


def test_permission_revocation_respects_overlapping_roles() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("qa", ["tests:run", "logs:read"])
    rbac.create_role("dev", ["code:edit", "logs:read"])
    rbac.assign_role("alice", "qa")
    rbac.assign_role("alice", "dev")

    rbac.remove_permission_from_role("qa", "logs:read")
    assert rbac.has_permission("alice", "logs:read") is True

    rbac.remove_permission_from_role("dev", "logs:read")
    assert rbac.has_permission("alice", "logs:read") is False


def test_role_deletion_revokes_all_assigned_users_without_breaking_others() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_user("bob")
    rbac.create_role("temp_admin", ["billing:edit"])
    rbac.create_role("viewer", ["billing:view"])
    rbac.create_role("editor", ["docs:edit"])

    rbac.assign_role("alice", "temp_admin")
    rbac.assign_role("alice", "viewer")
    rbac.assign_role("bob", "temp_admin")
    rbac.assign_role("bob", "editor")

    rbac.delete_role("temp_admin")

    assert rbac.has_permission("alice", "billing:edit") is False
    assert rbac.has_permission("bob", "billing:edit") is False
    assert rbac.has_permission("alice", "billing:view") is True
    assert rbac.has_permission("bob", "docs:edit") is True
    assert rbac.get_user_roles("alice") == {"viewer"}
    assert rbac.get_user_roles("bob") == {"editor"}


def test_duplicate_assignments_are_idempotent_and_revoked_in_one_call() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("reviewer")
    rbac.add_permission_to_role("reviewer", "pr:approve")
    rbac.add_permission_to_role("reviewer", "pr:approve")
    rbac.assign_role("alice", "reviewer")
    rbac.assign_role("alice", "reviewer")

    assert rbac.get_role_permissions("reviewer") == {"pr:approve"}
    assert rbac.get_user_roles("alice") == {"reviewer"}

    rbac.revoke_role("alice", "reviewer")
    assert rbac.has_permission("alice", "pr:approve") is False


def test_unrelated_users_and_returned_collections_stay_isolated() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_user("bob")
    rbac.create_role("admin", ["users:manage"])
    rbac.assign_role("alice", "admin")

    assert rbac.has_permission("bob", "users:manage") is False
    assert rbac.get_user_roles("bob") == set()

    returned_roles = rbac.get_user_roles("alice")
    returned_roles.add("fake_superadmin")
    returned_perms = rbac.get_user_permissions("alice")
    returned_perms.clear()
    role_perms = rbac.get_role_permissions("admin")
    role_perms.add("rogue:perm")

    assert rbac.get_user_roles("alice") == {"admin"}
    assert rbac.has_permission("alice", "users:manage") is True
    assert rbac.has_permission("alice", "rogue:perm") is False
    assert rbac.has_permission("bob", "users:manage") is False


def test_blank_identifiers_raise_value_error() -> None:
    rbac = RBACManager()

    with pytest.raises(ValueError):
        rbac.create_user("  ")

    with pytest.raises(ValueError):
        rbac.create_role("")

    rbac.create_role("valid", [])
    with pytest.raises(ValueError):
        rbac.add_permission_to_role("valid", "")


def test_independent_rbac_instances() -> None:
    rbac_one = RBACManager()
    rbac_two = RBACManager()

    rbac_one.create_user("alice")
    rbac_one.create_role("admin", ["all"])
    rbac_one.assign_role("alice", "admin")

    assert rbac_one.has_permission("alice", "all") is True
    assert rbac_two.has_permission("alice", "all") is False


def test_repeated_user_creation_preserves_assigned_roles() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("maintainer", ["repo:merge"])
    rbac.assign_role("alice", "maintainer")

    rbac.create_user("alice")

    assert rbac.get_user_roles("alice") == {"maintainer"}
    assert rbac.has_permission("alice", "repo:merge") is True


def test_repeated_role_creation_preserves_and_merges_permissions() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("developer", ["code:read"])
    rbac.create_role("developer", ["code:write"])
    rbac.assign_role("alice", "developer")

    assert rbac.get_role_permissions("developer") == {"code:read", "code:write"}
    assert rbac.has_permission("alice", "code:read") is True
    assert rbac.has_permission("alice", "code:write") is True


def test_blank_initial_permissions_raise_value_error() -> None:
    rbac = RBACManager()

    with pytest.raises(ValueError):
        rbac.create_role("broken_empty", ["valid:perm", ""])

    with pytest.raises(ValueError):
        rbac.create_role("broken_whitespace", ["   "])


def test_revoking_unassigned_role_is_a_noop() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("viewer", ["docs:read"])
    rbac.create_role("auditor", ["audit:read"])
    rbac.assign_role("alice", "viewer")

    rbac.revoke_role("alice", "auditor")

    assert rbac.get_user_roles("alice") == {"viewer"}
    assert rbac.has_permission("alice", "docs:read") is True
    assert rbac.has_permission("alice", "audit:read") is False
