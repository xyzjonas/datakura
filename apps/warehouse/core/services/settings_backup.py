"""
Export / import of the complete app configuration as one versioned JSON file.

Table driven: every plain settings table is a `Section` (model, natural key, fields,
foreign keys by natural key). Import is an upsert by natural key and never deletes.
The preview runs the very same code as the import and rolls the transaction back.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from pydantic import ValidationError as PydanticValidationError

from apps.warehouse.core.exceptions import ApiBaseException, InvalidSettingsBackupError
from apps.warehouse.core.schemas.settings_backup import (
    SETTINGS_BACKUP_FORMAT_VERSION,
    SettingsBackupBundleSchema,
    SettingsBackupSectionSummarySchema,
    SettingsBackupSummarySchema,
)
from apps.warehouse.core.schemas.snapshot_schedule import (
    SnapshotScheduleCreateOrUpdateSchema,
)
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.services.snapshot_schedules import SnapshotSchedulesService
from apps.warehouse.models.currency import CURRENCY_CHOICES  # noqa: F401
from apps.warehouse.models.document_template import DocumentTemplate
from apps.warehouse.models.label_template import LabelTemplate
from apps.warehouse.models.orders import BankAccount, InvoicePaymentMethod
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.printer import Printer
from apps.warehouse.models.product import (
    Norm,
    PriceGroup,
    ProductGroup,
    ProductType,
    UnitOfMeasure,
)
from apps.warehouse.models.customer import CustomerGroup
from apps.warehouse.models.settings import (
    CurrencyRate,
    EmailAccount,
    EmailTemplate,
    GlobalSettings,
)
from apps.warehouse.models.shipping import UNKNOWN_SHIPPING_TYPE_ID, ShippingType
from apps.warehouse.models.warehouse import Warehouse, WarehouseLocation

SCHEDULES_KEY = "snapshot_schedules"
LOGO_FIELD = "logo"
_SCHEDULE_FIELDS = ("name", "enabled", "mode", "day_of_month", "hour", "minute")


@dataclass(frozen=True)
class Section:
    key: str
    model: type[models.Model]
    natural_key: tuple[str, ...]
    fields: tuple[str, ...]
    # foreign key field -> field of the target model it is referenced by
    refs: dict[str, str] = field(default_factory=dict)
    # exactly one row with pk=1 (exported as an object, not a list)
    singleton: bool = False
    # extra queryset filter applied on export
    exclude_pk: int | None = None

    def ref_model(self, name: str) -> type[models.Model]:
        return self.model._meta.get_field(name).related_model  # type: ignore[return-value]


SECTIONS: tuple[Section, ...] = (
    Section(
        "global_settings",
        GlobalSettings,
        ("pk",),
        (
            "minimum_item_value",
            "minimum_markup_percent",
            "selling_price_coefficient",
            "default_delivery_days",
            "code_sequence",
            "base_currency",
            "auto_print_goods_receipt",
        ),
        singleton=True,
    ),
    Section("currency_rates", CurrencyRate, ("currency",), ("rate",)),
    Section(
        "units_of_measure",
        UnitOfMeasure,
        ("name",),
        ("amount_of_base_uom", "base_uom"),
        refs={"base_uom": "name"},
    ),
    Section(
        "package_types",
        PackageType,
        ("name",),
        ("description", "amount", "unit_of_measure"),
        refs={"unit_of_measure": "name"},
    ),
    Section(
        "product_types",
        ProductType,
        ("name",),
        ("non_physical", "tax_rate", "analytical_account"),
    ),
    Section(
        "product_groups", ProductGroup, ("name",), ("parent",), refs={"parent": "name"}
    ),
    Section(
        "price_groups",
        PriceGroup,
        ("code",),
        ("name", "discount_percent", "is_active"),
    ),
    Section("norms", Norm, ("type", "code"), ()),
    Section("customer_groups", CustomerGroup, ("code",), ("name",)),
    Section(
        "bank_accounts",
        BankAccount,
        ("name",),
        (
            "account_number",
            "iban",
            "bank_code",
            "bank_name",
            "swift",
            "currency",
            "note",
        ),
    ),
    Section(
        "invoice_payment_methods",
        InvoicePaymentMethod,
        ("name",),
        ("bank_account",),
        refs={"bank_account": "name"},
    ),
    Section(
        "shipping_types",
        ShippingType,
        ("name",),
        ("is_personal_pickup", "delivery_days"),
        exclude_pk=UNKNOWN_SHIPPING_TYPE_ID,
    ),
    Section("warehouses", Warehouse, ("name",), ("description",)),
    Section(
        "warehouse_locations",
        WarehouseLocation,
        ("code",),
        ("is_putaway", "code_alias", "warehouse"),
        refs={"warehouse": "name"},
    ),
    Section(
        "printers",
        Printer,
        ("code",),
        (
            "description",
            "ip",
            "port",
            "dpi",
            "printer_type",
            "protocol",
            "queue",
            "defaults",
        ),
    ),
    Section("document_templates", DocumentTemplate, ("target",), ("layout",)),
    Section(
        "label_templates",
        LabelTemplate,
        ("name",),
        ("target", "gate", "layout", "printer"),
        refs={"printer": "code"},
    ),
    # the password is a secret: never exported, never imported
    Section(
        "email_accounts",
        EmailAccount,
        ("name",),
        (
            "host",
            "port",
            "username",
            "security",
            "timeout",
            "from_email",
            "from_name",
            "reply_to",
            "is_default",
        ),
    ),
    Section(
        "email_templates",
        EmailTemplate,
        ("gate",),
        ("enabled", "subject", "body", "body_is_html", "account"),
        refs={"account": "name"},
    ),
)
SECTION_KEYS = [s.key for s in SECTIONS] + [SCHEDULES_KEY]


def _bad(message: str) -> InvalidSettingsBackupError:
    return InvalidSettingsBackupError(message)


def _plain(value: Any) -> Any:
    return format(value, "f") if isinstance(value, Decimal) else value


@dataclass
class _Counter:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


class SettingsBackupService:
    # ---- export -------------------------------------------------------------

    @staticmethod
    def _export_row(section: Section, obj: models.Model) -> dict[str, Any]:
        row: dict[str, Any] = {}
        for name in section.natural_key:
            row[name] = _plain(getattr(obj, name))
        for name in section.fields:
            if name in section.refs:
                target = getattr(obj, name)
                row[name] = getattr(target, section.refs[name]) if target else None
            else:
                row[name] = _plain(getattr(obj, name))
        return row

    @classmethod
    def _export_section(cls, section: Section) -> Any:
        if section.singleton:
            obj = section.model._default_manager.get_or_create(pk=1)[0]
            row = cls._export_row(section, obj)
            row.pop("pk")
            if isinstance(obj, GlobalSettings):
                row[LOGO_FIELD] = cls._export_logo(obj)
            return row
        queryset = section.model._default_manager.all().order_by("pk")
        if section.exclude_pk is not None:
            queryset = queryset.exclude(pk=section.exclude_pk)
        rows = []
        for obj in queryset:
            row = cls._export_row(section, obj)
            if section.model is Norm:
                row["equivalents"] = [
                    {"type": n.type, "code": n.code}
                    for n in obj.equivalents.order_by("type", "code")  # type: ignore[attr-defined]
                ]
            rows.append(row)
        return rows

    @staticmethod
    def _export_logo(settings: GlobalSettings) -> dict[str, str] | None:
        if not settings.logo:
            return None
        with settings.logo.open("rb") as handle:
            content = handle.read()
        return {
            "filename": (settings.logo.name or "logo").rsplit("/", 1)[-1],
            "content_base64": base64.b64encode(content).decode("ascii"),
        }

    @classmethod
    def export_bundle(
        cls, progress: ImportProgress | None = None
    ) -> SettingsBackupBundleSchema:
        """The whole configuration, `progress` (optional) advances per section"""
        if progress:
            progress.set_total(len(SECTIONS) + 1)
        sections: dict[str, Any] = {}
        for section in SECTIONS:
            sections[section.key] = cls._export_section(section)
            if progress:
                progress.advance()
        sections[SCHEDULES_KEY] = [
            {name: _plain_enum(getattr(s, name)) for name in _SCHEDULE_FIELDS}
            for s in SnapshotSchedulesService.list_schedules()
        ]
        if progress:
            progress.advance()
        return SettingsBackupBundleSchema(
            format_version=SETTINGS_BACKUP_FORMAT_VERSION,
            exported_at=timezone.now(),
            sections=sections,
        )

    # ---- parsing ------------------------------------------------------------

    @staticmethod
    def parse(raw: bytes) -> SettingsBackupBundleSchema:
        try:
            data = json.loads(raw)
        except ValueError, UnicodeDecodeError:
            raise _bad("File is not valid JSON.") from None
        if not isinstance(data, dict):
            raise _bad("File is not a settings backup.")
        version = data.get("format_version")
        if version != SETTINGS_BACKUP_FORMAT_VERSION:
            raise _bad(f"Unsupported backup format version: {version!r}.")
        try:
            return SettingsBackupBundleSchema.model_validate(data)
        except PydanticValidationError:
            raise _bad("File is not a settings backup.") from None

    # ---- import -------------------------------------------------------------

    @classmethod
    def preview(cls, bundle: SettingsBackupBundleSchema) -> SettingsBackupSummarySchema:
        """What an import would do - nothing is written"""
        return cls._run(bundle, dry_run=True)

    @classmethod
    def apply(
        cls,
        bundle: SettingsBackupBundleSchema,
        progress: ImportProgress | None = None,
    ) -> SettingsBackupSummarySchema:
        """Imports the bundle, all or nothing"""
        return cls._run(bundle, dry_run=False, progress=progress)

    @classmethod
    def _run(
        cls,
        bundle: SettingsBackupBundleSchema,
        *,
        dry_run: bool,
        progress: ImportProgress | None = None,
    ) -> SettingsBackupSummarySchema:
        warnings: list[str] = []
        summaries: list[SettingsBackupSectionSummarySchema] = []
        for key in bundle.sections:
            if key not in SECTION_KEYS:
                warnings.append(f"Unknown section '{key}' ignored.")
        if progress:
            progress.set_total(len(SECTIONS) + 1)
        try:
            with transaction.atomic():
                for section in SECTIONS:
                    if section.key in bundle.sections:
                        counter = cls._import_section(
                            section, bundle.sections[section.key], warnings, dry_run
                        )
                        summaries.append(cls._summary(section.key, counter))
                    if progress:
                        progress.advance()
                if SCHEDULES_KEY in bundle.sections:
                    counter = cls._import_schedules(bundle.sections[SCHEDULES_KEY])
                    summaries.append(cls._summary(SCHEDULES_KEY, counter))
                if progress:
                    progress.advance()
                if dry_run:
                    transaction.set_rollback(True)
        except (IntegrityError, ValidationError) as exc:
            raise _bad(f"Backup conflicts with the existing data: {exc}") from None
        return SettingsBackupSummarySchema(sections=summaries, warnings=warnings)

    @staticmethod
    def _summary(key: str, counter: _Counter) -> SettingsBackupSectionSummarySchema:
        return SettingsBackupSectionSummarySchema(
            key=key,
            created=counter.created,
            updated=counter.updated,
            unchanged=counter.unchanged,
        )

    @classmethod
    def _import_section(
        cls, section: Section, data: Any, warnings: list[str], dry_run: bool
    ) -> _Counter:
        counter = _Counter()
        if section.singleton:
            if not isinstance(data, dict):
                raise _bad(f"Section '{section.key}' must be an object.")
            obj = section.model._default_manager.get_or_create(pk=1)[0]
            changed = cls._assign(section, obj, data, warnings)
            cls._save(obj, changed)
            if isinstance(obj, GlobalSettings):
                # stores through the settings service (own save) - after ours
                changed |= cls._import_logo(obj, data.get(LOGO_FIELD), dry_run)
            counter.updated += int(changed)
            counter.unchanged += int(not changed)
            return counter

        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise _bad(f"Section '{section.key}' must be a list of objects.")
        # rows referencing a row of the same table (parent group, base unit) wait
        # until their target exists
        pending = list(data)
        statuses: dict[tuple[Any, ...], str] = {}
        while pending:
            deferred = []
            for row in pending:
                if cls._blocked_by_own_row(section, row, pending):
                    deferred.append(row)
                    continue
                key = tuple(row.get(n) for n in section.natural_key)
                statuses[key] = cls._import_row(section, row, counter, warnings)
            if len(deferred) == len(pending):
                raise _bad(f"Section '{section.key}' has a circular reference.")
            pending = deferred
        if section.model is Norm:
            cls._import_equivalents(data, counter, statuses)
        return counter

    @staticmethod
    def _blocked_by_own_row(
        section: Section, row: dict[str, Any], pending: list[dict[str, Any]]
    ) -> bool:
        for name, target_field in section.refs.items():
            if section.ref_model(name) is not section.model:
                continue
            value = row.get(name)
            if value is not None and any(
                r is not row and r.get(target_field) == value for r in pending
            ):
                return True
        return False

    @classmethod
    def _import_row(
        cls,
        section: Section,
        row: dict[str, Any],
        counter: _Counter,
        warnings: list[str],
    ) -> str:
        missing = [n for n in section.natural_key if row.get(n) in (None, "")]
        if missing:
            raise _bad(f"'{section.key}': row without {', '.join(missing)}.")
        lookup = {name: row[name] for name in section.natural_key}
        obj = section.model._default_manager.filter(**lookup).first()
        created = obj is None
        if obj is None:
            obj = section.model(**lookup)
        changed = cls._assign(section, obj, row, warnings)
        cls._save(obj, changed or created)
        if created:
            counter.created += 1
            return "created"
        if changed:
            counter.updated += 1
            return "updated"
        counter.unchanged += 1
        return "unchanged"

    @classmethod
    def _assign(
        cls,
        section: Section,
        obj: models.Model,
        row: dict[str, Any],
        warnings: list[str],
    ) -> bool:
        """Sets the present fields of `row` on `obj`, True if any value differs"""
        known = {*section.natural_key, *section.fields, "equivalents", LOGO_FIELD}
        for name in row.keys() - known:
            warnings.append(f"'{section.key}': unknown field '{name}' ignored.")
        changed = False
        for name in section.fields:
            if name not in row:
                continue
            if name in section.refs:
                value = cls._resolve(section, name, row[name])
                differs = getattr(obj, f"{name}_id") != (value.pk if value else None)
            else:
                value = cls._parse_value(section, name, row[name])
                differs = getattr(obj, name) != value
            if differs:
                setattr(obj, name, value)
                changed = True
        return changed

    @staticmethod
    def _parse_value(section: Section, name: str, value: Any) -> Any:
        model_field = cast(models.Field, section.model._meta.get_field(name))
        try:
            return model_field.to_python(value)
        except ValidationError as exc:
            raise _bad(f"'{section.key}.{name}': {'; '.join(exc.messages)}") from None

    @staticmethod
    def _resolve(section: Section, name: str, value: Any) -> models.Model | None:
        if value is None:
            return None
        target = section.ref_model(name)._default_manager.filter(
            **{section.refs[name]: value}
        )
        found = target.first()
        if found is None:
            raise _bad(f"'{section.key}.{name}': '{value}' does not exist.")
        return found

    @staticmethod
    def _save(obj: models.Model, changed: bool) -> None:
        if not changed:
            return
        try:
            obj.full_clean(validate_unique=False, validate_constraints=False)
        except ValidationError as exc:
            raise _bad(f"{obj.__class__.__name__} '{obj}': {exc}") from None
        if isinstance(obj, EmailAccount) and obj.is_default:
            # exactly one default account
            EmailAccount.objects.exclude(pk=obj.pk).update(is_default=False)
        obj.save()

    @classmethod
    def _import_equivalents(
        cls,
        rows: list[dict[str, Any]],
        counter: _Counter,
        statuses: dict[tuple[Any, ...], str],
    ) -> None:
        for row in rows:
            wanted = row.get("equivalents") or []
            if not isinstance(wanted, list):
                raise _bad("'norms.equivalents' must be a list.")
            norm = Norm.objects.get(type=row["type"], code=row["code"])
            have = {(n.type, n.code) for n in norm.equivalents.all()}
            added = False
            for ref in wanted:
                if not isinstance(ref, dict):
                    raise _bad("'norms.equivalents' must hold {type, code} objects.")
                key = (ref.get("type"), ref.get("code"))
                if key in have:
                    continue
                other = Norm.objects.filter(type=key[0], code=key[1]).first()
                if other is None:
                    raise _bad(
                        f"'norms.equivalents': {key[0]} {key[1]} does not exist."
                    )
                norm.equivalents.add(other)
                added = True
            if added and statuses[(row["type"], row["code"])] == "unchanged":
                counter.unchanged -= 1
                counter.updated += 1

    @staticmethod
    def _import_logo(obj: GlobalSettings, logo: Any, dry_run: bool) -> bool:
        """Never removes a logo; True if a different one gets stored"""
        if logo is None:
            return False
        try:
            content = base64.b64decode(logo["content_base64"], validate=True)
            filename = str(logo.get("filename") or "logo.png")
        except KeyError, TypeError, ValueError, AttributeError:
            raise _bad("'global_settings.logo' is malformed.") from None
        if obj.logo:
            with obj.logo.open("rb") as handle:
                if handle.read() == content:
                    return False
        upload = SimpleUploadedFile(filename, content)
        try:
            settings_service._validate_logo(upload)
            if not dry_run:
                upload.seek(0)
                settings_service.set_logo(upload)
        except ApiBaseException as exc:
            raise _bad(f"'global_settings.logo': {exc}") from None
        return True

    @classmethod
    def _import_schedules(cls, data: Any) -> _Counter:
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise _bad(f"Section '{SCHEDULES_KEY}' must be a list of objects.")
        counter = _Counter()
        existing = {s.name: s for s in SnapshotSchedulesService.list_schedules()}
        for row in data:
            try:
                params = SnapshotScheduleCreateOrUpdateSchema.model_validate(row)
            except PydanticValidationError as exc:
                raise _bad(f"'{SCHEDULES_KEY}': {exc.errors()[0]['msg']}") from None
            current = existing.get(params.name.strip())
            if current is None:
                SnapshotSchedulesService.create_schedule(params)
                counter.created += 1
                continue
            if all(getattr(current, n) == getattr(params, n) for n in _SCHEDULE_FIELDS):
                counter.unchanged += 1
                continue
            SnapshotSchedulesService.update_schedule(current.id, params)
            counter.updated += 1
        return counter


def _plain_enum(value: Any) -> Any:
    return getattr(value, "value", value)


settings_backup_service = SettingsBackupService()
