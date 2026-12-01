"""
Idempotent writes: a write sent with an `Idempotency-Key` header is applied at most once.

The client (see the frontend write queue) retries / replays writes that timed out - the
server may have applied the original already, so the repeat has to return the stored
response instead of e.g. booking a stock movement twice.
"""

import random
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.warehouse.models.idempotency import IdempotencyRecord

# the client keeps its ledger for 24h, so the server has to remember at least that long
RECORD_TTL = timedelta(hours=48)
# a record that was never finished (worker killed mid-request) can be taken over after this
IN_PROGRESS_TIMEOUT = timedelta(minutes=2)
PURGE_PROBABILITY = 0.02
# the outcome depends on the session / transient state - repeating the key must run the write again
UNSTORED_STATUSES = frozenset({401, 403, 408, 429})


class Outcome(StrEnum):
    PROCEED = "proceed"  # first time seen - run the request, then `finish` / `abort`
    REPLAY = "replay"  # already processed - return the stored response
    IN_PROGRESS = "in_progress"  # the original is still running
    KEY_REUSED = "key_reused"  # same key, different request


@dataclass(frozen=True)
class Begin:
    outcome: Outcome
    record: IdempotencyRecord | None = None


def is_storable(status_code: int) -> bool:
    return status_code < 500 and status_code not in UNSTORED_STATUSES


class IdempotencyService:
    def begin(self, user: User, key: str, method: str, path: str) -> Begin:
        if random.random() < PURGE_PROBABILITY:
            self.purge_expired()

        try:
            with transaction.atomic():
                record = IdempotencyRecord.objects.create(
                    user=user, key=key, method=method, path=path[:500]
                )
            return Begin(Outcome.PROCEED, record)
        except IntegrityError:
            pass

        existing = IdempotencyRecord.objects.filter(user=user, key=key).first()
        if existing is None:  # purged between the two queries
            return self.begin(user, key, method, path)

        if existing.method != method or existing.path != path[:500]:
            return Begin(Outcome.KEY_REUSED)
        if existing.status_code is not None:
            return Begin(Outcome.REPLAY, existing)
        if timezone.now() - existing.created > IN_PROGRESS_TIMEOUT:
            # abandoned: take it over (only one competing request wins the update)
            taken = IdempotencyRecord.objects.filter(
                pk=existing.pk, status_code__isnull=True, created=existing.created
            ).update(created=timezone.now())
            if taken:
                return Begin(Outcome.PROCEED, existing)
        return Begin(Outcome.IN_PROGRESS)

    def finish(
        self,
        record: IdempotencyRecord,
        status_code: int,
        content_type: str,
        body: bytes,
    ) -> None:
        if not is_storable(status_code):
            self.abort(record)
            return
        IdempotencyRecord.objects.filter(pk=record.pk).update(
            status_code=status_code, content_type=content_type[:100], body=body
        )

    def abort(self, record: IdempotencyRecord) -> None:
        """The request did not produce a reusable outcome - let the client's repeat run again"""
        IdempotencyRecord.objects.filter(
            pk=record.pk, status_code__isnull=True
        ).delete()

    def purge_expired(self) -> int:
        deleted, _ = IdempotencyRecord.objects.filter(
            created__lt=timezone.now() - RECORD_TTL
        ).delete()
        return deleted


idempotency_service = IdempotencyService()
