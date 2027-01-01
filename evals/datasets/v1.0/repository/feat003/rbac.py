from collections.abc import Iterable


class RBACManager:
    """In-memory role-based access control manager."""

    def __init__(self) -> None:
        raise NotImplementedError("RBACManager.__init__ is not implemented yet.")

    def create_user(self, user_id: str) -> None:
        raise NotImplementedError("RBACManager.create_user is not implemented yet.")

    def create_role(
        self,
        role_name: str,
        permissions: Iterable[str] | None = None,
    ) -> None:
        raise NotImplementedError("RBACManager.create_role is not implemented yet.")

    def delete_role(self, role_name: str) -> None:
        raise NotImplementedError("RBACManager.delete_role is not implemented yet.")

    def add_permission_to_role(self, role_name: str, permission: str) -> None:
        raise NotImplementedError("RBACManager.add_permission_to_role is not implemented yet.")

    def remove_permission_from_role(self, role_name: str, permission: str) -> None:
        raise NotImplementedError("RBACManager.remove_permission_from_role is not implemented yet.")

    def assign_role(self, user_id: str, role_name: str) -> None:
        raise NotImplementedError("RBACManager.assign_role is not implemented yet.")

    def revoke_role(self, user_id: str, role_name: str) -> None:
        raise NotImplementedError("RBACManager.revoke_role is not implemented yet.")

    def get_user_roles(self, user_id: str) -> set[str]:
        raise NotImplementedError("RBACManager.get_user_roles is not implemented yet.")

    def get_role_permissions(self, role_name: str) -> set[str]:
        raise NotImplementedError("RBACManager.get_role_permissions is not implemented yet.")

    def get_user_permissions(self, user_id: str) -> set[str]:
        raise NotImplementedError("RBACManager.get_user_permissions is not implemented yet.")

    def has_permission(self, user_id: str, permission: str) -> bool:
        raise NotImplementedError("RBACManager.has_permission is not implemented yet.")
