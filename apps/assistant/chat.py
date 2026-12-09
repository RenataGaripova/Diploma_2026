"""
The assistant's chat.

Without an AI key it answers by rules: the question is matched to one of the
analyses by keywords (Russian, Kazakh, English). With SMARTSTOCK_GEMINI_API_KEY
the model chooses the analysis and phrases the answer; the numbers shown in
the interface still come from the analysis itself (`data`).
"""

# Python modules
import re
from typing import Any, Callable

# Django modules
from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext as _
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.assistant import insights, llm

KEYWORDS: dict[str, tuple[str, ...]] = {
    "low_stock": (
        "мало", "заканчива", "законч", "кончает", "низк", "дефицит", "нехват",
        "минимум", "аз ", "азай", "таусыл", "low", "running out", "shortage",
    ),
    "attention": (
        "внимани", "резерв", "напомин", "ждут", "жд", "зависл", "просроч",
        "назар", "брон", "attention", "reserv", "remind", "waiting",
    ),
    "stock_summary": (
        "анализ", "остат", "сводк", "итог", "обзор", "склад", "статист",
        "талда", "қалдық", "analys", "summary", "overview", "stock",
    ),
    "find_product": (
        "есть ли", "сколько", "где ", "найди", "найти", "наличи", "бар ма",
        "қанша", "how many", "find", "where",
    ),
}
STOP_WORDS = {
    "есть", "ли", "сколько", "где", "найди", "найти", "наличие", "наличии",
    "в", "на", "у", "нас", "товар", "товара", "товаров", "бар", "ма", "қанша",
    "how", "many", "find", "where", "is", "the", "of", "a", "?",
}


def detect_intent(message: str) -> str:
    """The first analysis whose keywords appear in the message."""
    text = f" {message.lower()} "
    for intent in ("find_product", "low_stock", "attention", "stock_summary"):
        if any(word in text for word in KEYWORDS[intent]):
            return intent
    return "help"


def stem(word: str) -> str:
    """
    Rough stem, so that "кабели", "кабеля" and "кабель" all find
    "Кабель": the search matches a part of the name, so dropping the
    changing ending is enough. SKUs (with digits) are kept as typed.
    """
    if any(char.isdigit() for char in word) or len(word) <= 4:
        return word
    return word[:-2] if len(word) > 6 else word[:-1]


def product_words(message: str) -> str:
    """The message without question words: what to look for."""
    words = re.findall(r"[\w\-]+", message.lower())
    return " ".join(
        stem(w) for w in words if w not in STOP_WORDS and len(w) > 1
    )


def run_tool(request: DRFRequest, name: str, args: dict[str, Any]) -> Any:
    """Runs one analysis for the current user (also used by the model)."""
    tools: dict[str, Callable[[], Any]] = {
        "low_stock": lambda: insights.low_stock(request),
        "attention": lambda: insights.attention(request),
        "stock_summary": lambda: insights.stock_summary(request),
        "find_product": lambda: insights.find_product(
            request, str(args.get("query", ""))[:100]
        ),
    }
    if name not in tools:
        return {"error": "unknown tool"}
    return tools[name]()


def rule_reply(intent: str, data: Any) -> str:
    """Short text above the data, in the language of the interface."""
    with translation.override(settings.NOTIFICATIONS_LANGUAGE):
        if intent == "low_stock":
            return (
                _("%(count)s products are running low.") % {"count": len(data)}
                if data else _("No products are running low right now.")
            )
        if intent == "attention":
            return (
                _("%(count)s reservations need attention.")
                % {"count": len(data)}
                if data else _("No reservations need attention.")
            )
        if intent == "stock_summary":
            return _("Stock overview: %(products)s products in "
                     "%(warehouses)s warehouses.") % {
                "products": data["products"],
                "warehouses": len(data["warehouses"]),
            }
        if intent == "find_product":
            return (
                _("Found in %(count)s places.") % {"count": len(data)}
                if data else _("Nothing found. Try the SKU or another word.")
            )
        return _(
            "I can show low stock, reservations that need attention, a stock "
            "overview, or where a product is available. Ask, for example: "
            "\"what is running low?\""
        )


def answer(request: DRFRequest, message: str) -> dict[str, Any]:
    """Reply to the employee: text, which analysis, and its data."""
    if llm.is_configured():
        result = llm.answer(request, message, run_tool)
        if result is not None:
            return result
    intent = detect_intent(message)
    data: Any = None
    if intent == "find_product":
        words = product_words(message)
        data = run_tool(request, intent, {"query": words}) if words else []
    elif intent != "help":
        data = run_tool(request, intent, {})
    return {
        "reply": rule_reply(intent, data),
        "intent": intent,
        "data": data,
        "source": "rules",
    }
