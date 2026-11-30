from __future__ import annotations

from django.db import transaction
from django_celery_beat.models import IntervalSchedule, PeriodicTask

from apps.warehouse.core.schemas.printer import PrintersSettingsSchema

STATUS_CHECK_TASK = "printers.check_status"
STATUS_CHECK_NAME = "Printers: availability check"
DEFAULT_INTERVAL_MINUTES = 5


class PrintersSettingsService:
    """Printing section of the app settings, kept as a periodic (beat) task"""

    @staticmethod
    def _task() -> PeriodicTask:
        task = PeriodicTask.objects.filter(task=STATUS_CHECK_TASK).first()
        if task:
            return task
        schedule, _ = IntervalSchedule.objects.get_or_create(
            every=DEFAULT_INTERVAL_MINUTES, period=IntervalSchedule.MINUTES
        )
        return PeriodicTask.objects.create(
            name=STATUS_CHECK_NAME, task=STATUS_CHECK_TASK, interval=schedule
        )

    @staticmethod
    def _schema(task: PeriodicTask) -> PrintersSettingsSchema:
        interval = task.interval
        minutes = DEFAULT_INTERVAL_MINUTES
        if interval is not None:
            minutes = max(1, interval.every * (60 if interval.period == "hours" else 1))
        return PrintersSettingsSchema(
            status_check_enabled=task.enabled, status_check_interval_minutes=minutes
        )

    @classmethod
    def get(cls) -> PrintersSettingsSchema:
        return cls._schema(cls._task())

    @classmethod
    @transaction.atomic
    def update(cls, params: PrintersSettingsSchema) -> PrintersSettingsSchema:
        task = cls._task()
        schedule, _ = IntervalSchedule.objects.get_or_create(
            every=params.status_check_interval_minutes,
            period=IntervalSchedule.MINUTES,
        )
        task.interval = schedule
        task.enabled = params.status_check_enabled
        task.save()
        return cls._schema(task)


printers_settings_service = PrintersSettingsService()
