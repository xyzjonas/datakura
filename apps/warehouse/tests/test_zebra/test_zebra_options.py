from unittest.mock import MagicMock, patch

import pytest

from apps.warehouse.core import zebra_printer


def test_zpl_honours_label_options():
    zpl = zebra_printer._generate_zpl(
        "ABC", "T", label_width=800, label_length=200, barcode_height=60, module_width=2
    )
    assert "^LL200^PW800" in zpl
    assert "^BY2,3,60" in zpl


@pytest.mark.parametrize("data", ["^XA^XZ", b"%PDF-1.4"])
def test_send_to_printer_accepts_text_and_bytes(data):
    sock = MagicMock()
    with patch("socket.socket", return_value=sock):
        zebra_printer.send_to_printer(data, "10.0.0.1", 9100, copies=2)

    expected = data.encode() if isinstance(data, str) else data
    assert [c.args[0] for c in sock.sendall.call_args_list] == [expected, expected]
    sock.close.assert_called_once()
