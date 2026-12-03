import pytest

from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.services.ordering import ordering_service
from apps.warehouse.models.customer import Customer
from apps.warehouse.tests.factories.customer import CustomerFactory


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, []),
        ("", []),
        (" , ,", []),
        ("name", [("name", False)]),
        ("-name", [("name", True)]),
        (" -name , code ", [("name", True), ("code", False)]),
        ("name,-name", [("name", False)]),
        ("Name", [("Name", False)]),
    ],
)
def test_parse(raw, expected) -> None:
    assert ordering_service.parse(raw) == expected


def test_parse_bare_minus_is_422() -> None:
    with pytest.raises(WarehouseItemBadRequestError) as exc:
        ordering_service.parse("name,-")
    assert exc.value.http_status == 422


@pytest.mark.parametrize("ordering", ["bogus", "name,bogus", "NAME"])
def test_apply_rejects_unknown_key(db, ordering) -> None:
    with pytest.raises(WarehouseItemBadRequestError) as exc:
        ordering_service.apply(Customer.objects.all(), ordering, {"name": "name"})
    assert exc.value.http_status == 422
    assert "bogus" in str(exc.value) or "NAME" in str(exc.value)


def test_apply_appends_pk_tiebreaker_and_default(db) -> None:
    qs = Customer.objects.all()
    assert ordering_service.apply(
        qs, None, {"name": "name"}, ("code",)
    ).query.order_by == ("code", "pk")
    assert ordering_service.apply(qs, "-name", {"name": "name"}).query.order_by == (
        "-name",
        "pk",
    )


def test_apply_maps_public_key_to_orm_field(db) -> None:
    b = CustomerFactory.it(name="x", code="c-b")
    a = CustomerFactory.it(name="x", code="c-a")
    got = ordering_service.apply(Customer.objects.all(), "label", {"label": "name"})
    # equal names -> pk tiebreaker keeps creation order
    assert list(got.values_list("pk", flat=True)) == [b.pk, a.pk]
