# Python modules
from typing import Any

# Django + DRF modules
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    CharField,
    ModelSerializer,
    Serializer,
    ValidationError,
    PrimaryKeyRelatedField,
    ChoiceField,
    SerializerMethodField,
)
from rest_framework_simplejwt.exceptions import (
    AuthenticationFailed,
    TokenError,
)
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

# Project modules
from apps.abstracts.helpers import to_drf_errors
from apps.companies.models import Warehouse
from apps.users.authentication import is_user_allowed
from apps.users.models import CustomUser, Invitation
from apps.users.permissions import Role


class LoginSerializer(Serializer):
    """Class of a Login Serializer. User enters using his phone and password."""

    phone = CharField()
    password = CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates user's credentials."""

        user = authenticate(
            request=self.context.get("request"),
            username=attrs["phone"],
            password=attrs["password"],
        )
        if user is None or not is_user_allowed(user):
            raise ValidationError(
                _("Invalid phone number or password."),
                code="invalid_credentials",
            )
        attrs["user"] = user
        return attrs


class CookieTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh Serializer, that also rejects deactivated users/companies and changed passwords."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """
        Validates user's token.

        simplejwt raises TokenError / AuthenticationFailed, which is_valid()
        does not catch. They are turned into ValidationError, so the view
        only checks is_valid().
        """
        try:
            # expired, malformed or blacklisted token raises TokenError
            token = RefreshToken(attrs["refresh"])
        except TokenError:
            raise ValidationError(
                _("Token is invalid or expired."), code="token_not_valid"
            )

        user = (
            CustomUser.objects
            .select_related("company")
            .filter(id=token.get(api_settings.USER_ID_CLAIM))
            .first()
        )
        if not is_user_allowed(user) or token.get(
            api_settings.REVOKE_TOKEN_CLAIM
        ) != get_md5_hash_password(user.password):
            raise ValidationError(
                _("No active account found."), code="no_active_account"
            )

        try:
            return super().validate(attrs)
        except (TokenError, AuthenticationFailed):
            raise ValidationError(
                _("Token is invalid or expired."), code="token_not_valid"
            )


class UserWarehouseSerializer(ModelSerializer):
    """Warehouse (city) of the logged-in user."""

    class Meta:
        model = Warehouse
        fields = ("id", "name", "city")
        read_only_fields = fields


class CurrentUserSerializer(ModelSerializer):
    """
    Serializer for logged-in user's data.

    The interface shows the company name and hides cities, transfers and
    delivery when the company has only one active warehouse.
    """

    company_name = SerializerMethodField()
    warehouse_detail = UserWarehouseSerializer(
        source="warehouse", read_only=True
    )
    has_multiple_warehouses = SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = (
            "id",
            "phone",
            "email",
            "first_name",
            "last_name",
            "job_title",
            "role",
            "company",
            "company_name",
            "warehouse",
            "warehouse_detail",
            "has_multiple_warehouses",
        )
        read_only_fields = fields

    def get_company_name(self, user: CustomUser) -> str | None:
        """Name of the user's company (None for the platform admin)."""
        return user.company.name if user.company_id else None

    def get_has_multiple_warehouses(self, user: CustomUser) -> bool:
        """True if the company has more than one active warehouse."""
        return bool(user.company_id) and user.company.has_multiple_warehouses


class DetailSerializer(Serializer):
    """Error response with one message (for the API schema)."""

    detail = CharField(read_only=True)


class AccessTokenSerializer(Serializer):
    """Response with an access token."""

    access = CharField(read_only=True)


class LoginResponseSerializer(AccessTokenSerializer):
    """Access token and the logged-in user."""

    user = CurrentUserSerializer(read_only=True)


class InvitationSerializer(ModelSerializer):
    """Basic Invitation serializer class."""

    class Meta:
        model = Invitation
        fields = (
            "id",
            "phone",
            "role",
            "warehouse",
            "status",
            "expires_at",
            "created_by",
            "accepted_user",
            "accepted_at",
            "created_at",
        )
        read_only_fields = fields


class InvitationLinkSerializer(InvitationSerializer):
    """Serializer for invitation together with its link."""

    invite_url = CharField(read_only=True)

    class Meta(InvitationSerializer.Meta):
        fields = InvitationSerializer.Meta.fields + ("invite_url",)
        read_only_fields = fields


class CompanyWarehouseField(PrimaryKeyRelatedField):
    """Custom warehouse field."""

    def get_queryset(self):
        """Returns warehouse that belong to current user's company only."""
        return Warehouse.objects.filter(
            company_id=self.context["request"].user.company_id,
            is_active=True,
        )


class InvitationCreateSerializer(Serializer):
    """
    Serializer for invintations creation.
    Admin invites an employee by phone.
    """

    phone = CharField(max_length=CustomUser.MAX_PHONE_LENGTH)
    role = ChoiceField(choices=Role.choices)
    warehouse = CompanyWarehouseField(
        queryset=Warehouse.objects.all(), required=False, allow_null=True
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Builds the invitation and runs model validation and constraints."""
        user: CustomUser = self.context["request"].user
        invitation = Invitation(
            company_id=user.company_id, created_by=user, **attrs
        )
        token = invitation.issue_token()
        try:
            invitation.full_clean()
        except DjangoValidationError as error:
            raise ValidationError(to_drf_errors(error))
        return {"invitation": invitation, "token": token}


class InvitationTokenSerializer(Serializer):
    """Token from the invitation link."""

    token = CharField(write_only=True)


class InvitationPreviewSerializer(Serializer):
    """What the invited employee sees before registration."""

    company = CharField(source="company.name", read_only=True)
    phone = CharField(read_only=True)
    role = ChoiceField(choices=Role.choices, read_only=True)
    warehouse = CharField(
        source="warehouse.name", read_only=True, allow_null=True
    )
    expires_at = CharField(read_only=True)


class InvitationAcceptSerializer(InvitationTokenSerializer):
    """Registration by an invitation link."""

    first_name = CharField(max_length=CustomUser.MAX_FIRST_NAME_LENGTH)
    last_name = CharField(max_length=CustomUser.MAX_LAST_NAME_LENGTH)
    password = CharField(write_only=True, trim_whitespace=False)
    password_confirm = CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Checks that passwords match and pass AUTH_PASSWORD_VALIDATORS."""
        if attrs["password"] != attrs["password_confirm"]:
            raise ValidationError({
                "password_confirm": _("Passwords do not match.")
            })
        draft_user = CustomUser(
            first_name=attrs["first_name"], last_name=attrs["last_name"]
        )
        try:
            validate_password(attrs["password"], draft_user)
        except DjangoValidationError as error:
            raise ValidationError({"password": list(error.messages)})
        return attrs


class EmployeeShortSerializer(ModelSerializer):
    """Employee shown by full name."""

    full_name = CharField(read_only=True)

    class Meta:
        model = CustomUser
        fields = ("id", "full_name")
        read_only_fields = fields
