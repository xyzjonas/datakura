from typing import Annotated, Literal

from ninja import Schema
from pydantic import Field, model_validator

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.schemas.document_templates import (
    CatalogFieldSchema,
    DocumentRecordSchema,
    LayoutFieldSchema,
)
from apps.warehouse.models.label_template import LabelTarget

Dpi = Literal[203, 300, 600]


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


class LabelLayoutSchema(Schema):
    """The three lines of a label, top to bottom; `None` leaves a line out.

    `top` and `bottom` are one line of text - an attribute, a static text or a composite
    (parts chained in a row, no barcode). `middle` is the main line: an attribute or a
    static text which may be printed as a Code 128 barcode (`barcode`), with its plain
    value under it (`barcode_text`). `font_size` is in points, `bold` is double-struck.
    """

    page: LabelPageSchema = Field(default_factory=LabelPageSchema)
    top: LayoutFieldSchema | None = None
    middle: LayoutFieldSchema | None = None
    bottom: LayoutFieldSchema | None = None

    @model_validator(mode="after")
    def _line_options(self) -> "LabelLayoutSchema":
        for name, line in (("top", self.top), ("bottom", self.bottom)):
            if line is not None and any(leaf.barcode for leaf in line.leaves):
                raise ValueError(f"Only the middle line can be a barcode ('{name}')")
        if self.middle is not None and self.middle.is_composite:
            raise ValueError("The middle line is a single value, not a composite")
        for line in (self.top, self.middle, self.bottom):
            if line is not None and line.direction != "row":
                raise ValueError("A label line is a single row")
        return self

    @property
    def lines(self) -> list[tuple[str, LayoutFieldSchema]]:
        """The lines that are set, top to bottom."""
        return [
            (name, line)
            for name, line in (
                ("top", self.top),
                ("middle", self.middle),
                ("bottom", self.bottom),
            )
            if line is not None
        ]


class LabelCatalogSchema(Schema):
    fields: list[CatalogFieldSchema]


class LabelTargetSchema(Schema):
    target: LabelTarget
    label: str
    # True when the built-in default layout is used (nothing saved)
    is_default: bool


class LabelTemplateSchema(Schema):
    target: LabelTarget
    label: str
    layout: LabelLayoutSchema
    is_default: bool
    catalog: LabelCatalogSchema


class LabelTemplateUpdateSchema(Schema):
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


class GetLabelTemplateResponse(Response[LabelTemplateSchema]): ...


class GetLabelRecordsResponse(Response[list[DocumentRecordSchema]]): ...


class GetLabelItemsResponse(Response[list[LabelItemSchema]]): ...


class GetLabelPreviewResponse(Response[LabelPreviewSchema]): ...
