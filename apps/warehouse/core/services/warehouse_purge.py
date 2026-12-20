"""
Irreversible purge of all the stock of one warehouse: its items, their movements and
the batches no other stock uses any more. Locations (and everything else) stay.

Runs in small transactions (a warehouse can hold millions of rows), so a failure
leaves a partly purged warehouse - just run it again.
"""

from __future__ import annotations

from django.db import models, transaction
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.schemas.warehouse_purge import WarehousePurgeResultSchema
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.warehouse import (
    Batch,
    Warehouse,
    WarehouseItem,
    WarehouseMovement,
)

CHUNK_SIZE = 5000
# SQLite caps the number of query variables
_BATCH_LOOKUP_SIZE = 500


def _unused_batches(batch_ids: list[int]) -> models.QuerySet[Batch]:
    """Of the given batches those without any stock and any order requirement"""
    qs = Batch.objects.filter(pk__in=batch_ids, inventory__isnull=True)
    for rel in Batch._meta.related_objects:
        if rel.on_delete is models.PROTECT:
            qs = qs.filter(**{f"{rel.name}__isnull": True})
    return qs


class WarehousePurgeService:
    def run(
        self,
        warehouse_id: int,
        user_id: int | None = None,
        progress: ImportProgress | None = None,
        chunk_size: int = CHUNK_SIZE,
    ) -> WarehousePurgeResultSchema:
        warehouse = Warehouse.objects.get(pk=warehouse_id)
        progress = progress or ImportProgress()
        items = WarehouseItem.objects.filter(location__warehouse_id=warehouse_id)

        progress.begin_stage("purge", 1)
        progress.set_total(items.count())

        items_deleted = movements_deleted = 0
        batch_ids: set[int] = set()
        while True:
            pks = list(items.order_by("pk").values_list("pk", flat=True)[:chunk_size])
            if not pks:
                break
            with transaction.atomic():
                batch_ids.update(
                    WarehouseItem.objects.filter(
                        pk__in=pks, batch__isnull=False
                    ).values_list("batch_id", flat=True)
                )
                movements_deleted += WarehouseMovement.objects.filter(
                    item_id__in=pks
                ).delete()[0]
                items_deleted += len(pks)
                WarehouseItem.objects.filter(pk__in=pks).delete()
            progress.advance(len(pks))

        # trace of the stock which is gone is gone too (also item-less movements)
        movements_deleted += WarehouseMovement.objects.filter(
            models.Q(location_from__warehouse_id=warehouse_id)
            | models.Q(location_to__warehouse_id=warehouse_id)
        ).delete()[0]

        batches_deleted = 0
        ordered = sorted(batch_ids)
        for i in range(0, len(ordered), _BATCH_LOOKUP_SIZE):
            doomed = list(
                _unused_batches(ordered[i : i + _BATCH_LOOKUP_SIZE]).values_list(
                    "pk", flat=True
                )
            )
            Batch.objects.filter(pk__in=doomed).delete()
            batches_deleted += len(doomed)
        progress.end_stage()

        result = WarehousePurgeResultSchema(
            items_deleted=items_deleted,
            movements_deleted=movements_deleted,
            batches_deleted=batches_deleted,
        )
        audit_service.add_entry(
            warehouse,
            AuditAction.OTHER,
            user=user_id,
            changes=result.model_dump(),
            reason=AuditMessages.WAREHOUSE_PURGED.CS.format(
                items=items_deleted,
                movements=movements_deleted,
                batches=batches_deleted,
            ),
        )
        logger.warning("Warehouse '{}' purged: {}", warehouse.name, result)
        progress.finish()
        return result


warehouse_purge_service = WarehousePurgeService()
