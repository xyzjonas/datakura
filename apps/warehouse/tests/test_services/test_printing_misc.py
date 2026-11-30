import socket
from unittest.mock import patch

import pytest

from apps.warehouse.core.exceptions import ApiBaseException
from apps.warehouse.core.services.printing import discovery
from apps.warehouse.core.services.printing.backends import tcp_ping
from apps.warehouse.core.services.printing.settings import printers_settings_service
from apps.warehouse.core.schemas.printer import PrintersSettingsSchema
from apps.warehouse.core.services.printing.test_page import build_test_pdf
from apps.warehouse.tests.factories.printer import PrinterFactory
from django_celery_beat.models import PeriodicTask


def test_tcp_ping_real_socket(db):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    try:
        tcp_ping(PrinterFactory(ip="127.0.0.1", port=port))
    finally:
        server.close()
    with pytest.raises(ConnectionError):
        tcp_ping(PrinterFactory(ip="127.0.0.1", port=port))


def test_tcp_ping_no_ip(db):
    with pytest.raises(ConnectionError, match="no IP"):
        tcp_ping(PrinterFactory(ip=None))


def test_test_pdf_is_well_formed():
    pdf = build_test_pdf(["Hello (world)", "řčš"])
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert b"Hello \\(world\\)" in pdf


@pytest.mark.parametrize(
    "network", ["not-a-network", "8.8.8.0/24", "10.0.0.0/8", "fd00::/64"]
)
def test_discovery_rejects_bad_networks(network):
    with pytest.raises(ApiBaseException) as exc:
        discovery.discover_printers(network)
    assert exc.value.http_status == 400


def test_discovery_returns_sorted_hits():
    alive = {"192.168.1.10", "192.168.1.9", "192.168.1.200"}
    with patch.object(discovery, "_probe", lambda ip, port: ip in alive):
        assert discovery.discover_printers("192.168.1.0/24") == [
            "192.168.1.9",
            "192.168.1.10",
            "192.168.1.200",
        ]


def test_settings_default_is_five_minutes(db):
    schema = printers_settings_service.get()
    assert (schema.status_check_enabled, schema.status_check_interval_minutes) == (
        True,
        5,
    )


def test_settings_created_when_missing(db):
    PeriodicTask.objects.filter(task="printers.check_status").delete()
    assert printers_settings_service.get().status_check_interval_minutes == 5
    assert PeriodicTask.objects.filter(task="printers.check_status").count() == 1


def test_settings_update_changes_beat_task(db):
    printers_settings_service.update(
        PrintersSettingsSchema(
            status_check_enabled=False, status_check_interval_minutes=15
        )
    )
    task = PeriodicTask.objects.get(task="printers.check_status")
    assert (task.enabled, task.interval.every, task.interval.period) == (
        False,
        15,
        "minutes",
    )
    assert PeriodicTask.objects.filter(task="printers.check_status").count() == 1
