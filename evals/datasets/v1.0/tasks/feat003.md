# FEAT003: Implement role-based access control module

## Task ID

feat003

## Category

Feature implementation

## Difficulty

Hard

## Language

Python

## Problem description

An application needs a deterministic, in-memory role-based access control (RBAC) manager that manages users, roles, and permissions cleanly without external databases or web frameworks. Access must follow a deny-by-default model, support multiple roles and permissions, and reflect permission or role revocations immediately without affecting unrelated users.

## Required functionality

1. Implement `RBACManager` in `rbac.py`.
2. Define and manage users (`create_user`), roles (`create_role`, `delete_role`), and role permissions (`add_permission_to_role`, `remove_permission_from_role`).
3. Assign and revoke user roles (`assign_role`, `revoke_role`) supporting multiple roles per user.
4. Check authorization deterministically via `has_permission(user_id, permission)` with deny-by-default semantics.
5. Support read accessors returning independent `set[str]` copies (`get_user_roles`, `get_role_permissions`, `get_user_permissions`).
6. Ensure removing a permission from a role or removing/revoking a role immediately revokes access for affected users unless another assigned role still grants that permission.
7. Handle duplicate role or permission assignments idempotently without requiring multiple removals to revoke.
8. Isolate changes cleanly so modifying one user never affects unrelated users.

## Function or class interface

```python
class RBACManager:
    def __init__(self) -> None:
        ...

    def create_user(self, user_id: str) -> None:
        ...

    def create_role(
        self,
        role_name: str,
        permissions: Iterable[str] | None = None,
    ) -> None:
        ...

    def delete_role(self, role_name: str) -> None:
        ...

    def add_permission_to_role(self, role_name: str, permission: str) -> None:
        ...

    def remove_permission_from_role(self, role_name: str, permission: str) -> None:
        ...

    def assign_role(self, user_id: str, role_name: str) -> None:
        ...

    def revoke_role(self, user_id: str, role_name: str) -> None:
        ...

    def get_user_roles(self, user_id: str) -> set[str]:
        ...

    def get_role_permissions(self, role_name: str) -> set[str]:
        ...

    def get_user_permissions(self, user_id: str) -> set[str]:
        ...

    def has_permission(self, user_id: str, permission: str) -> bool:
        ...
```

## Constraints

- Work only within the provided repository.
- Do not introduce external database, ORM, or web framework dependencies.
- Keep `RBACManager` instances independent and deterministic.
- Do not hardcode users, roles, or permissions.

## Expected behaviour

- **Deny by default:** `has_permission(user_id, permission)` returns `False` for unknown users, blank/unknown permissions, users with no roles, roles with no permissions, or unauthorized actions (it never raises for missing users or ungranted permissions).
- **Non-empty identifiers:** Passing empty or whitespace-only `user_id`, `role_name`, or `permission` to management methods raises `ValueError`.
- **Missing users / unknown roles:**
  - `assign_role` and `revoke_role` raise `KeyError` if `user_id` or `role_name` does not exist.
  - `delete_role`, `add_permission_to_role`, and `remove_permission_from_role` raise `KeyError` if `role_name` does not exist.
  - `get_user_roles` and `get_user_permissions` raise `KeyError` for unknown `user_id`; `get_role_permissions` raises `KeyError` for unknown `role_name`.
- **Idempotency & creation:**
  - `create_user(user_id)` ensures the user exists with no roles initially and preserves existing roles if called again.
  - `create_role(role_name, permissions=None)` creates a role with optional initial permissions; if `role_name` already exists, it preserves existing permissions and adds any supplied new permissions. Any blank/whitespace-only permission in `permissions` raises `ValueError`.
  - Assigning the same role to a user twice or adding the same permission twice is idempotent; a single `revoke_role` or `remove_permission_from_role` removes it completely.
- **Immediate revocation & deletion:**
  - If both `user_id` and `role_name` exist, `revoke_role` immediately removes that role from the user (and is a no-op if the role is not currently assigned to that user).
  - `delete_role` deletes the role definition and removes that role from every assigned user immediately.
  - `remove_permission_from_role` immediately removes that permission from the role (no-op if the role exists and does not hold that permission).
- **Returned set independence:** `get_user_roles`, `get_role_permissions`, and `get_user_permissions` return fresh `set[str]` copies so mutating a returned set never mutates internal RBAC state.

## Acceptance criteria

- Single-role and multi-role users resolve the exact union of permissions from their currently assigned roles.
- Permission removal, role revocation, and role deletion take effect immediately.
- Unknown users, unknown roles, and empty role/permission sets deny access by default and fail explicitly on unknown mutation targets.
- Duplicate assignments and unrelated-user isolation behave deterministically.
- All public tests pass without regressions.
