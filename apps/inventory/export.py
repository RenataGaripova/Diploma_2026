# Python modules
from io import BytesIO

# Django modules
from django.db.models import QuerySet
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

# Project modules
from apps.inventory.models import Stock

XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
COLUMNS = (
    ("Товар", 40),
    ("Артикул", 16),
    ("Склад", 24),
    ("Город", 16),
    ("На складе", 12),
    ("В резерве", 12),
    ("Доступно", 12),
)


def _text(value: str) -> str:
    """Drops control characters Excel forbids (pasted from other programs)."""
    return ILLEGAL_CHARACTERS_RE.sub("", value)


def _number(value):
    """Whole quantities as int, fractional as float: both are numeric cells."""
    return int(value) if value == value.to_integral_value() else float(value)


def stock_workbook(rows: QuerySet[Stock]) -> bytes:
    """
    One sheet "Остатки": product, SKU, warehouse, city, quantity, reserved,
    available. Rows need the `available` annotation of company_stock().
    """
    book = Workbook()
    sheet = book.active
    sheet.title = "Остатки"
    sheet.append([title for title, _ in COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for index, (_, width) in enumerate(COLUMNS):
        sheet.column_dimensions[chr(ord("A") + index)].width = width
    sheet.freeze_panes = "A2"

    for stock in rows:
        sheet.append([
            _text(stock.product.name),
            _text(stock.product.sku),
            _text(stock.warehouse.name),
            _text(stock.warehouse.city),
            _number(stock.quantity),
            _number(stock.reserved_quantity),
            _number(stock.available),
        ])
        # Names typed by users are text, never formulas ("=...").
        for cell in sheet[sheet.max_row][:4]:
            cell.data_type = "s"
    sheet.auto_filter.ref = sheet.dimensions

    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
