import pytest

from apps.warehouse.core.services import vendored_assets


def test_bulma_css_is_vendored() -> None:
    css = vendored_assets.bulma_css()

    assert ".columns" in css
    assert "@import" not in css


def test_logo_data_uri_is_png() -> None:
    uri = vendored_assets.stemax_logo_data_uri()

    assert uri.startswith("data:image/png;base64,")


@pytest.mark.parametrize("asset", ["bulma.min.css", "stemax-logo.png"])
def test_vendor_files_exist(asset) -> None:
    assert (vendored_assets.VENDOR_DIR / asset).stat().st_size > 0
