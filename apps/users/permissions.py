# DRF modules
from rest_framework.permissions import BasePermission

# Project modules
from apps.users.models import CustomUser


Role = CustomUser.Role


class HasRole(BasePermission):
    """Allows access only to the listed roles. Subclass and set allowed_roles."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in self.allowed_roles
        )


class IsPlatformAdmin(HasRole):
    """Is admin?"""

    allowed_roles = (Role.PLATFORM_ADMIN,)


class IsCompanyAdmin(HasRole):
    """Is company admin?"""

    allowed_roles = (Role.ADMIN,)


class IsWarehouseStaff(HasRole):
    """Is warehouse staff?"""

    allowed_roles = (Role.ADMIN, Role.WAREHOUSE_MANAGER)


class IsWarehouseManager(HasRole):
    """Is warehouse manager?"""

    allowed_roles = (Role.WAREHOUSE_MANAGER,)


class IsSeller(HasRole):
    """Is seller?"""

    allowed_roles = (Role.SELLER,)


class IsCompanyEmployee(HasRole):
    """Any employee of a company: admin, warehouse manager or seller."""

    allowed_roles = (Role.ADMIN, Role.WAREHOUSE_MANAGER, Role.SELLER)


class IsAdminOrManager(HasRole):
    """Company admin or warehouse manager (same set as IsWarehouseStaff)."""

    allowed_roles = (Role.ADMIN, Role.WAREHOUSE_MANAGER)
