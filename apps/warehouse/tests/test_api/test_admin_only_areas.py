from typing import cast

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.warehouse.tests.factories.user import UserFactory

PREFIX = "/api/v1"

ADMIN_ONLY_ROUTES = [
    ("get", "/calculations-outgoing"),
    ("post", "/calculations-outgoing"),
    ("get", "/calculations-outgoing/X1"),
    ("put", "/calculations-outgoing/X1"),
    ("delete", "/calculations-outgoing/X1"),
    ("get", "/invoices/outbound"),
    ("get", "/invoices/inbound"),
    ("post", "/invoices/outbound"),
    ("post", "/invoices/export"),
    ("get", "/invoices/X1"),
    ("put", "/invoices/X1"),
    ("post", "/invoices/X1/mark-paid"),
    ("get", "/invoices/X1/pdf"),
    ("get", "/credit-notes/outbound"),
    ("get", "/credit-notes/outbound/X1"),
    ("put", "/credit-notes/outbound/X1"),
    ("post", "/credit-notes/outbound/X1/transition"),
    ("post", "/orders-outgoing/X1/invoice"),
    ("post", "/orders/X1/invoice"),
]


def _client(user: User | None) -> Client:
    client = Client()
    if user is not None:
        client.force_login(user)
    return client


def _grouped_user() -> User:
    user = cast(User, UserFactory())
    group = Group.objects.create(name="warehouse")
    user.groups.add(group)
    return user


@pytest.mark.django_db
@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY_ROUTES)
def test_anonymous_gets_401(method, path):
    assert getattr(_client(None), method)(PREFIX + path).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY_ROUTES)
@pytest.mark.parametrize("kind", ["plain", "grouped"])
def test_non_admin_gets_403(method, path, kind):
    user = cast(User, UserFactory()) if kind == "plain" else _grouped_user()
    assert getattr(_client(user), method)(PREFIX + path).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY_ROUTES)
@pytest.mark.parametrize("trait", ["staff", "superuser"])
def test_admin_is_not_blocked(method, path, trait):
    user = cast(User, UserFactory(**{trait: True}))
    assert getattr(_client(user), method)(PREFIX + path).status_code not in (401, 403)


@pytest.mark.django_db
def test_inactive_user_gets_401():
    user = cast(User, UserFactory(staff=True, is_active=False))
    client = Client()
    client.force_login(user)
    assert client.get(PREFIX + "/invoices/outbound").status_code == 401
