"""The (single) periodic product catalog backup, a django-celery-beat PeriodicTask"""

from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django_celery_beat.models import CrontabSchedule, PeriodicTask

from apps.warehouse.core.schemas.product_backup import (
    ProductBackupFrequency,
    ProductBackupScheduleSchema,
    ProductBackupScheduleUpdateSchema,
)

PRODUCT_BACKUP_TASK_NAME = "products.backup"
PRODUCT_BACKUP_SCHEDULE_NAME = "Product catalog backup"


class ProductBackupScheduleService:
    @staticmethod
    def _task() -> PeriodicTask | None:
        return (
            PeriodicTask.objects.filter(name=PRODUCT_BACKUP_SCHEDULE_NAME)
            .select_related("crontab")
            .first()
        )

    @classmethod
    def get(cls) -> ProductBackupScheduleSchema:
        """The schedule, disabled defaults when it was never configured"""
        task = cls._task()
        if task is None or task.crontab is None:
            return ProductBackupScheduleSchema()
        crontab = task.crontab
        if crontab.day_of_month != "*":
            frequency = ProductBackupFrequency.MONTHLY
        elif crontab.day_of_week != "*":
            frequency = ProductBackupFrequency.WEEKLY
        else:
            frequency = ProductBackupFrequency.DAILY
        return ProductBackupScheduleSchema(
            enabled=task.enabled,
            frequency=frequency,
            weekday=int(crontab.day_of_week)
            if frequency == ProductBackupFrequency.WEEKLY
            else None,
            day_of_month=int(crontab.day_of_month)
            if frequency == ProductBackupFrequency.MONTHLY
            else None,
            hour=int(crontab.hour),
            minute=int(crontab.minute),
            last_run_at=task.last_run_at,
        )

    @staticmethod
    def _crontab(params: ProductBackupScheduleUpdateSchema) -> CrontabSchedule:
        crontab, _ = CrontabSchedule.objects.get_or_create(
            minute=str(params.minute),
            hour=str(params.hour),
            day_of_month=str(params.day_of_month)
            if params.frequency == ProductBackupFrequency.MONTHLY
            else "*",
            month_of_year="*",
            day_of_week=str(params.weekday)
            if params.frequency == ProductBackupFrequency.WEEKLY
            else "*",
            timezone=settings.TIME_ZONE,
        )
        return crontab

    @classmethod
    @transaction.atomic
    def update(
        cls, params: ProductBackupScheduleUpdateSchema
    ) -> ProductBackupScheduleSchema:
        PeriodicTask.objects.update_or_create(
            name=PRODUCT_BACKUP_SCHEDULE_NAME,
            defaults={
                "task": PRODUCT_BACKUP_TASK_NAME,
                "crontab": cls._crontab(params),
                "enabled": params.enabled,
            },
        )
        return cls.get()


product_backup_schedule_service = ProductBackupScheduleService()
