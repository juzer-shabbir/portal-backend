from rest_framework.permissions import BasePermission

from .models import Role


class HasRole(BasePermission):
    """
    Usage: permission_classes = [HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)]
    """

    allowed_roles = ()

    @classmethod
    def for_roles(cls, *roles):
        return type("HasRoleScoped", (cls,), {"allowed_roles": roles})

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in self.allowed_roles
        )


class IsProviderAdmin(HasRole):
    allowed_roles = (Role.PROVIDER_ADMIN,)


class IsTenantAdmin(HasRole):
    allowed_roles = (Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)


class IsInstructor(HasRole):
    allowed_roles = (Role.INSTRUCTOR, Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)


class IsManager(HasRole):
    allowed_roles = (Role.MANAGER, Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)


class IsStudent(HasRole):
    allowed_roles = (Role.STUDENT,)


class IsStaffRole(HasRole):
    """Any non-student role — used for viewing the user directory and student progress."""

    allowed_roles = (Role.TENANT_ADMIN, Role.PROVIDER_ADMIN, Role.INSTRUCTOR, Role.MANAGER)
