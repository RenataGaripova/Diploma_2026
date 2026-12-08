# Python modules
from typing import Any

# Django + DRF modules
from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import (
    CharField,
    ChoiceField,
    ModelSerializer,
    Serializer,
    SerializerMethodField,
)
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.choices import HistoryEvent
from apps.abstracts.decorators import validate_serializer_data
from apps.abstracts.serializers import page_serializer
from apps.abstracts.views import paginated
from apps.history.models import History
from apps.users.permissions import IsCompanyAdmin
from apps.users.serializers import EmployeeShortSerializer


class HistorySerializer(ModelSerializer):
    """Who did what and to which object."""

    user = EmployeeShortSerializer(read_only=True)
    event_display = CharField(source="get_event_display", read_only=True)
    target = SerializerMethodField()

    class Meta:
        model = History
        fields = (
            "id", "event", "event_display", "user", "target", "comment",
            "details", "created_at",
        )
        read_only_fields = fields

    def get_target(self, record: History) -> dict[str, Any] | None:
        """The object of the action: kind, id and a readable name."""
        if record.warehouse_id:
            return {"kind": "warehouse", "id": record.warehouse_id,
                    "name": str(record.warehouse)}
        if record.employee_id:
            return {"kind": "employee", "id": record.employee_id,
                    "name": record.employee.full_name}
        if record.product_id:
            return {"kind": "product", "id": record.product_id,
                    "name": record.product.name}
        if record.reservation_id:
            return {"kind": "reservation", "id": record.reservation_id,
                    "name": f"#{record.reservation_id} "
                            f"{record.reservation.product.name}"}
        if record.purchase_request_id:
            return {"kind": "purchase_request",
                    "id": record.purchase_request_id,
                    "name": f"#{record.purchase_request_id}"}
        return None


class HistoryListQuerySerializer(Serializer):
    """?event= filter."""

    event = ChoiceField(choices=HistoryEvent.choices, required=False)


def company_history(request: DRFRequest) -> QuerySet[History]:
    """History of the admin's company."""
    return History.objects.filter(
        company_id=request.user.company_id
    ).select_related(
        "user", "warehouse", "employee", "product", "reservation__product",
        "purchase_request",
    )


class HistoryViewSet(ViewSet):
    """Staff actions of the company (admin)."""

    permission_classes = (IsCompanyAdmin,)
    queryset = History.objects.none()

    @extend_schema(
        summary="History of staff actions",
        parameters=[HistoryListQuerySerializer,
                    OpenApiParameter(name="page", type=int, required=False)],
        responses={200: page_serializer("HistoryPageSerializer",
                                        HistorySerializer)},
    )
    @validate_serializer_data(HistoryListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        records = company_history(request)
        if validated_data.get("event"):
            records = records.filter(event=validated_data["event"])
        return paginated(request, self, records.order_by("-created_at", "-pk"),
                         HistorySerializer)
