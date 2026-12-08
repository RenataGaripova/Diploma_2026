# Python modules
from typing import Any

# Django + DRF modules
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import CharField, Serializer
from rest_framework.throttling import UserRateThrottle
from rest_framework.viewsets import ViewSet
from rest_framework.decorators import action

# Project modules
from apps.abstracts.decorators import validate_serializer_data
from apps.assistant import chat, insights
from apps.users.permissions import IsCompanyEmployee


class AssistantThrottle(UserRateThrottle):
    """The chat may call a paid-per-request AI: limit it per user."""

    scope = "assistant"


class ChatMessageSerializer(Serializer):
    """Question of the employee."""

    message = CharField(max_length=1000)


class AssistantViewSet(ViewSet):
    """Assistant: stock analysis, low-stock warnings, reservations to check."""

    permission_classes = (IsCompanyEmployee,)

    @extend_schema(
        summary="All three analyses at once",
        responses={200: OpenApiResponse(
            description="{low_stock: [...], attention: [...], summary: {...}}"
        )},
    )
    @action(detail=False, methods=["get"])
    def insights(self, request: DRFRequest) -> DRFResponse:
        return DRFResponse({
            "low_stock": insights.low_stock(request),
            "attention": insights.attention(request),
            "summary": insights.stock_summary(request),
        })

    @extend_schema(
        summary="Ask the assistant",
        description="Answers by rules without an AI key; with "
        "SMARTSTOCK_GEMINI_API_KEY the model phrases the answer. `data` "
        "always comes from the server's own analysis.",
        request=ChatMessageSerializer,
        responses={200: OpenApiResponse(
            description="{reply, intent, data, source}"
        )},
    )
    @action(detail=False, methods=["post"],
            throttle_classes=(AssistantThrottle,))
    @validate_serializer_data(ChatMessageSerializer)
    def chat(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        return DRFResponse(chat.answer(request, validated_data["message"]))
