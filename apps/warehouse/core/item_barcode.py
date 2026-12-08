"""The code scanned to find a warehouse item ("čárový kód položky")."""

from __future__ import annotations

from typing import Any

from apps.warehouse.models.warehouse import TrackingLevel


def item_barcode(
    tracking_level: TrackingLevel | None,
    *,
    own: str | None,
    batch: str | None,
    product: str | None,
) -> str | None:
    """The code scanned to find the item in the warehouse ("čárový kód položky").

    Non-fungible (serialized) items carry their own unique barcode, batched ones the
    batch code and fully fungible goods the product's primary EAN. Never substituted
    by another level's code - a wrong code would make the scan find the wrong thing.
    `tracking_level` None (item not picked yet): the requested batch, else the product.
    """
    if tracking_level in (
        TrackingLevel.SERIALIZED_PIECE,
        TrackingLevel.SERIALIZED_PACKAGE,
    ):
        return own
    if tracking_level == TrackingLevel.BATCH:
        return batch
    if tracking_level is None and batch:
        return batch
    return product


def primary_code(barcode: Any) -> str | None:
    return barcode.code if barcode else None


def issued_item_barcode(item: Any) -> str | None:
    # not picked yet: the item the worker is told to scan, if any
    picked = item.warehouse_item or getattr(item, "suggested_item", None)
    product = primary_code(item.product.primary_barcode)
    if picked is None:
        return item_barcode(
            None, own=None, batch=item.desired_batch_code, product=product
        )
    return item_barcode(
        picked.tracking_level,
        own=picked.primary_barcode,
        batch=primary_code(picked.batch.primary_barcode) if picked.batch else None,
        product=product,
    )
