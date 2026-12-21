from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import QuerySet

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.orders import OutboundOrderSchema
from apps.warehouse.core.schemas.shipping import (
    OutboundOrderShippingUpsertSchema,
    ShippingTypeCreateOrUpdateSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.expedition_dates import expedition_date_service
from apps.warehouse.core.services.outbound_common import (
    outbound_order_schema_with_pricing,
)
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.customer import ContactPerson
from apps.warehouse.models.orders import OutboundOrder
from apps.warehouse.models.shipping import (
    UNKNOWN_SHIPPING_TYPE_ID,
    UNKNOWN_SHIPPING_TYPE_NAME,
    OutboundOrderShipping,
    ShippingType,
)

_DEFAULT_STATE = "CZ"


def _to_decimal(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


class ShippingService:
    # --- shipping types (CRUD) ---

    @staticmethod
    def get_shipping_types(search_term: str | None = None) -> QuerySet[ShippingType]:
        qs = ShippingType.objects.exclude(pk=UNKNOWN_SHIPPING_TYPE_ID)
        if search_term:
            qs = qs.filter(name__icontains=search_term.strip())
        return qs

    @staticmethod
    def _get_editable_type(type_id: int) -> ShippingType:
        shipping_type = ShippingType.objects.get(pk=type_id)
        if shipping_type.is_unknown:
            raise WarehouseItemBadRequestError(
                "The built-in 'unknown' shipping type cannot be changed."
            )
        return shipping_type

    @staticmethod
    def create_shipping_type(body: ShippingTypeCreateOrUpdateSchema) -> ShippingType:
        name = body.name.strip()
        if name == UNKNOWN_SHIPPING_TYPE_NAME:
            raise WarehouseItemBadRequestError(f"'{name}' is a reserved name.")
        # idempotent: creating "on the fly" twice must not fail
        shipping_type, created = ShippingType.objects.get_or_create(
            name=name,
            defaults={
                "is_personal_pickup": body.is_personal_pickup,
                "delivery_days": body.delivery_days,
            },
        )
        return shipping_type

    @staticmethod
    def update_shipping_type(
        type_id: int, body: ShippingTypeCreateOrUpdateSchema
    ) -> ShippingType:
        shipping_type = ShippingService._get_editable_type(type_id)
        shipping_type.name = body.name.strip()
        shipping_type.is_personal_pickup = body.is_personal_pickup
        days_changed = shipping_type.delivery_days != body.delivery_days
        shipping_type.delivery_days = body.delivery_days
        shipping_type.save()
        if days_changed:
            expedition_date_service.recompute_open_orders()
        return shipping_type

    @staticmethod
    def delete_shipping_type(type_id: int) -> None:
        shipping_type = ShippingService._get_editable_type(type_id)
        if shipping_type.shippings.exists():
            raise WarehouseItemBadRequestError(
                f"Shipping type '{shipping_type.name}' is used by existing orders."
            )
        shipping_type.delete()

    # --- order shipping ---

    @staticmethod
    def address_from_contact(contact: ContactPerson | None) -> dict[str, str]:
        """Shipping address fields as seeded from the order's contact person."""
        if contact is None:
            return {}
        return {
            "name": contact.get_full_name(),
            "state": contact.state or contact.customer.state or _DEFAULT_STATE,
            "city": contact.city or "",
            "street": contact.street or "",
            "postal_code": contact.postal_code or "",
            "email": contact.email or "",
            "phone": contact.phone or "",
        }

    @classmethod
    def ensure_order_shipping(cls, order: OutboundOrder) -> OutboundOrderShipping:
        """Get the order's shipping, creating an empty one (address from contact)."""
        return OutboundOrderShipping.objects.get_or_create(
            order=order,
            defaults={
                **cls.address_from_contact(order.contact),
                # new orders only: the customer's default (None = "unknown" sentinel)
                **(
                    {"shipping_type_id": order.customer.default_shipping_type_id}
                    if order.customer and order.customer.default_shipping_type_id
                    else {}
                ),
            },
        )[0]

    @staticmethod
    def first_personal_pickup_type() -> ShippingType | None:
        """First (by name) personal pickup type - the "unknown" sentinel never counts"""
        return (
            ShippingType.objects.filter(is_personal_pickup=True)
            .exclude(pk=UNKNOWN_SHIPPING_TYPE_ID)
            .order_by("name")
            .first()
        )

    @classmethod
    def apply_quick_sell_shipping(
        cls, order: OutboundOrder, context: RequestContext
    ) -> ShippingType | None:
        """
        A quick sell is taken away on the spot: its shipping type becomes a personal
        pickup one (overrides the customer's default). None configured = untouched.
        """
        shipping_type = cls.first_personal_pickup_type()
        if shipping_type is None:
            return None
        shipping = cls.ensure_order_shipping(order)
        shipping.shipping_type = shipping_type
        shipping.save(update_fields=["shipping_type", "changed"])
        audit_service.add_entry(
            order,
            action=AuditAction.UPDATE,
            user=context.user_id,
            reason=AuditMessages.ORDER_SHIPPING_TYPE_AUTO.CS.format(
                shipping_type=shipping_type.name
            ),
            changes={"shipping_type": {"new": shipping_type.name}},
        )
        return shipping_type

    @classmethod
    def sync_address_with_contact(cls, order: OutboundOrder) -> None:
        """Rewrite the shipping address from the order's (just changed) contact."""
        if order.contact is None:
            return
        shipping = cls.ensure_order_shipping(order)
        # separate contact: the delivery address stays, the contact set follows
        prefix = "contact_" if shipping.has_separate_contact else ""
        for field, value in cls.address_from_contact(order.contact).items():
            setattr(shipping, f"{prefix}{field}", value)
        shipping.save()

    @staticmethod
    def _schema(order: OutboundOrder) -> OutboundOrderSchema:
        # re-fetches: drops the cached (stale) reverse one-to-one relation
        return outbound_order_schema_with_pricing(order)

    @staticmethod
    def _contact_values(params: OutboundOrderShippingUpsertSchema) -> dict[str, object]:
        """The second (contact) set; blanked when the toggle is off (no stale data)."""
        if not params.has_separate_contact:
            return dict(
                has_separate_contact=False,
                contact_name="",
                contact_state=_DEFAULT_STATE,
                contact_city="",
                contact_street="",
                contact_postal_code="",
                contact_email="",
                contact_phone="",
            )
        return dict(
            has_separate_contact=True,
            contact_name=params.contact_name.strip(),
            contact_state=params.contact_state,
            contact_city=params.contact_city.strip(),
            contact_street=params.contact_street.strip(),
            contact_postal_code=params.contact_postal_code.strip(),
            contact_email=params.contact_email.strip(),
            contact_phone=params.contact_phone.strip(),
        )

    @classmethod
    def upsert_order_shipping(
        cls,
        order_code: str,
        params: OutboundOrderShippingUpsertSchema,
        context: RequestContext,
    ) -> OutboundOrderSchema:
        order = OutboundOrder.objects.get(code=order_code)
        # no type = the "unknown" sentinel
        shipping_type = ShippingType.objects.get(
            pk=params.shipping_type_id
            if params.shipping_type_id is not None
            else ShippingType.get_unknown()
        )
        values = dict(
            shipping_type=shipping_type,
            package_number=params.package_number.strip(),
            width=_to_decimal(params.width),
            height=_to_decimal(params.height),
            depth=_to_decimal(params.depth),
            name=params.name.strip(),
            state=params.state,
            city=params.city.strip(),
            street=params.street.strip(),
            postal_code=params.postal_code.strip(),
            email=params.email.strip(),
            phone=params.phone.strip(),
            **cls._contact_values(params),
            price=_to_decimal(params.price),
            price_with_vat=_to_decimal(params.price_with_vat),
        )
        with transaction.atomic():
            shipping = cls.ensure_order_shipping(order)
            for field, value in values.items():
                setattr(shipping, field, value)
            shipping.save()
            audit_service.add_entry(
                order,
                action=AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.ORDER_SHIPPING_UPDATED.CS,
            )
        return cls._schema(order)


shipping_service = ShippingService()
