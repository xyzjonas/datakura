import json
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.warehouse.core.services.idempotency import (
    IN_PROGRESS_TIMEOUT,
    RECORD_TTL,
    idempotency_service,
)
from apps.warehouse.models.idempotency import IdempotencyRecord
from apps.warehouse.models.warehouse import Batch
from apps.warehouse.tests.factories.user import UserFactory

BATCHES_URL = "/api/v1/packaging/batches"
KEY = "0b7e6a52-5d0c-4a52-9a3c-0123456789ab"


@pytest.fixture
def client(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def post_batch(client: Client, key: str | None = KEY, description: str = "B"):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(
        BATCHES_URL,
        data=json.dumps({"description": description}),
        content_type="application/json",
        headers=headers,
    )


def test_repeated_key_applies_the_write_once(db, client) -> None:
    first = post_batch(client)
    second = post_batch(client)

    assert first.status_code == second.status_code == 200
    assert second.content == first.content
    assert second["Idempotent-Replayed"] == "true"
    assert "Idempotent-Replayed" not in first
    assert Batch.objects.count() == 1


def test_different_keys_are_different_writes(db, client) -> None:
    post_batch(client, key="aaaaaaaa-1")
    post_batch(client, key="aaaaaaaa-2")

    assert Batch.objects.count() == 2


def test_without_header_nothing_is_stored(db, client) -> None:
    post_batch(client, key=None)
    post_batch(client, key=None)

    assert Batch.objects.count() == 2
    assert IdempotencyRecord.objects.count() == 0


def test_reads_are_not_tracked(db, client) -> None:
    response = client.get(BATCHES_URL, headers={"Idempotency-Key": KEY})

    assert response.status_code == 200
    assert IdempotencyRecord.objects.count() == 0


def test_key_is_scoped_to_the_user(db, client) -> None:
    post_batch(client)
    other = Client()
    other.force_login(UserFactory.create())

    response = post_batch(other)

    assert "Idempotent-Replayed" not in response
    assert Batch.objects.count() == 2


@pytest.mark.parametrize(
    "key", ["short", "x" * 65, "has space in it", "ünicode-key-123"]
)
def test_malformed_key_is_rejected(db, client, key) -> None:
    response = post_batch(client, key=key)

    assert response.status_code == 400
    assert Batch.objects.count() == 0


def test_key_reused_for_another_request_is_rejected(db, client) -> None:
    post_batch(client)

    response = client.put(
        f"{BATCHES_URL}/1",
        data=json.dumps({"description": "x"}),
        content_type="application/json",
        headers={"Idempotency-Key": KEY},
    )

    assert response.status_code == 422


def test_unauthenticated_request_is_untouched(db) -> None:
    response = Client().post(
        BATCHES_URL,
        data=json.dumps({"description": "B"}),
        content_type="application/json",
        headers={"Idempotency-Key": KEY},
    )

    assert response.status_code == 401
    assert IdempotencyRecord.objects.count() == 0


def test_client_errors_are_stored_and_replayed(db, client) -> None:
    first = client.put(
        f"{BATCHES_URL}/999999",
        data=json.dumps({"description": "x"}),
        content_type="application/json",
        headers={"Idempotency-Key": KEY},
    )
    second = client.put(
        f"{BATCHES_URL}/999999",
        data=json.dumps({"description": "x"}),
        content_type="application/json",
        headers={"Idempotency-Key": KEY},
    )

    assert 400 <= first.status_code < 500
    assert second.status_code == first.status_code
    assert second["Idempotent-Replayed"] == "true"


def test_request_in_progress_answers_409_with_marker(db, client, user) -> None:
    IdempotencyRecord.objects.create(
        user=user, key=KEY, method="POST", path=BATCHES_URL
    )

    response = post_batch(client)

    assert response.status_code == 409
    assert response["Idempotency-In-Progress"] == "1"
    assert Batch.objects.count() == 0


def test_abandoned_request_is_taken_over(db, client, user) -> None:
    IdempotencyRecord.objects.create(
        user=user,
        key=KEY,
        method="POST",
        path=BATCHES_URL,
        created=timezone.now() - IN_PROGRESS_TIMEOUT - timedelta(seconds=1),
    )

    response = post_batch(client)

    assert response.status_code == 200
    assert Batch.objects.count() == 1


@pytest.mark.parametrize("status_code", [401, 403, 408, 429, 500, 502, 503])
def test_transient_outcomes_are_not_remembered(db, user, status_code) -> None:
    begun = idempotency_service.begin(user, KEY, "POST", BATCHES_URL)
    assert begun.record is not None

    idempotency_service.finish(begun.record, status_code, "text/plain", b"nope")

    assert IdempotencyRecord.objects.count() == 0


@pytest.mark.parametrize("status_code", [200, 201, 204, 400, 404, 422])
def test_definitive_outcomes_are_remembered(db, user, status_code) -> None:
    begun = idempotency_service.begin(user, KEY, "POST", BATCHES_URL)
    assert begun.record is not None

    idempotency_service.finish(begun.record, status_code, "text/plain", b"body")

    stored = IdempotencyRecord.objects.get()
    assert stored.status_code == status_code
    assert bytes(stored.body) == b"body"


def test_purge_removes_only_expired_records(db, user) -> None:
    old = IdempotencyRecord.objects.create(
        user=user,
        key="old-key-123",
        method="POST",
        path="/x",
        status_code=200,
        created=timezone.now() - RECORD_TTL - timedelta(minutes=1),
    )
    fresh = IdempotencyRecord.objects.create(
        user=user, key="new-key-123", method="POST", path="/x", status_code=200
    )

    assert idempotency_service.purge_expired() == 1
    assert not IdempotencyRecord.objects.filter(pk=old.pk).exists()
    assert IdempotencyRecord.objects.filter(pk=fresh.pk).exists()
