from typing import Annotated, Any, Literal

from ninja import Schema
from pydantic import Field, field_validator, model_validator

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.schemas.document_templates import (
    CatalogFieldSchema,
    DocumentRecordSchema,
    LayoutFieldSchema,
)
from apps.warehouse.models.label_template import LabelGate, LabelTarget

Dpi = Literal[203, 300, 600]
MAX_SECTION_LINES = 6


class LabelPageSchema(Schema):
    """Physical label: size (mm), printer resolution, margin and text alignment.

    All the drawing is computed in printer dots (`mm * dpi / 25.4`), the preview and the
    ZPL come from the very same computation.
    """

    width_mm: Annotated[int, Field(ge=10, le=200)] = 100
    height_mm: Annotated[int, Field(ge=10, le=200)] = 50
    dpi: Dpi = 203
    margin_mm: Annotated[int, Field(ge=0, le=20)] = 3
    align: Literal["left", "center", "right"] = "center"
    # height of the bars of the main line's barcode
    barcode_height_mm: Annotated[int, Field(ge=3, le=60)] = 12


LabelLines = Annotated[list[LayoutFieldSchema], Field(max_length=MAX_SECTION_LINES)]


class LabelLayoutSchema(Schema):
    """The three sections of a label, top to bottom, each a list of lines (may be empty).

    A line of `top` / `bottom` is one line of text - an attribute, a static text or a
    composite (parts chained in a row, no barcode). A line of `middle` is an attribute or
    a static text which may be printed as a Code 128 barcode (`barcode`), with its plain
    value under it (`barcode_text`). `font_size` is in points, `bold` is double-struck.
    Whether it all fits is not enforced - the preview / print only warns.

    `top` / `bottom` may be split in two columns (`top_columns` / `bottom_columns`): then
    `top` / `bottom` is the left column and `top_right` / `bottom_right` the right one,
    each its own list of lines printed side by side.
    """

    page: LabelPageSchema = Field(default_factory=LabelPageSchema)
    top: LabelLines = Field(default_factory=list)
    middle: LabelLines = Field(default_factory=list)
    bottom: LabelLines = Field(default_factory=list)
    top_columns: bool = False
    top_right: LabelLines = Field(default_factory=list)
    bottom_columns: bool = False
    bottom_right: LabelLines = Field(default_factory=list)

    @field_validator("top", "middle", "bottom", mode="before")
    @classmethod
    def _legacy_single_line(cls, value: Any) -> Any:
        """Layouts saved when a section was a single line (or null) still load."""
        if value is None:
            return []
        return [value] if isinstance(value, dict) else value

    @model_validator(mode="after")
    def _line_options(self) -> "LabelLayoutSchema":
        for name in ("top", "bottom"):
            if getattr(self, f"{name}_right") and not getattr(self, f"{name}_columns"):
                raise ValueError(f"'{name}_right' needs '{name}_columns' turned on")
        for name, line in self.lines:
            if name != "middle" and any(leaf.barcode for leaf in line.leaves):
                raise ValueError(
                    f"Only the middle section can have a barcode ('{name}')"
                )
            if name == "middle" and line.is_composite:
                raise ValueError("A line of the middle section is a single value")
            if line.is_composite and any(
                not leaf.text and leaf.key == "logo" for leaf in line.leaves
            ):
                raise ValueError("The logo cannot be part of a composite line")
            if name == "middle" and line.barcode and line.key == "logo":
                raise ValueError("The logo cannot be a barcode")
            if line.direction != "row":
                raise ValueError("A label line is a single row")
        return self

    @property
    def lines(self) -> list[tuple[str, LayoutFieldSchema]]:
        """All the lines, top to bottom (left column first), with the name of their section."""
        return [
            (name, line)
            for name, section in (
                ("top", self.top),
                ("top_right", self.top_right),
                ("middle", self.middle),
                ("bottom", self.bottom),
                ("bottom_right", self.bottom_right),
            )
            for line in section
        ]


class LabelCatalogSchema(Schema):
    fields: list[CatalogFieldSchema]


class LabelTargetSchema(Schema):
    target: LabelTarget
    label: str


class LabelGateSchema(Schema):
    gate: LabelGate
    label: str
    # a label used at the gate is of this kind
    target: LabelTarget
    # the label printed at the gate, None = the built-in default layout
    label_id: int | None = None
    label_name: str | None = None


class LabelTemplateListItemSchema(Schema):
    id: int
    name: str
    target: LabelTarget
    target_label: str
    gate: LabelGate | None
    gate_label: str | None
    printer_code: str | None


class LabelTemplateSchema(LabelTemplateListItemSchema):
    layout: LabelLayoutSchema
    catalog: LabelCatalogSchema


class LabelTemplateCreateSchema(Schema):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    target: LabelTarget
    gate: LabelGate | None = None
    printer_code: str | None = None
    # None => the built-in default layout of the target
    layout: LabelLayoutSchema | None = None


class LabelTemplateUpdateSchema(Schema):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    # None = not used anywhere
    gate: LabelGate | None = None
    # None = the default label printer of the printing user
    printer_code: str | None = None
    layout: LabelLayoutSchema


class LabelItemSchema(Schema):
    index: int
    label: str


class LabelRenderSchema(Schema):
    """Render request: the (possibly unsaved) layout over an item of a real record."""

    record_code: str
    item_index: int
    layout: LabelLayoutSchema | None = None  # None => the saved layout


class LabelPreviewSchema(Schema):
    """What would be printed: the drawing (SVG, 1 unit = 1 printer dot) and the ZPL."""

    svg: str
    zpl: str
    width_dots: int
    height_dots: int
    # problems of the print (text cut, barcode does not fit, ...) - the label still renders
    warnings: list[str]


class GetLabelTargetsResponse(Response[list[LabelTargetSchema]]): ...


class GetLabelGatesResponse(Response[list[LabelGateSchema]]): ...


class GetLabelTemplatesResponse(Response[list[LabelTemplateListItemSchema]]): ...


class GetLabelTemplateResponse(Response[LabelTemplateSchema]): ...


class GetLabelRecordsResponse(Response[list[DocumentRecordSchema]]): ...


class GetLabelItemsResponse(Response[list[LabelItemSchema]]): ...


class GetLabelPreviewResponse(Response[LabelPreviewSchema]): ...
