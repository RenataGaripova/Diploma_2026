# Python modules
from typing import Any, Optional

# Django + DRF modules
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.contrib.auth.models import update_last_login
from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_404_NOT_FOUND,
)
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.choices import HistoryEvent, InvitationStatus
from apps.abstracts.helpers import error_response
from apps.history.models import History
from apps.users.models import CustomUser, Invitation
from apps.users.permissions import IsCompanyAdmin
from apps.users.throttles import (
    InvitationThrottle,
    LoginPhoneThrottle,
    LoginThrottle,
)
from apps.users.serializers import (
    AccessTokenSerializer,
    CookieTokenRefreshSerializer,
    CurrentUserSerializer,
    DetailSerializer,
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    InvitationLinkSerializer,
    InvitationPreviewSerializer,
    InvitationSerializer,
    InvitationTokenSerializer,
    LoginResponseSerializer,
    LoginSerializer,
)

# Authentication


def set_refresh_cookie(response: DRFResponse, refresh: str) -> None:
    """Puts the refresh token into an HttpOnly cookie."""

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh,
        max_age=int(
            settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
        ),
        path=settings.REFRESH_COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
    )


def delete_refresh_cookie(response: DRFResponse) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite="Strict",
    )


def unauthorized_without_cookie() -> DRFResponse:
    """401 response that also removes a bad refresh cookie."""
    response = error_response(
        _("Session has expired, please log in again."),
        HTTP_401_UNAUTHORIZED,
    )
    delete_refresh_cookie(response)
    return response


class AuthViewSet(ViewSet):
    """Authentication ViewSet."""

    @extend_schema(
        summary="Log in by phone and password",
        description="Returns an access token and the user. "
        "The refresh token is set into an HttpOnly cookie.",
        request=LoginSerializer,
        responses={
            200: LoginResponseSerializer,
            400: OpenApiResponse(
                description="Invalid phone number or password."
            ),
        },
    )
    @action(
        methods=("POST",),
        detail=False,
        permission_classes=(AllowAny,),
        authentication_classes=(),
        throttle_classes=(LoginThrottle, LoginPhoneThrottle),
    )
    def login(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        """Checks the credentials and generates a token pair."""
        serializer = LoginSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            return DRFResponse(serializer.errors, status=HTTP_400_BAD_REQUEST)
        user: CustomUser = serializer.validated_data.get("user")

        refresh = RefreshToken.for_user(user)
        update_last_login(None, user)

        response: DRFResponse = DRFResponse(
            LoginResponseSerializer({
                "access": str(refresh.access_token),
                "user": user,
            }).data
        )
        set_refresh_cookie(response=response, refresh=str(refresh))
        return response

    @extend_schema(
        summary="Get a new access token",
        description="Reads the refresh token from the HttpOnly cookie, "
        "rotates it and returns a new access token.",
        request=None,
        responses={
            200: AccessTokenSerializer,
            401: OpenApiResponse(
                response=DetailSerializer,
                description="No refresh cookie, or it is expired or revoked.",
            ),
        },
    )
    @action(
        methods=("POST",),
        detail=False,
        permission_classes=(AllowAny,),
        authentication_classes=(),
    )
    def refresh(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        """Rotates the refresh cookie and returns a new access token."""
        raw: str | None = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            return unauthorized_without_cookie()

        serializer = CookieTokenRefreshSerializer(data={"refresh": raw})
        if not serializer.is_valid():
            return unauthorized_without_cookie()

        response: DRFResponse = DRFResponse({
            "access": serializer.validated_data["access"]
        })
        set_refresh_cookie(response, serializer.validated_data["refresh"])
        return response

    @extend_schema(
        summary="Log out",
        request=None,
        responses={
            204: OpenApiResponse(
                description="Logged out, the cookie is removed."
            )
        },
    )
    @action(
        methods=("POST",),
        detail=False,
        permission_classes=(AllowAny,),
        authentication_classes=(),
    )
    def logout(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        """Blacklists the refresh token and removes the cookie."""
        raw: str | None = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        response: DRFResponse = DRFResponse(status=HTTP_204_NO_CONTENT)
        delete_refresh_cookie(response=response)
        return response

    @extend_schema(summary="Current user", responses=CurrentUserSerializer)
    @action(
        methods=("GET",),
        detail=False,
    )
    def me(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        """Returns the details about logged-in user."""
        return DRFResponse(CurrentUserSerializer(request.user).data)


# Invitations


class InvitationViewSet(ViewSet):
    """ViewSet handling invitations of employees. Managed by the company admin."""

    INVALID_INVITATION = _("The invitation link is invalid or has expired.")
    INVITATION_NOT_FOUND = _("Invitation not found.")
    NOT_PENDING_INVITATION = _("Only a pending invitation can be changed.")
    PHONE_ALREADY_INVITED = _("This phone already has a pending invitation")

    permission_classes = (IsCompanyAdmin,)
    lookup_value_regex = r"\d+"
    queryset = Invitation.objects.none()

    def find_usable_invitation(
        self, token: str, for_update: bool = False
    ) -> Optional[Invitation]:
        """
        Finds a pending, not expired invitation of an active company.
        Returns None for wrong, expired, used and cancelled links.
        """
        queryset = Invitation.objects.usable().by_token(token)
        if for_update:
            # lock only the invitation: PostgreSQL can not lock the nullable
            # side of the outer join to the warehouse
            queryset = queryset.select_for_update(of=("self",))
        return (
            queryset
            .select_related("company", "warehouse")
            .filter(company__is_active=True)
            .first()
        )

    def build_invite_url(self, request: DRFRequest, token: str) -> str:
        """
        Link to the Angular registration page.

        Without FRONTEND_URL the link uses the host of the current request:
        frontend and API are served from the same origin by nginx.
        """
        path = f"/invite/{token}"
        if settings.FRONTEND_URL:
            return f"{settings.FRONTEND_URL.rstrip('/')}{path}"
        return request.build_absolute_uri(path)

    def get_invitation(
        self, request: DRFRequest, pk: str
    ) -> Optional[Invitation]:
        """Returns an invitation of the admin's company or None."""
        return Invitation.objects.filter(
            company_id=request.user.company_id, pk=pk
        ).first()

    def link_response(
        self,
        request: DRFRequest,
        invitation: Invitation,
        token: str,
        status: int = 200,
    ) -> DRFResponse:
        """Response with the invitation and its one-time link."""
        invitation.invite_url = self.build_invite_url(request, token)
        return DRFResponse(
            InvitationLinkSerializer(invitation).data, status=status
        )

    @extend_schema(
        summary="List invitations of my company",
        parameters=[
            OpenApiParameter(
                name="status", enum=InvitationStatus.values, required=False
            )
        ],
        responses=InvitationSerializer(many=True),
    )
    def list(self, request: DRFRequest) -> DRFResponse:
        """Invitations of the admin's company, newest first."""
        invitations = Invitation.objects.filter(
            company_id=request.user.company_id
        )
        status = request.query_params.get("status")
        if status:
            invitations = invitations.filter(status=status)
        return DRFResponse(InvitationSerializer(invitations, many=True).data)

    @extend_schema(
        summary="Invite an employee",
        description="Returns the invitation with `invite_url`. The link "
        "is shown only in this response: send it to the employee.",
        request=InvitationCreateSerializer,
        responses={
            201: InvitationLinkSerializer,
            400: OpenApiResponse(description="Validation errors by field."),
        },
    )
    def create(self, request: DRFRequest) -> DRFResponse:
        """Creates an invitation and returns its link."""
        serializer = InvitationCreateSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            return DRFResponse(serializer.errors, status=HTTP_400_BAD_REQUEST)

        invitation: Invitation = serializer.validated_data["invitation"]
        try:
            invitation.save()
        except IntegrityError:
            return DRFResponse(
                {"phone": [self.PHONE_ALREADY_INVITED]},
                status=HTTP_400_BAD_REQUEST,
            )
        return self.link_response(
            request,
            invitation,
            serializer.validated_data["token"],
            status=HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Invitation details",
        responses={
            200: InvitationSerializer,
            404: OpenApiResponse(
                response=DetailSerializer, description="Invitation not found."
            ),
        },
    )
    def retrieve(self, request: DRFRequest, pk: str) -> DRFResponse:
        """One invitation of the admin's company."""
        invitation = self.get_invitation(request, pk)
        if invitation is None:
            return error_response(
                self.INVITATION_NOT_FOUND, HTTP_404_NOT_FOUND
            )
        return DRFResponse(InvitationSerializer(invitation).data)

    @extend_schema(
        summary="Send the invitation again",
        description="Generates a new link and restarts the 3-day period. "
        "The previous link stops working.",
        request=None,
        responses={
            200: InvitationLinkSerializer,
            400: OpenApiResponse(
                response=DetailSerializer,
                description="The invitation is not pending.",
            ),
            404: OpenApiResponse(
                response=DetailSerializer, description="Invitation not found."
            ),
        },
    )
    @action(methods=("POST",), detail=True)
    def resend(self, request: DRFRequest, pk: str) -> DRFResponse:
        """Issues a new token for a pending invitation."""
        invitation = self.get_invitation(request, pk)
        if invitation is None:
            return error_response(
                self.INVITATION_NOT_FOUND, HTTP_404_NOT_FOUND
            )
        if invitation.status != InvitationStatus.PENDING:
            return error_response(
                self.NOT_PENDING_INVITATION, HTTP_400_BAD_REQUEST
            )

        token = invitation.issue_token()
        invitation.save(
            update_fields=("token_hash", "expires_at", "updated_at")
        )
        return self.link_response(request, invitation, token)

    @extend_schema(
        summary="Cancel the invitation",
        request=None,
        responses={
            200: InvitationSerializer,
            400: OpenApiResponse(
                response=DetailSerializer,
                description="The invitation is not pending.",
            ),
            404: OpenApiResponse(
                response=DetailSerializer, description="Invitation not found."
            ),
        },
    )
    @action(methods=("POST",), detail=True)
    def cancel(self, request: DRFRequest, pk: str) -> DRFResponse:
        """Cancels a pending invitation, its link stops working."""
        invitation = self.get_invitation(request, pk)
        if invitation is None:
            return error_response(
                self.INVITATION_NOT_FOUND, HTTP_404_NOT_FOUND
            )
        if invitation.status != InvitationStatus.PENDING:
            return error_response(
                self.NOT_PENDING_INVITATION, HTTP_400_BAD_REQUEST
            )

        invitation.status = InvitationStatus.CANCELLED
        invitation.save(update_fields=("status", "updated_at"))
        return DRFResponse(InvitationSerializer(invitation).data)

    @extend_schema(
        summary="Check an invitation link",
        description="Public. Shows company, role and warehouse before "
        "registration.",
        request=InvitationTokenSerializer,
        responses={
            200: InvitationPreviewSerializer,
            400: OpenApiResponse(description="No token in the request."),
            404: OpenApiResponse(
                response=DetailSerializer,
                description="The link is invalid or has expired.",
            ),
        },
    )
    @action(
        methods=("POST",),
        detail=False,
        permission_classes=(AllowAny,),
        authentication_classes=(),
        throttle_classes=(InvitationThrottle,),
    )
    def check(self, request: DRFRequest) -> DRFResponse:
        """Returns invitation details by the link token."""
        serializer = InvitationTokenSerializer(data=request.data)
        if not serializer.is_valid():
            return DRFResponse(serializer.errors, status=HTTP_400_BAD_REQUEST)

        invitation = self.find_usable_invitation(
            serializer.validated_data["token"]
        )
        if invitation is None:
            return error_response(self.INVALID_INVITATION, HTTP_404_NOT_FOUND)
        return DRFResponse(InvitationPreviewSerializer(invitation).data)

    @extend_schema(
        summary="Register by an invitation link",
        description="Public. Creates the account and logs in: returns an "
        "access token, the refresh token is set into an HttpOnly cookie.",
        request=InvitationAcceptSerializer,
        responses={
            201: LoginResponseSerializer,
            400: OpenApiResponse(description="Validation errors by field."),
            404: OpenApiResponse(
                response=DetailSerializer,
                description="The link is invalid or has expired.",
            ),
        },
    )
    @action(
        methods=("POST",),
        detail=False,
        permission_classes=(AllowAny,),
        authentication_classes=(),
        throttle_classes=(InvitationThrottle,),
    )
    def accept(self, request: DRFRequest) -> DRFResponse:
        """Creates the employee from the invitation and logs them in."""
        serializer = InvitationAcceptSerializer(data=request.data)
        if not serializer.is_valid():
            return DRFResponse(serializer.errors, status=HTTP_400_BAD_REQUEST)
        data = serializer.validated_data

        try:
            with transaction.atomic():
                invitation = self.find_usable_invitation(
                    data["token"], for_update=True
                )
                if invitation is None:
                    return error_response(
                        self.INVALID_INVITATION, HTTP_404_NOT_FOUND
                    )
                user = CustomUser.objects.create_user(
                    phone=invitation.phone,
                    first_name=data["first_name"],
                    last_name=data["last_name"],
                    password=data["password"],
                    role=invitation.role,
                    company=invitation.company,
                    warehouse=invitation.warehouse,
                    created_by=invitation.created_by,
                )
                invitation.status = InvitationStatus.ACCEPTED
                invitation.accepted_user = user
                invitation.accepted_at = timezone.now()
                invitation.save(
                    update_fields=(
                        "status",
                        "accepted_user",
                        "accepted_at",
                        "updated_at",
                    )
                )
                History.objects.log(
                    event=HistoryEvent.USER_CREATED,
                    user=invitation.created_by,
                    target=user,
                    details={"invitation_id": invitation.pk},
                )
        except IntegrityError:
            return error_response(self.INVALID_INVITATION, HTTP_404_NOT_FOUND)

        refresh = RefreshToken.for_user(user)
        update_last_login(None, user)
        response = DRFResponse(
            LoginResponseSerializer({
                "access": str(refresh.access_token),
                "user": user,
            }).data,
            status=HTTP_201_CREATED,
        )
        set_refresh_cookie(response, str(refresh))
        return response
