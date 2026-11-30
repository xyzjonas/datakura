import pytest

from apps.warehouse.core.services import vendored_assets


def test_bulma_css_is_vendored() -> None:
    css = vendored_assets.bulma_css()

    assert ".columns" in css
    assert "@import" not in css


@pytest.mark.parametrize("asset", ["bulma.min.css"])
def test_vendor_files_exist(asset) -> None:
    assert (vendored_assets.VENDOR_DIR / asset).stat().st_size > 0
