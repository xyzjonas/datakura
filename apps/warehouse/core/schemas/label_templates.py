from typing import Annotated, Any, Literal

from ninja import Schema
from pydantic import Field, model_validator

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.schemas.document_templates import (
    CatalogFieldSchema,
    DocumentRecordSchema,
    LayoutFieldSchema,
)
from apps.warehouse.models.label_template import LabelGate, LabelTarget

Dpi = Literal[203, 300, 600]
MAX_SECTION_LINES = 6
MAX_SECTIONS = 10


class LabelPageSchema(Schema):
    """Physical label: size (mm), printer resolution, margin and vertical alignment.

    All the drawing is computed in printer dots (`mm * dpi / 25.4`), the preview and the
    ZPL come from the very same computation.
    """

    width_mm: Annotated[int, Field(ge=10, le=200)] = 100
    height_mm: Annotated[int, Field(ge=10, le=200)] = 50
    dpi: Dpi = 203
    margin_mm: Annotated[int, Field(ge=0, le=20)] = 3
    # where the stack of sections sits: "between" = first at the top margin, last at the
    # bottom one, the free space shared evenly (a single block sits in the middle)
    valign: Literal["top", "middle", "bottom", "between"] = "between"
    # height of the bars of the main line's barcode
    barcode_height_mm: Annotated[int, Field(ge=3, le=60)] = 12


LabelLines = Annotated[list[LayoutFieldSchema], Field(max_length=MAX_SECTION_LINES)]


class LabelSectionSchema(Schema):
    """A row of the label: one or two columns, each a list of lines (may be empty).

    A line is an attribute, a static text, the logo or a composite (parts chained in a
    row, no barcode). A line of a single-column section which is an attribute or a static
    text may be printed as a Code 128 barcode (`barcode`), with its plain value under it
    (`barcode_text`). `font_size` is in points, `bold` is double-struck.
    `align` places the content horizontally; "between" of two columns = the left column
    left-aligned, the right one right-aligned (of a single column = left).
    """

    columns: Annotated[list[LabelLines], Field(min_length=1, max_length=2)] = Field(
        default_factory=lambda: [[]]
    )
    align: Literal["left", "center", "right", "between"] = "center"


class LabelLayoutSchema(Schema):
    """The label: its page and an ordered list of sections, top to bottom.

    Whether it all fits is not enforced - the preview / print only warns.
    """

    page: LabelPageSchema = Field(default_factory=LabelPageSchema)
    sections: Annotated[list[LabelSectionSchema], Field(max_length=MAX_SECTIONS)] = (
        Field(default_factory=list)
    )

    @model_validator(mode="before")
    @classmethod
    def _legacy_layout(cls, data: Any) -> Any:
        """Layouts saved with the fixed top / middle / bottom sections become sections."""
        data = getattr(data, "_obj", data)  # ninja hands over a `DjangoGetter`
        if not isinstance(data, dict) or "sections" in data:
            return data
        if not any(
            key in data
            for key in ("top", "middle", "bottom", "top_columns", "bottom_columns")
        ):
            return data
        page = data.get("page") if isinstance(data.get("page"), dict) else {}
        align = page.get("align") or "center"

        def lines(value: Any) -> list[Any]:
            if value is None:
                return []
            return [value] if isinstance(value, dict) else list(value)

        sections = []
        for name in ("top", "middle", "bottom"):
            left = lines(data.get(name))
            if name != "middle" and data.get(f"{name}_columns"):
                columns = [left, lines(data.get(f"{name}_right"))]
            else:
                columns = [left]
            if any(columns):
                sections.append({"columns": columns, "align": align})
        return {
            **{k: v for k, v in data.items() if k in ("page",)},
            "sections": sections,
        }

    @model_validator(mode="after")
    def _line_options(self) -> "LabelLayoutSchema":
        for index, section in enumerate(self.sections, start=1):
            single = len(section.columns) == 1
            for line in (line for column in section.columns for line in column):
                if any(leaf.barcode for leaf in line.leaves) and not (
                    single and not line.is_composite
                ):
                    raise ValueError(
                        f"A barcode needs a single-column section, not a composite (section {index})"
                    )
                if line.is_composite and any(
                    not leaf.text and leaf.key == "logo" for leaf in line.leaves
                ):
                    raise ValueError("The logo cannot be part of a composite line")
                if line.barcode and line.key == "logo":
                    raise ValueError("The logo cannot be a barcode")
                if line.direction != "row":
                    raise ValueError("A label line is a single row")
        return self

    @property
    def lines(self) -> list[tuple[str, LayoutFieldSchema]]:
        """All the lines, top to bottom (left column first), with the name of their section."""
        return [
            (f"section {index}", line)
            for index, section in enumerate(self.sections, start=1)
            for column in section.columns
            for line in column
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
