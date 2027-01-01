import pytest
from rbac import RBACManager


def test_single_role_authorization() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("viewer", ["docs:read"])
    rbac.assign_role("alice", "viewer")

    assert rbac.has_permission("alice", "docs:read") is True
    assert rbac.has_permission("alice", "docs:write") is False


def test_missing_user_denied_by_default() -> None:
    rbac = RBACManager()
    assert rbac.has_permission("ghost", "docs:read") is False

    rbac.create_role("viewer", ["docs:read"])
    with pytest.raises(KeyError):
        rbac.assign_role("ghost", "viewer")


def test_unknown_role_raises_key_error() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")

    with pytest.raises(KeyError):
        rbac.assign_role("alice", "admin")

    with pytest.raises(KeyError):
        rbac.add_permission_to_role("admin", "docs:delete")


def test_permission_revocation_takes_effect_immediately() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("editor", ["docs:read", "docs:write"])
    rbac.assign_role("alice", "editor")

    assert rbac.has_permission("alice", "docs:write") is True

    rbac.remove_permission_from_role("editor", "docs:write")

    assert rbac.has_permission("alice", "docs:write") is False
    assert rbac.has_permission("alice", "docs:read") is True


def test_role_removal_revokes_access_immediately() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("editor", ["docs:write"])
    rbac.assign_role("alice", "editor")

    rbac.revoke_role("alice", "editor")
    assert rbac.has_permission("alice", "docs:write") is False


def test_empty_role_and_permission_collections_deny_access() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("empty_role")
    rbac.assign_role("alice", "empty_role")

    assert rbac.get_user_roles("alice") == {"empty_role"}
    assert rbac.get_role_permissions("empty_role") == set()
    assert rbac.get_user_permissions("alice") == set()
    assert rbac.has_permission("alice", "anything") is False


def test_revoking_unassigned_role_is_noop() -> None:
    rbac = RBACManager()
    rbac.create_user("alice")
    rbac.create_role("viewer", ["docs:read"])
    rbac.create_role("editor", ["docs:write"])
    rbac.assign_role("alice", "viewer")

    rbac.revoke_role("alice", "editor")

    assert rbac.get_user_roles("alice") == {"viewer"}
    assert rbac.has_permission("alice", "docs:read") is True
