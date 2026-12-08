# Python modules
import hashlib
import re
import secrets
from datetime import timedelta
from typing import Any

# Django modules
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db.models import (
    PROTECT,
    SET_NULL,
    BooleanField,
    CharField,
    CheckConstraint,
    DateTimeField,
    EmailField,
    ForeignKey,
    Index,
    Q,
    QuerySet,
    TextChoices,
    UniqueConstraint,
)
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.choices import InvitationStatus
from apps.abstracts.models import AbstractBaseModel, CompanyScopedMixin

# Phone is stored normalized: "+" and 10-15 digits
PHONE_VALIDATOR = RegexValidator(
    regex=r"^\+\d{10,15}$",
    message=_("Phone number must be in format +7XXXXXXXXXX"),
)


class CustomUserManager(BaseUserManager):
    """Custom user manager."""

    @classmethod
    def normalize_phone(cls, phone: str) -> str:
        """Brings phone number to +7XXXXXXXXXX format."""
        digits = re.sub(r"\D", "", phone or "")
        if len(digits) == 11 and digits.startswith("8"):
            digits = "7" + digits[1:]
        return f"+{digits}" if digits else ""

    def get_by_natural_key(self, username: str) -> "CustomUser":
        """Finds user by phone regardless of its input format."""
        return super().get_by_natural_key(self.normalize_phone(username))

    def create_user(
        self,
        phone: str,
        first_name: str,
        last_name: str,
        password: str,
        **kwargs: dict[Any, Any],
    ) -> "CustomUser":
        """Creates and saves a User with the given data."""

        if not phone:
            raise ValueError(_("Users must have a phone number"))
        if not first_name:
            raise ValueError(_("Users must have a first name"))
        if not last_name:
            raise ValueError(_("Users must have a last name"))

        email = kwargs.pop("email", None)
        created_user: "CustomUser" = self.model(
            phone=self.normalize_phone(phone),
            email=self.normalize_email(email) if email else None,
            first_name=first_name,
            last_name=last_name,
            **kwargs,
        )
        created_user.set_password(password)
        created_user.save(using=self._db)
        return created_user

    def create_superuser(
        self,
        phone: str,
        first_name: str,
        last_name: str,
        password: str,
        **kwargs: dict[Any, Any],
    ) -> "CustomUser":
        """Creates and saves a Super user (platform admin) with the given data."""

        kwargs.setdefault("is_active", True)
        kwargs.setdefault("is_staff", True)
        kwargs.setdefault("is_superuser", True)
        kwargs.setdefault("role", CustomUser.Role.PLATFORM_ADMIN)

        if kwargs.get("is_active") is not True:
            raise ValueError(_("is_active should be True for superuser"))
        if kwargs.get("is_staff") is not True:
            raise ValueError(_("is_staff should be True for superuser"))
        if kwargs.get("is_superuser") is not True:
            raise ValueError(_("is_superuser should be True for superuser"))
        if kwargs.get("role") != CustomUser.Role.PLATFORM_ADMIN:
            raise ValueError(_("Superuser must have platform admin role"))

        return self.create_user(
            phone=phone,
            first_name=first_name,
            last_name=last_name,
            password=password,
            **kwargs,
        )


class CustomUser(AbstractBaseUser, PermissionsMixin, AbstractBaseModel):
    """
    CustomUser database (table) model.
    """

    class Role(TextChoices):
        """User roles in the system."""

        PLATFORM_ADMIN = "platform_admin", _("Platform admin")
        ADMIN = "admin", _("Company admin")
        WAREHOUSE_MANAGER = "warehouse_manager", _("Warehouse manager")
        SELLER = "seller", _("Seller")

    # Roles that work without a company / without a warehouse
    ROLES_WITHOUT_COMPANY = (Role.PLATFORM_ADMIN,)
    ROLES_WITHOUT_WAREHOUSE = (Role.PLATFORM_ADMIN, Role.ADMIN)

    MAX_PHONE_LENGTH = 16
    MAX_FIRST_NAME_LENGTH = 64
    MAX_LAST_NAME_LENGTH = 64
    MAX_JOB_TITLE_LENGTH = 128
    MAX_EMAIL_LENGTH = 64
    MAX_ROLE_LENGTH = 32
    MAX_PASSWORD_LENGTH = 128

    phone = CharField(
        max_length=MAX_PHONE_LENGTH,
        unique=True,
        validators=[PHONE_VALIDATOR],
        verbose_name=_("Phone"),
    )
    email = EmailField(
        max_length=MAX_EMAIL_LENGTH,
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Email"),
    )
    first_name = CharField(
        max_length=MAX_FIRST_NAME_LENGTH,
        verbose_name=_("First name"),
    )
    last_name = CharField(
        max_length=MAX_LAST_NAME_LENGTH,
        verbose_name=_("Last name"),
    )
    job_title = CharField(
        max_length=MAX_JOB_TITLE_LENGTH,
        blank=True,
        verbose_name=_("Job title"),
    )
    role = CharField(
        max_length=MAX_ROLE_LENGTH,
        choices=Role.choices,
        verbose_name=_("Role"),
    )
    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="users",
        verbose_name=_("Company"),
    )
    warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="employees",
        verbose_name=_("Warehouse"),
    )
    created_by = ForeignKey(
        "self",
        on_delete=SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Created by"),
    )
    is_active = BooleanField(default=True, verbose_name=_("Is user active?"))
    is_staff = BooleanField(default=False, verbose_name=_("Is staff?"))

    objects = CustomUserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        """Meta options for CustomUser model."""

        verbose_name = _("Custom User")
        verbose_name_plural = _("Custom Users")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["company", "role"]),
            Index(fields=["warehouse", "role"]),
        ]
        constraints = [
            # platform admin has no company, everyone else must have one
            CheckConstraint(
                condition=(
                    Q(role="platform_admin", company__isnull=True)
                    | (~Q(role="platform_admin") & Q(company__isnull=False))
                ),
                name="chk_user_company",
            ),
            # warehouse managers and sellers must be bound to a warehouse
            CheckConstraint(
                condition=(
                    Q(role__in=["platform_admin", "admin"])
                    | Q(warehouse__isnull=False)
                ),
                name="chk_user_warehouse",
            ),
            # target of composite foreign keys (user_id, company_id);
            # company is NULL only for the platform admin
            UniqueConstraint(
                fields=["id", "company"],
                name="uq_user_id_company",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"{self.full_name} ({self.phone})"

    @property
    def full_name(self) -> str:
        """Returns last name and first name of the user."""
        return f"{self.last_name} {self.first_name}"

    def clean_fields(self, exclude: Any = None) -> None:
        """Normalizes phone and email before field validators run."""
        self.phone = CustomUser.objects.normalize_phone(self.phone)
        if not self.email:
            self.email = None
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        """Validates role, company and warehouse consistency."""
        super().clean()

        errors: dict[str, str] = {}
        if self.role in self.ROLES_WITHOUT_COMPANY:
            if self.company_id:
                errors["company"] = _(
                    "Platform admin can not belong to a company"
                )
            if self.warehouse_id:
                errors["warehouse"] = _(
                    "Platform admin can not have a warehouse"
                )
        elif not self.company_id:
            errors["company"] = _("Company is required for this role")

        if (
            self.role not in self.ROLES_WITHOUT_WAREHOUSE
            and not self.warehouse_id
        ):
            errors["warehouse"] = _("Warehouse is required for this role")
        # Django has no composite foreign keys, so check tenant isolation here
        if (
            self.warehouse_id
            and self.company_id
            and self.warehouse.company_id != self.company_id
        ):
            errors["warehouse"] = _("Warehouse belongs to another company")

        if errors:
            raise ValidationError(errors)


class InvitationQuerySet(QuerySet):
    """QuerySet with lookups for invitation links."""

    def usable(self) -> "InvitationQuerySet":
        """Returns pending invitations that have not expired yet."""
        return self.filter(
            status=InvitationStatus.PENDING,
            expires_at__gt=timezone.now(),
        )

    def by_token(self, raw_token: str) -> "InvitationQuerySet":
        """Returns the invitation whose stored hash matches the link token."""
        return self.filter(token_hash=Invitation.hash_token(raw_token))


class Invitation(CompanyScopedMixin, AbstractBaseModel):
    """
    Invitation of a new employee to a company.

    The employee registers by a one-time link with a random token.
    Only the SHA-256 hash of the token is stored, so a database leak
    does not give working links. Company, role and warehouse of the new
    user are taken from the invitation, never from the registration form.
    """

    TTL = timedelta(days=3)
    TOKEN_BYTES = 32
    TOKEN_HASH_LENGTH = 64
    MAX_STATUS_LENGTH = 16

    COMPANY_SCOPED_FIELDS = ("warehouse",)

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="invitations",
        verbose_name=_("Company"),
    )
    phone = CharField(
        max_length=CustomUser.MAX_PHONE_LENGTH,
        validators=[PHONE_VALIDATOR],
        verbose_name=_("Phone"),
    )
    role = CharField(
        max_length=CustomUser.MAX_ROLE_LENGTH,
        choices=CustomUser.Role.choices,
        verbose_name=_("Role"),
    )
    warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="invitations",
        verbose_name=_("Warehouse"),
    )
    token_hash = CharField(
        max_length=TOKEN_HASH_LENGTH,
        unique=True,
        editable=False,
        verbose_name=_("Token hash"),
    )
    status = CharField(
        max_length=MAX_STATUS_LENGTH,
        choices=InvitationStatus.choices,
        default=InvitationStatus.PENDING,
        verbose_name=_("Status"),
    )
    expires_at = DateTimeField(verbose_name=_("Expires at"))
    created_by = ForeignKey(
        CustomUser,
        on_delete=PROTECT,
        related_name="sent_invitations",
        verbose_name=_("Created by"),
    )
    # the account registered by this invitation
    accepted_user = ForeignKey(
        CustomUser,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Accepted by"),
    )
    accepted_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Accepted at")
    )

    objects = InvitationQuerySet.as_manager()

    class Meta:
        """Meta options for Invitation model."""

        verbose_name = _("Invitation")
        verbose_name_plural = _("Invitations")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["company", "status"]),
        ]
        constraints = [
            # platform admins are created with createsuperuser only
            CheckConstraint(
                condition=~Q(role="platform_admin"),
                name="chk_invitation_role",
                violation_error_message=_("Platform admin can not be invited"),
            ),
            # same rule as chk_user_warehouse
            CheckConstraint(
                condition=Q(role="admin") | Q(warehouse__isnull=False),
                name="chk_invitation_warehouse",
                violation_error_message=_(
                    "Warehouse is required for this role"
                ),
            ),
            # call issue_token() before saving
            CheckConstraint(
                condition=~Q(token_hash=""),
                name="chk_invitation_token",
            ),
            # accepted <=> the registered user is known
            CheckConstraint(
                condition=(
                    Q(
                        status=InvitationStatus.ACCEPTED,
                        accepted_user__isnull=False,
                        accepted_at__isnull=False,
                    )
                    | (
                        ~Q(status=InvitationStatus.ACCEPTED)
                        & Q(
                            accepted_user__isnull=True,
                            accepted_at__isnull=True,
                        )
                    )
                ),
                name="chk_invitation_accepted",
            ),
            # one active link per phone; to send again, call issue_token()
            UniqueConstraint(
                fields=["phone"],
                condition=Q(status=InvitationStatus.PENDING),
                name="uq_invitation_pending_phone",
                violation_error_message=_(
                    "This phone already has a pending invitation"
                ),
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"{self.phone} ({self.get_role_display()})"

    @staticmethod
    def hash_token(raw_token: str) -> str:
        """Returns SHA-256 hash of the link token."""
        return hashlib.sha256(raw_token.encode()).hexdigest()

    def issue_token(self) -> str:
        """
        Generates a new link token and restarts the expiry period.
        """
        raw_token = secrets.token_urlsafe(self.TOKEN_BYTES)
        self.token_hash = self.hash_token(raw_token)
        self.expires_at = timezone.now() + self.TTL
        return raw_token

    @property
    def is_usable(self) -> bool:
        """Returns True if the link can still be used for registration."""
        return (
            self.status == InvitationStatus.PENDING
            and self.expires_at is not None
            and self.expires_at > timezone.now()
        )

    def clean_fields(self, exclude: Any = None) -> None:
        """Normalizes phone before field validators run."""
        self.phone = CustomUser.objects.normalize_phone(self.phone)
        super().clean_fields(exclude=exclude)

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Normalizes phone even if full_clean() was not called."""
        self.phone = CustomUser.objects.normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        """Validates role, warehouse and that the phone is still free."""
        super().clean()

        errors: dict[str, str] = {}
        if self.role == CustomUser.Role.PLATFORM_ADMIN:
            errors["role"] = _("Platform admin can not be invited")
        elif (
            self.role not in CustomUser.ROLES_WITHOUT_WAREHOUSE
            and not self.warehouse_id
        ):
            errors["warehouse"] = _("Warehouse is required for this role")

        if (
            self.status == InvitationStatus.PENDING
            and self.phone
            and CustomUser.objects.filter(phone=self.phone).exists()
        ):
            errors["phone"] = _("A user with this phone is already registered")

        if errors:
            raise ValidationError(errors)
