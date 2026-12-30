import re
from typing import Annotated, Literal

from ninja import Schema
from pydantic import Field, field_validator, model_validator

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.services.document_fonts import DEFAULT_FONT, FONTS
from apps.warehouse.models.document_template import DocumentTarget

MAX_LOGO_LENGTH = 700_000  # chars of the base64 data URL
_LOGO_RE = re.compile(r"^data:image/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$")


def _checked_image(value: str | None, what: str) -> str | None:
    """An uploaded image: a small PNG / JPEG / GIF / WebP data URL (or nothing)."""
    if value is None:
        return None
    if len(value) > MAX_LOGO_LENGTH:
        raise ValueError(f"{what} is too large")
    if not _LOGO_RE.match(value):
        raise ValueError(f"{what} must be a PNG, JPEG, GIF or WebP image")
    return value


Label = Annotated[str, Field(max_length=100)]


FontSize = Annotated[int, Field(ge=6, le=72)]
QrSize = Annotated[int, Field(ge=40, le=400)]


class _FieldBase(Schema):
    """What can be set on every printed value (single, static text or a composite part).

    `key` names a catalog attribute, `text` is a static text. `label` is the caption,
    hidden when `show_label` is off (or empty). `barcode` prints the value as a Code 128
    barcode, `barcode_text` adds the plain value under it. `font_size` (px) scales the
    text and the barcode alike; empty = the surrounding size.
    """

    key: str = ""
    text: Annotated[str, Field(max_length=200)] = ""
    label: Label = ""
    show_label: bool = True
    barcode: bool = False
    barcode_text: bool = False
    font_size: FontSize | None = None
    qr_size: QrSize | None = None  # px, QR attributes only; empty = default
    bold: bool = False
    muted: bool = False


class LayoutPartSchema(_FieldBase):
    """A single attribute or a static text - also the building block of a composite."""

    @model_validator(mode="after")
    def _key_or_text(self) -> "LayoutPartSchema":
        if bool(self.key) == bool(self.text):
            raise ValueError("A value is either an attribute (key) or a static text")
        return self


class LayoutFieldSchema(_FieldBase):
    """One printed line: a single attribute, a static text or a composite.

    Composite: `parts` are chained (`direction` row = one line joined by `separator`,
    column = one under another); each part has all the options of a single attribute.
    The options set on the composite itself are the defaults of its parts (size, bold,
    muted) and its caption - the barcode is chosen per part.
    """

    parts: list[LayoutPartSchema] = Field(default_factory=list, max_length=10)
    direction: Literal["row", "column"] = "row"
    separator: Annotated[str, Field(max_length=10)] = ", "
    # row styling (header sections, party rows and summaries; not table columns)
    underline: bool = False
    margin_bottom: Annotated[int, Field(ge=0, le=100)] = 0

    @property
    def is_composite(self) -> bool:
        return bool(self.parts)

    @property
    def leaves(self) -> list[LayoutPartSchema]:
        if self.parts:
            return self.parts
        return [LayoutPartSchema.model_validate(self.model_dump(exclude={"parts"}))]

    @model_validator(mode="after")
    def _single_or_composite(self) -> "LayoutFieldSchema":
        if self.parts:
            if self.key or self.text or self.barcode or self.barcode_text:
                raise ValueError("A composite has no key, text or barcode of its own")
        elif bool(self.key) == bool(self.text):
            raise ValueError("A value is either an attribute (key) or a static text")
        return self


class HeaderBlockSchema(Schema):
    title: Label = ""
    # printed instead of `title` when the document spans 2+ orders (invoice only)
    title_multi: Label = ""
    # append the document code to the title ("Objednávka OP123456")
    show_code_in_title: bool = False
    # print the page logo in the title row, right edge (needs an uploaded logo)
    logo_top_right: bool = False
    # swap the title row: logo left, title right (only with a logo in the row)
    logo_left: bool = False
    # full content width rule under the title row
    title_border: bool = False
    # three sections side by side, each a list of attributes (one per line)
    left: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)
    middle: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)
    right: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)
    # one row printed at the top of every page but the first (PDF only)
    page_header: list[LayoutFieldSchema] = Field(default_factory=list, max_length=5)


class PaginationSchema(Schema):
    """Page number printed in a corner of every page of the PDF."""

    enabled: bool = False
    position: Literal[
        "top-left",
        "top-center",
        "top-right",
        "bottom-left",
        "bottom-center",
        "bottom-right",
    ] = "bottom-right"


class PartyBlockSchema(Schema):
    enabled: bool = True
    fields: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)


class OrderHeaderBlockSchema(Schema):
    """Row printed before the items of each order (invoice only, ignored elsewhere)."""

    enabled: bool = False
    fields: list[LayoutFieldSchema] = Field(default_factory=list, max_length=10)
    align: Literal["left", "right", "between"] = "left"


class ItemsBlockSchema(Schema):
    enabled: bool = True
    columns: list[LayoutFieldSchema] = Field(default_factory=list, max_length=12)
    summaries: list[LayoutFieldSchema] = Field(default_factory=list, max_length=10)
    order_header: OrderHeaderBlockSchema = Field(default_factory=OrderHeaderBlockSchema)
    # VAT recap table per tax rate below the items (invoice only, ignored elsewhere)
    tax_summary: bool = False


class PageSchema(Schema):
    """Page-wide settings: margins in px (0 = no margin), font and the logo image.

    The logo is printed wherever the `logo` attribute is picked (nowhere by default).
    The signature / stamp image belongs to the document alone (see `SignatureBlockSchema`).
    """

    margin_top: Annotated[int, Field(ge=0, le=200)] = 30
    margin_right: Annotated[int, Field(ge=0, le=200)] = 30
    margin_bottom: Annotated[int, Field(ge=0, le=200)] = 30
    margin_left: Annotated[int, Field(ge=0, le=200)] = 30
    font: str = DEFAULT_FONT
    # px, the text size wherever no `font_size` is set
    font_size: FontSize = 11
    # PNG / JPEG / GIF / WebP as a base64 data URL (nothing is fetched while printing)
    logo: str | None = None
    # the signature / stamp image, same format as the logo - never shared between documents
    signature: str | None = None

    @field_validator("font")
    @classmethod
    def _known_font(cls, value: str) -> str:
        if value not in FONTS:
            raise ValueError(f"Unknown font '{value}'")
        return value

    @field_validator("logo")
    @classmethod
    def _logo_is_small_data_url(cls, value: str | None) -> str | None:
        return _checked_image(value, "Logo")

    @field_validator("signature")
    @classmethod
    def _signature_is_small_data_url(cls, value: str | None) -> str | None:
        return _checked_image(value, "Signature")


class FooterBlockSchema(Schema):
    """Footer text with basic formatting: **bold**, *italic*, __underline__."""

    enabled: bool = False
    text: Annotated[str, Field(max_length=1000)] = ""


class ShipToBlockSchema(Schema):
    """Ship-to address and contact above the footer (outgoing documents only)."""

    enabled: bool = False


class WhenWhereBlockSchema(Schema):
    """One line "<place>, <date of the print>" (report documents only)."""

    enabled: bool = False
    place: Annotated[str, Field(max_length=200)] = ""
    align: Literal["left", "middle", "right"] = "left"


class ReportBlockSchema(Schema):
    """Section printed per item (report documents only): attributes in three columns
    like the header, followed by the item's inspection table as it was entered."""

    left: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)
    middle: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)
    right: list[LayoutFieldSchema] = Field(default_factory=list, max_length=20)


class SignatureBlockSchema(Schema):
    """Signature / stamp (`page.signature`) and the signee under it, right-aligned,
    printed after the last report section (report documents only)."""

    enabled: bool = False
    signee: Annotated[str, Field(max_length=200)] = ""


class TextBlockSchema(Schema):
    """Rich text (**bold**, *italic*, __underline__) with `{{placeholders}}` of the
    record (declaration of conformity only)."""

    enabled: bool = False
    text: Annotated[str, Field(max_length=5000)] = ""
    align: Literal["left", "middle", "right"] = "left"


class DocumentLayoutSchema(Schema):
    """The customisable parts of a document - the base template places them."""

    header: HeaderBlockSchema = Field(default_factory=HeaderBlockSchema)
    customer: PartyBlockSchema = Field(default_factory=PartyBlockSchema)
    supplier: PartyBlockSchema = Field(default_factory=PartyBlockSchema)
    items: ItemsBlockSchema = Field(default_factory=ItemsBlockSchema)
    ship_to: ShipToBlockSchema = Field(default_factory=ShipToBlockSchema)
    footer: FooterBlockSchema = Field(default_factory=FooterBlockSchema)
    pagination: PaginationSchema = Field(default_factory=PaginationSchema)
    page: PageSchema = Field(default_factory=PageSchema)
    when_where: WhenWhereBlockSchema = Field(default_factory=WhenWhereBlockSchema)
    report: ReportBlockSchema = Field(default_factory=ReportBlockSchema)
    signature: SignatureBlockSchema = Field(default_factory=SignatureBlockSchema)
    text_top: TextBlockSchema = Field(default_factory=TextBlockSchema)
    text_bottom: TextBlockSchema = Field(default_factory=TextBlockSchema)


class CatalogFieldSchema(Schema):
    """An attribute the admin may pick, with its default caption."""

    key: str
    label: str
    is_qr: bool = False


class DocumentCatalogSchema(Schema):
    """Attributes available per block of one document kind."""

    header_fields: list[CatalogFieldSchema]
    supplier_fields: list[CatalogFieldSchema]
    # supplier's + the selected contact person's (only where the document has one)
    customer_fields: list[CatalogFieldSchema]
    item_columns: list[CatalogFieldSchema]
    summaries: list[CatalogFieldSchema]
    # per-order header row of the items table (empty = the document has none)
    order_header_fields: list[CatalogFieldSchema] = Field(default_factory=list)
    # the document may print the VAT recap table (`items.tax_summary`; invoices and credit notes)
    has_tax_summary: bool = False
    # the document may print the ship-to block (`ship_to`; delivery note and výdejka)
    has_ship_to: bool = False
    # attributes of a report section (empty = not a report document)
    report_fields: list[CatalogFieldSchema] = Field(default_factory=list)
    # `{{placeholders}}` of the text blocks (empty = the document has no text blocks)
    text_placeholders: list[CatalogFieldSchema] = Field(default_factory=list)
    fonts: list[CatalogFieldSchema]


class DocumentTargetSchema(Schema):
    target: DocumentTarget
    label: str
    # True when the built-in default layout is used (nothing saved)
    is_default: bool


class DocumentTemplateSchema(Schema):
    target: DocumentTarget
    label: str
    layout: DocumentLayoutSchema
    is_default: bool
    catalog: DocumentCatalogSchema


class DocumentPageSettingsSchema(Schema):
    """Page-wide settings shared by all the documents (font, margins, logo, numbering)."""

    page: PageSchema
    pagination: PaginationSchema


class DocumentTemplateUpdateSchema(Schema):
    layout: DocumentLayoutSchema


class DocumentRecordSchema(Schema):
    code: str
    label: str


class DocumentRenderSchema(Schema):
    """Render request: the (possibly unsaved) layout over a real record."""

    record_code: str
    layout: DocumentLayoutSchema | None = None  # None => the saved layout


class GetDocumentTargetsResponse(Response[list[DocumentTargetSchema]]): ...


class GetDocumentTemplateResponse(Response[DocumentTemplateSchema]): ...


class ApplyPageSettingsResponse(Response[list[DocumentTargetSchema]]): ...


class PreviewDocumentTemplatesImportResponse(Response[list[DocumentTargetSchema]]): ...


class ImportDocumentTemplatesResponse(Response[list[DocumentTargetSchema]]): ...


class GetDocumentRecordsResponse(Response[list[DocumentRecordSchema]]): ...


class GetDocumentPreviewResponse(Response[str]): ...
