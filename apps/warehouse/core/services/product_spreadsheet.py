"""Product master data <-> xlsx: export of the filtered list and the row-by-row import"""

from __future__ import annotations

import io
from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import DatabaseError
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import WriteOnlyCell
from pydantic import ValidationError

from apps.warehouse.core.exceptions import DataImportFailedError
from apps.warehouse.core.schemas.product import (
    ProductCreateOrUpdateSchema,
    ProductSchema,
)
from apps.warehouse.core.schemas.product_spreadsheet import (
    ProductSpreadsheetErrorSchema,
    ProductSpreadsheetResultSchema,
)
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.products import stock_product_service
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.transformation import get_product_by_code
from apps.warehouse.models.product import StockProduct

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ATTRIBUTE_PREFIX = "attr:"
REQUIRED_COLUMNS = ("code", "name", "type", "unit")
TEXT_COLUMNS = (
    "code",
    "name",
    "type",
    "group",
    "unit",
    "currency",
    "customs_declaration_group",
    "norm_type",
    "norm_code",
)
NUMBER_COLUMNS = ("unit_weight", "base_price", "purchase_price")
BOOL_COLUMNS = ("no_discount", "disallow_unpacking")
# order of the exported columns, `attr:*` ones follow right after
EXPORT_COLUMNS = (
    "code",
    "name",
    "type",
    "group",
    "unit",
    "unit_weight",
    "base_price",
    "purchase_price",
    "currency",
    "no_discount",
    "disallow_unpacking",
    "customs_declaration_group",
    "norm_type",
    "norm_code",
)
PRIMARY_BARCODE_COLUMN = "primary_barcode"  # informative only, ignored on import

_TRUE = {"1", "true", "yes", "y", "ano", "a", "x"}
_FALSE = {"", "0", "false", "no", "n", "ne"}


class ProductSpreadsheetError(DataImportFailedError):
    """The file as a whole cannot be processed"""


def _text_cell(ws: Any, value: str | None) -> Any:
    """A text cell - explicit string type, so '=1+1' is never taken for a formula"""
    cell = WriteOnlyCell(ws, value=value or "")
    cell.data_type = "s"
    return cell


class ProductExportService:
    @staticmethod
    def build(products: Iterable[StockProduct]) -> bytes:
        rows = list(products)
        attribute_keys = sorted({key for p in rows for key in (p.attributes or {})})

        wb = Workbook(write_only=True)
        ws = wb.create_sheet("products")
        ws.append(
            [
                *EXPORT_COLUMNS,
                *(f"{ATTRIBUTE_PREFIX}{key}" for key in attribute_keys),
                PRIMARY_BARCODE_COLUMN,
            ]
        )
        for product in rows:
            barcode = product.get_primary_barcode()
            attributes = product.attributes or {}
            ws.append(
                [
                    _text_cell(ws, product.code),
                    _text_cell(ws, product.name),
                    _text_cell(ws, product.type.name),
                    _text_cell(ws, product.group.name if product.group else None),
                    _text_cell(ws, product.unit_of_measure.name),
                    float(product.unit_weight),
                    float(product.base_price),
                    float(product.purchase_price),
                    _text_cell(ws, product.currency),
                    product.no_discount,
                    product.disallow_unpacking,
                    _text_cell(ws, product.customs_declaration_group),
                    _text_cell(ws, product.norm.type if product.norm else None),
                    _text_cell(ws, product.norm.code if product.norm else None),
                    *(_text_cell(ws, attributes.get(key)) for key in attribute_keys),
                    _text_cell(ws, barcode.code if barcode else None),
                ]
            )
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()


class _RowError(Exception):
    pass


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        # Excel stores 1001 as 1001.0
        return str(int(value))
    return str(value).strip()


def _as_number(value: Any, column: str) -> float:
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0
    if isinstance(value, bool):
        raise _RowError(f"{column}: '{value}' is not a number")
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    try:
        number = Decimal(str(value).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation:
        raise _RowError(f"{column}: '{value}' is not a number") from None
    if not number.is_finite():
        raise _RowError(f"{column}: '{value}' is not a number")
    return float(number)


def _as_bool(value: Any, column: str) -> bool:
    if isinstance(value, bool):
        return value
    text = _as_text(value).lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise _RowError(f"{column}: '{value}' is not a yes/no value")


class ProductSpreadsheetImportService:
    def __init__(self, content: bytes):
        self._rows, self._columns = self._read(content)

    @staticmethod
    def validate(content: bytes) -> None:
        """Cheap check for the API - raises when the file is not importable at all"""
        ProductSpreadsheetImportService(content)

    @staticmethod
    def _read(content: bytes) -> tuple[list[tuple[int, Sequence[Any]]], list[str]]:
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.worksheets[0]
            raw: list[tuple[int, Sequence[Any]]] = [
                (number, row)
                for number, row in enumerate(ws.iter_rows(values_only=True), start=1)
            ]
            wb.close()
        except Exception as exc:
            raise ProductSpreadsheetError("Not a valid .xlsx file") from exc

        if not raw:
            raise ProductSpreadsheetError("The sheet is empty - no header row")
        columns = [_as_text(cell).lower() for cell in raw[0][1]]
        missing = [c for c in REQUIRED_COLUMNS if c not in columns]
        if missing:
            raise ProductSpreadsheetError(
                f"Missing required columns: {', '.join(missing)}"
            )
        named = [c for c in columns if c]
        duplicated = sorted({c for c in named if named.count(c) > 1})
        if duplicated:
            raise ProductSpreadsheetError(f"Duplicate columns: {', '.join(duplicated)}")
        rows = [
            (number, row)
            for number, row in raw[1:]
            if any(_as_text(cell) for cell in row)
        ]
        return rows, columns

    @property
    def total(self) -> int:
        return len(self._rows)

    def run(
        self, progress: ImportProgress | None = None
    ) -> ProductSpreadsheetResultSchema:
        progress = progress or ImportProgress()
        result = ProductSpreadsheetResultSchema(
            created=0, updated=0, unchanged=0, failed=0, errors=[]
        )
        progress.begin_stage("products", 1.0)
        progress.set_total(self.total)
        seen: set[str] = set()
        for number, row in self._rows:
            code = ""
            try:
                values = self._values(row)
                code = values["code"]
                if code in seen:
                    raise _RowError(f"duplicate code '{code}' in the sheet")
                seen.add(code)
                outcome = self._import_row(values)
                setattr(result, outcome, getattr(result, outcome) + 1)
            except Exception as exc:
                result.failed += 1
                result.errors.append(
                    ProductSpreadsheetErrorSchema(
                        row=number, code=code, message=self._message(exc)
                    )
                )
            progress.advance()
        progress.end_stage()
        progress.finish()
        return result

    @staticmethod
    def _message(exc: Exception) -> str:
        if isinstance(exc, ValidationError):
            return "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
                for e in exc.errors()
            )
        if isinstance(exc, (_RowError, DatabaseError)) or str(exc):
            return str(exc)
        return type(exc).__name__

    def _values(self, row: Sequence[Any]) -> dict[str, Any]:
        cells = dict(zip(self._columns, row))
        values: dict[str, Any] = {}
        for column in TEXT_COLUMNS:
            values[column] = _as_text(cells.get(column))
        for column in NUMBER_COLUMNS:
            number = _as_number(cells.get(column), column)
            if number < 0:
                raise _RowError(f"{column}: must not be negative")
            values[column] = number
        for column in BOOL_COLUMNS:
            values[column] = _as_bool(cells.get(column), column)
        values["attributes"] = {
            column[len(ATTRIBUTE_PREFIX) :].strip(): _as_text(cells[column])
            for column in self._columns
            if column.startswith(ATTRIBUTE_PREFIX)
            and column in cells
            and column != ATTRIBUTE_PREFIX
        }
        for column in REQUIRED_COLUMNS:
            if not values[column]:
                raise _RowError(f"{column}: is required")
        return values

    @staticmethod
    def _params(
        values: dict[str, Any], current: ProductCreateOrUpdateSchema | None
    ) -> ProductCreateOrUpdateSchema:
        # attribute columns only touch their own keys, a blank cell drops the key
        attributes = dict(current.attributes) if current else {}
        for key, value in values["attributes"].items():
            if value:
                attributes[key] = value
            else:
                attributes.pop(key, None)
        blank_to_none = (
            "group",
            "currency",
            "customs_declaration_group",
            "norm_type",
            "norm_code",
        )
        fields = {
            key: (value or None) if key in blank_to_none else value
            for key, value in values.items()
            if key != "attributes"
        }
        return ProductCreateOrUpdateSchema.model_validate(
            {**fields, "attributes": attributes}
        )

    def _import_row(self, values: dict[str, Any]) -> str:
        code = values["code"]
        existing = (
            get_product_by_code(code)
            if StockProduct.objects.filter(code=code).exists()
            else None
        )
        current = self._as_params(existing) if existing else None
        params = self._params(values, current)
        if current is None:
            stock_product_service.create_product(params)
            return "created"
        if self._comparable(params) == self._comparable(current):
            return "unchanged"
        stock_product_service.update_product(code, params)
        return "updated"

    @staticmethod
    def _as_params(product: ProductSchema) -> ProductCreateOrUpdateSchema:
        return ProductCreateOrUpdateSchema(
            name=product.name,
            code=product.code,
            type=product.type,
            unit=product.unit,
            group=product.group,
            unit_weight=product.unit_weight,
            base_price=product.base_price,
            purchase_price=product.purchase_price or 0,
            no_discount=bool(product.no_discount),
            disallow_unpacking=product.disallow_unpacking,
            currency=product.currency,
            customs_declaration_group=product.customs_declaration_group,
            norm_type=product.norm.type if product.norm else None,
            norm_code=product.norm.code if product.norm else None,
            attributes=product.attributes,
        )

    @staticmethod
    def _comparable(params: ProductCreateOrUpdateSchema) -> dict[str, Any]:
        data = params.model_dump()
        for field in NUMBER_COLUMNS:
            data[field] = round(data[field], 2)
        data["currency"] = data["currency"] or settings_service.get_base_currency()
        data["group"] = data["group"] or None
        return data
