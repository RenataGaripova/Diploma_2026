# Python modules
from datetime import timedelta
from typing import Any, Callable

# Django + DRF modules
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_201_CREATED
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.choices import DeliveryStatus, ReservationStatus
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.serializers import page_serializer
from apps.abstracts.views import paginated, run_service
from apps.reservations import services
from apps.reservations.helpers import held_at, visible_reservations
from apps.reservations.models import Reservation
from apps.reservations.serializers import (
    ReminderAnswerSerializer,
    ReservationCreateSerializer,
    ReservationListQuerySerializer,
    ReservationSerializer,
    ReviewCommentSerializer,
)
from apps.users.models import CustomUser
from apps.users.permissions import (
    IsCompanyEmployee,
    IsSeller,
    IsWarehouseManager,
)

Role = CustomUser.Role

# a request that waits longer than this needs attention
STALE_REQUEST_AGE = timedelta(hours=24)

ReservationPageSerializer = page_serializer(
    "ReservationPageSerializer", ReservationSerializer
)


def needs_attention(user: CustomUser) -> Q:
    """
    Reservations that wait for someone: unanswered reminders, requests
    pending for more than a day, deliveries waiting for this warehouse.
    """
    stale = Q(
        status=ReservationStatus.PENDING,
        created_at__lt=timezone.now() - STALE_REQUEST_AGE,
    )
    unanswered = Q(
        pk__in=Reservation.objects.awaiting_answer().values("pk")
    )
    condition = stale | unanswered
    if user.role == Role.WAREHOUSE_MANAGER:
        condition |= Q(
            status=ReservationStatus.APPROVED,
            source_warehouse_id=user.warehouse_id,
            delivery_status=DeliveryStatus.PENDING,
        ) | Q(
            status=ReservationStatus.APPROVED,
            destination_warehouse_id=user.warehouse_id,
            delivery_status=DeliveryStatus.IN_TRANSIT,
        )
    return condition


class ReservationViewSet(ViewSet):
    """Reservation requests and inter-warehouse transfers."""

    NOT_FOUND_MSG = _("Reservation not found.")

    lookup_value_regex = r"\d+"
    queryset = Reservation.objects.none()

    def get_permissions(self):
        """
        Seller creates and answers reminders; managers review, ship,
        receive, release and write off; every employee reads.
        """
        if self.action in ("create", "answer"):
            return [IsSeller()]
        if self.action in (
            "approve", "reject", "ship", "receive", "release", "write_off"
        ):
            return [IsWarehouseManager()]
        return [IsCompanyEmployee()]

    def respond(self, request: DRFRequest) -> Callable[[Reservation], Any]:
        """Builds the response with the fresh reservation."""

        def build(reservation: Reservation, status: int = 200) -> DRFResponse:
            fresh = visible_reservations(request).get(pk=reservation.pk)
            return DRFResponse(
                ReservationSerializer(
                    fresh, context={"request": request}
                ).data,
                status=status,
            )

        return build

    @extend_schema(
        summary="List reservations",
        description="Seller: own; manager: to or from his warehouse; admin: "
        "all of the company. box=review|held|transfers|attention.",
        parameters=[
            ReservationListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(name="page_size", type=int, required=False),
        ],
        responses={200: ReservationPageSerializer},
    )
    @validate_serializer_data(ReservationListQuerySerializer)
    def list(
        self,
        request: DRFRequest,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Filtered reservations, newest first."""
        user: CustomUser = request.user
        reservations: QuerySet[Reservation] = visible_reservations(request)

        box = validated_data.get("box")
        if box == "review":
            reservations = reservations.filter(
                status=ReservationStatus.PENDING,
                source_warehouse_id=user.warehouse_id,
            )
        elif box == "held":
            reservations = reservations.filter(held_at(user.warehouse_id))
        elif box == "transfers":
            reservations = reservations.exclude(
                delivery_status=DeliveryStatus.NOT_NEEDED
            ).filter(
                Q(status=ReservationStatus.APPROVED)
                | Q(delivery_status=DeliveryStatus.DELIVERED)
            )
        elif box == "attention":
            reservations = reservations.filter(needs_attention(user))

        if validated_data.get("status"):
            reservations = reservations.filter(
                status__in=validated_data["status"]
            )
        if validated_data.get("delivery_status"):
            reservations = reservations.filter(
                delivery_status=validated_data["delivery_status"]
            )
        warehouse = validated_data.get("warehouse")
        if warehouse is not None:
            reservations = reservations.filter(
                Q(source_warehouse=warehouse)
                | Q(destination_warehouse=warehouse)
            )
        search = validated_data.get("search", "").strip()
        if search:
            reservations = reservations.filter(
                Q(product__name__icontains=search)
                | Q(product__sku__icontains=search)
            )
        return paginated(
            request, self,
            reservations.order_by("-created_at", "-pk"),
            ReservationSerializer,
        )

    @extend_schema(
        summary="Reservation details",
        responses={200: ReservationSerializer, 404: OpenApiResponse()},
    )
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def retrieve(
        self, request: DRFRequest, object: Reservation, **kwargs: Any
    ) -> DRFResponse:
        """One reservation."""
        return DRFResponse(
            ReservationSerializer(object, context={"request": request}).data
        )

    @extend_schema(
        summary="Request a reservation (seller)",
        description="The goods are needed in the seller's own warehouse. "
        "If the source is another warehouse, delivery is needed.",
        request=ReservationCreateSerializer,
        responses={201: ReservationSerializer, 400: OpenApiResponse()},
    )
    @validate_serializer_data(ReservationCreateSerializer)
    def create(
        self,
        request: DRFRequest,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Creates a pending request and notifies the source managers."""
        build = self.respond(request)
        return run_service(
            lambda: services.create_reservation(
                user=request.user,
                product=validated_data["product"],
                source_warehouse=validated_data["source_warehouse"],
                quantity=validated_data["quantity"],
                comment=validated_data["comment"],
            ),
            lambda reservation: build(reservation, HTTP_201_CREATED),
        )

    def _manager_action(
        self,
        request: DRFRequest,
        object: Reservation,
        operation: Callable[..., Reservation],
        with_comment: bool = False,
    ) -> DRFResponse:
        """Runs a manager's operation on the reservation."""
        kwargs: dict[str, Any] = {}
        if with_comment:
            serializer = ReviewCommentSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            kwargs["comment"] = serializer.validated_data["comment"].strip()
        return run_service(
            lambda: operation(object.pk, request.user, **kwargs),
            self.respond(request),
        )

    @extend_schema(
        summary="Approve (manager of the source warehouse)",
        description="Moves the quantity into reserve. 400 if not enough "
        "available, 409 if already processed.",
        request=ReviewCommentSerializer,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def approve(self, request: DRFRequest, object: Reservation, **kwargs):
        """Approves the request."""
        return self._manager_action(
            request, object, services.approve, with_comment=True
        )

    @extend_schema(
        summary="Reject (manager of the source warehouse)",
        request=ReviewCommentSerializer,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def reject(self, request: DRFRequest, object: Reservation, **kwargs):
        """Rejects the request."""
        return self._manager_action(
            request, object, services.reject, with_comment=True
        )

    @extend_schema(
        summary="Mark as shipped (manager of the source warehouse)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def ship(self, request: DRFRequest, object: Reservation, **kwargs):
        """Goods leave the source warehouse."""
        return self._manager_action(request, object, services.ship)

    @extend_schema(
        summary="Confirm receipt (manager of the destination warehouse)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def receive(self, request: DRFRequest, object: Reservation, **kwargs):
        """Goods arrive at the destination, still reserved."""
        return self._manager_action(request, object, services.receive)

    @extend_schema(
        summary="Release the reserve (manager of the holding warehouse)",
        request=ReviewCommentSerializer,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def release(self, request: DRFRequest, object: Reservation, **kwargs):
        """The goods become available again."""
        return self._manager_action(
            request, object, services.release, with_comment=True
        )

    @extend_schema(
        summary="Write off the reserve (manager of the holding warehouse)",
        description="The goods left: stock and reserve go down together.",
        request=ReviewCommentSerializer,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="write-off")
    @find_object(visible_reservations, NOT_FOUND_MSG)
    def write_off(self, request: DRFRequest, object: Reservation, **kwargs):
        """Closes the reservation, the goods left the warehouse."""
        return self._manager_action(
            request, object, services.write_off, with_comment=True
        )

    @extend_schema(
        summary="Answer \"is the product still needed?\" (seller)",
        request=ReminderAnswerSerializer,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    @find_object(visible_reservations, NOT_FOUND_MSG)
    @validate_serializer_data(ReminderAnswerSerializer)
    def answer(
        self,
        request: DRFRequest,
        object: Reservation,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Yes: 7 more days; no: the reserve is released."""
        return run_service(
            lambda: services.answer_reminder(
                object.pk, request.user, validated_data["still_needed"]
            ),
            self.respond(request),
        )
