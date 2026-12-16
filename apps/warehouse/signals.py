from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.warehouse.models.orders import OutboundOrder
from apps.warehouse.models.shipping import OutboundOrderShipping


@receiver(post_save, sender=OutboundOrder, dispatch_uid="warehouse.order_shipping")
def create_order_shipping(sender, instance: OutboundOrder, created: bool, **kwargs):
    """Every sales order has (possibly empty) shipping information."""
    if created and not kwargs.get("raw"):
        from apps.warehouse.core.services.shipping import shipping_service

        shipping_service.ensure_order_shipping(instance)


@receiver(pre_save, sender=OutboundOrder, dispatch_uid="warehouse.order_expedition")
def store_planned_expedition_date(sender, instance: OutboundOrder, **kwargs):
    """Keeps the stored planned expedition date in sync with the order."""
    update_fields = kwargs.get("update_fields")
    if kwargs.get("raw") or (
        update_fields is not None and "planned_expedition_date" not in update_fields
    ):
        return
    from apps.warehouse.core.services.expedition_dates import expedition_date_service

    instance.planned_expedition_date = expedition_date_service.compute(instance)


@receiver(
    post_save,
    sender=OutboundOrderShipping,
    dispatch_uid="warehouse.shipping_expedition",
)
def recompute_expedition_date_on_shipping(
    sender, instance: OutboundOrderShipping, **kwargs
):
    """The carrier (shipping type) defines the lead time."""
    if not kwargs.get("raw"):
        from apps.warehouse.core.services.expedition_dates import (
            expedition_date_service,
        )

        expedition_date_service.recompute(instance.order)
