"""Warehouses (company admin) and companies (service owner)."""

# Python modules
from typing import Any

# Django modules
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.choices import (
    HistoryEvent,
    InvitationStatus,
    ReservationStatus,
)
from apps.abstracts.helpers import BusinessRuleError
from apps.companies.models import Company, Warehouse
from apps.history.models import History
from apps.inventory.models import Stock
from apps.reservations.models import Reservation
from apps.users.models import CustomUser, Invitation

Role = CustomUser.Role


def create_warehouse(user: CustomUser, data: dict[str, Any]) -> Warehouse:
    """Admin adds a warehouse (a city) to his company."""
    with transaction.atomic():
        warehouse = Warehouse(company_id=user.company_id, **data)
        warehouse.full_clean()
        warehouse.save()
        History.objects.log(HistoryEvent.WAREHOUSE_CREATED, user, warehouse)
    return warehouse


def update_warehouse(
    user: CustomUser, warehouse: Warehouse, data: dict[str, Any]
) -> Warehouse:
    """Admin renames, moves or (de)activates a warehouse."""
    with transaction.atomic():
        warehouse = Warehouse.objects.select_for_update().get(pk=warehouse.pk)
        if data.get("is_active") is False and warehouse.is_active:
            _check_can_deactivate(warehouse)
        before = {field: getattr(warehouse, field) for field in data}
        for field, value in data.items():
            setattr(warehouse, field, value)
        warehouse.full_clean()
        warehouse.save()
        History.objects.log(
            HistoryEvent.WAREHOUSE_UPDATED, user, warehouse,
            details={"before": before, "after": data},
        )
    return warehouse


def _check_can_deactivate(warehouse: Warehouse) -> None:
    """A warehouse with people, goods or open requests stays active."""
    if warehouse.employees.filter(is_active=True).exists():
        raise BusinessRuleError(_(
            "Move or deactivate the employees of this warehouse first."
        ))
    if Stock.objects.filter(warehouse=warehouse, quantity__gt=0).exists():
        raise BusinessRuleError(_("The warehouse still has goods."))
    if Reservation.objects.filter(
        Q(source_warehouse=warehouse) | Q(destination_warehouse=warehouse),
        status__in=(ReservationStatus.PENDING, ReservationStatus.APPROVED),
    ).exists():
        raise BusinessRuleError(_(
            "The warehouse has open reservations."
        ))


def invite_admin(
    owner: CustomUser, company: Company, phone: str
) -> tuple[Invitation, str]:
    """The service owner invites an admin of the company by link."""
    invitation = Invitation(
        company=company, phone=phone, role=Role.ADMIN, created_by=owner
    )
    token = invitation.issue_token()
    invitation.full_clean()
    invitation.save()
    return invitation, token


def create_company(
    owner: CustomUser, name: str, admin_phone: str
) -> tuple[Company, Invitation, str]:
    """Company and the invitation link for its first admin."""
    with transaction.atomic():
        company = Company.objects.create(name=name)
        History.objects.log(HistoryEvent.COMPANY_CREATED, owner, company)
        invitation, token = invite_admin(owner, company, admin_phone)
    return company, invitation, token


def set_company_active(
    owner: CustomUser, company: Company, is_active: bool
) -> Company:
    """Connects or disconnects a company: its people can not log in."""
    with transaction.atomic():
        company = Company.objects.select_for_update().get(pk=company.pk)
        if company.is_active != is_active:
            company.is_active = is_active
            company.save(update_fields=("is_active", "updated_at"))
            History.objects.log(
                HistoryEvent.COMPANY_ACTIVATED if is_active
                else HistoryEvent.COMPANY_DEACTIVATED,
                owner, company,
            )
            if not is_active:
                Invitation.objects.filter(
                    company=company, status=InvitationStatus.PENDING
                ).update(status=InvitationStatus.CANCELLED)
    return company


def set_password(actor: CustomUser, employee: CustomUser, password: str) -> None:
    """
    Temporary password. Old sessions stop working: tokens carry a hash of
    the password (CHECK_REVOKE_TOKEN).
    """
    validate_password(password, employee)
    with transaction.atomic():
        employee.set_password(password)
        employee.save(update_fields=("password", "updated_at"))
        History.objects.log(
            HistoryEvent.USER_PASSWORD_CHANGED, actor, employee
        )
