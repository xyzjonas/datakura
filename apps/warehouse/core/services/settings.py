from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

import base64
from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from PIL import Image, UnidentifiedImageError

from apps.warehouse.core.schemas.settings import GlobalSettingsUpdateSchema
from apps.warehouse.core.services.expedition_dates import expedition_date_service
from apps.warehouse.models.customer import Customer
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.models.settings import (
    SUPPORTED_CURRENCIES,
    CurrencyRate,
    GlobalSettings,
)


class MinimumItemValueSource(StrEnum):
    GLOBAL = "global"
    CUSTOMER = "customer"


@dataclass(frozen=True)
class MinimumItemValue:
    value: Decimal
    source: MinimumItemValueSource

    @property
    def explanation(self) -> str:
        origin = (
            "customer override"
            if self.source == MinimumItemValueSource.CUSTOMER
            else "global"
        )
        return f"Minimum item value {self.value.quantize(Decimal('0.01'))} ({origin})"


LOGO_MAX_UPLOAD_BYTES = 2 * 1024 * 1024
LOGO_MAX_PIXELS = 25_000_000
# Pillow format -> file extension
LOGO_FORMATS = {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}


class SettingsService:
    @staticmethod
    def get_settings() -> GlobalSettings:
        return GlobalSettings.load()

    @staticmethod
    @transaction.atomic
    def update_settings(params: GlobalSettingsUpdateSchema) -> GlobalSettings:
        settings = GlobalSettings.load()
        if params.minimum_item_value is not None:
            settings.minimum_item_value = Decimal(str(params.minimum_item_value))
        if params.minimum_markup_percent is not None:
            settings.minimum_markup_percent = Decimal(
                str(params.minimum_markup_percent)
            )
        if params.selling_price_coefficient is not None:
            settings.selling_price_coefficient = Decimal(
                str(params.selling_price_coefficient)
            )
        days_changed = (
            params.default_delivery_days is not None
            and params.default_delivery_days != settings.default_delivery_days
        )
        if params.default_delivery_days is not None:
            settings.default_delivery_days = params.default_delivery_days
        if params.code_sequence is not None:
            settings.code_sequence = params.code_sequence
        if params.auto_print_goods_receipt is not None:
            settings.auto_print_goods_receipt = params.auto_print_goods_receipt
        if (
            params.base_currency is not None
            and params.base_currency != settings.base_currency
        ):
            SettingsService.assert_supported_currency(params.base_currency)
            settings.base_currency = params.base_currency
            # rates are relative to the base currency - the old ones are meaningless
            CurrencyRate.objects.all().delete()
        settings.save()
        if days_changed:
            expedition_date_service.recompute_open_orders()
        for rate in params.exchange_rates or []:
            SettingsService.assert_supported_currency(rate.currency)
            if rate.currency == settings.base_currency:
                raise WarehouseItemBadRequestError(
                    "Base currency has no exchange rate (it is always 1)."
                )
            CurrencyRate.objects.update_or_create(
                currency=rate.currency, defaults={"rate": Decimal(str(rate.rate))}
            )
        return settings

    @staticmethod
    def _validate_logo(upload: UploadedFile) -> tuple[bytes, str]:
        """The raw bytes of a valid PNG/JPEG/GIF/WebP image and its file extension."""
        if upload.size is not None and upload.size > LOGO_MAX_UPLOAD_BYTES:
            raise WarehouseItemBadRequestError("Logo is too large (max 2 MB).")
        content = upload.read()
        try:
            with Image.open(BytesIO(content)) as img:
                if img.width * img.height > LOGO_MAX_PIXELS:
                    raise WarehouseItemBadRequestError("Logo resolution is too high.")
                extension = LOGO_FORMATS.get(img.format or "")
                img.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise WarehouseItemBadRequestError("File is not a valid image.") from exc
        if extension is None:
            raise WarehouseItemBadRequestError(
                "Logo must be a PNG, JPEG, GIF or WebP image."
            )
        return content, extension

    @classmethod
    @transaction.atomic
    def set_logo(cls, upload: UploadedFile) -> GlobalSettings:
        """Stores the uploaded image as THE company logo, replacing the previous one."""
        content, extension = cls._validate_logo(upload)
        settings = GlobalSettings.load()
        if settings.logo:
            settings.logo.delete(save=False)
        # unique name => no stale browser cache after a change
        settings.logo.save(
            f"{uuid4().hex}.{extension}", ContentFile(content), save=False
        )
        settings.save(update_fields=["logo", "changed"])
        return settings

    @staticmethod
    @transaction.atomic
    def remove_logo() -> GlobalSettings:
        settings = GlobalSettings.load()
        if settings.logo:
            settings.logo.delete(save=False)
            settings.logo = None
            settings.save(update_fields=["logo", "changed"])
        return settings

    @staticmethod
    def get_logo_image() -> Image.Image | None:
        """The logo as a loaded PIL image (for labels), None if not uploaded."""
        settings = GlobalSettings.load()
        if not settings.logo:
            return None
        try:
            with settings.logo.open("rb") as handle:
                raw = handle.read()
            image = Image.open(BytesIO(raw))
            image.load()
        except FileNotFoundError, UnidentifiedImageError, OSError:
            return None
        return image

    @staticmethod
    def get_logo_file() -> tuple[bytes, str] | None:
        """The logo as (raw bytes, mime type), None if not uploaded."""
        settings = GlobalSettings.load()
        if not settings.logo:
            return None
        try:
            with settings.logo.open("rb") as handle:
                raw = handle.read()
        except FileNotFoundError:
            return None
        with Image.open(BytesIO(raw)) as img:
            mime = Image.MIME.get(img.format or "", "image/png")
        return raw, mime

    @classmethod
    def get_logo_data_uri(cls) -> str | None:
        """The logo inlined as a data URI (for documents), None if not uploaded."""
        logo = cls.get_logo_file()
        if logo is None:
            return None
        raw, mime = logo
        return f"data:{mime};base64,{base64.b64encode(raw).decode()}"

    @staticmethod
    def assert_supported_currency(currency: str) -> None:
        if currency not in SUPPORTED_CURRENCIES:
            raise WarehouseItemBadRequestError(
                f"Currency '{currency}' is not supported "
                f"(supported: {', '.join(SUPPORTED_CURRENCIES)})."
            )

    @staticmethod
    def get_base_currency() -> str:
        return GlobalSettings.load().base_currency

    @staticmethod
    def resolve_document_currency(
        customer: Customer | None, requested: str | None = None
    ) -> str:
        """Explicit choice > the customer's currency override > the base currency."""
        if requested:
            SettingsService.assert_supported_currency(requested)
            return requested
        if customer is not None and customer.currency:
            return customer.currency
        return SettingsService.get_base_currency()

    @staticmethod
    def resolve_minimum_item_value(
        customer: Customer | None,
    ) -> MinimumItemValue | None:
        """
        Minimum value of a single order item for the customer, or None if no minimum
        applies (turned off for the customer / no positive minimum configured).
        """
        if customer is not None:
            if not customer.minimum_item_value_enabled:
                return None
            if customer.minimum_item_value is not None:
                minimum = Decimal(str(customer.minimum_item_value))
                source = MinimumItemValueSource.CUSTOMER
                return MinimumItemValue(minimum, source) if minimum > 0 else None

        minimum = Decimal(str(GlobalSettings.load().minimum_item_value))
        if minimum <= 0:
            return None
        return MinimumItemValue(minimum, MinimumItemValueSource.GLOBAL)

    @staticmethod
    def apply_minimum_item_value(
        customer: Customer | None, total_price: Decimal
    ) -> Decimal:
        """Round the item total up to the minimum item value (if any applies)"""
        minimum = SettingsService.resolve_minimum_item_value(customer)
        if minimum is None:
            return total_price
        return max(total_price, minimum.value)


settings_service = SettingsService()
