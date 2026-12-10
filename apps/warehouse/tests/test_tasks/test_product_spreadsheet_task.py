import pytest

from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.product_spreadsheet import (
    ProductSpreadsheetError,
    ProductSpreadsheetImportService,
)
from apps.warehouse.tests.test_api.test_product_spreadsheet import row, xlsx


@pytest.mark.django_db
def test_progress_is_reported_per_row():
    snapshots = []
    service = ProductSpreadsheetImportService(
        xlsx([row(code=f"P-{i}") for i in range(4)])
    )

    result = service.run(ImportProgress(snapshots.append, min_interval=0))

    assert result.created == 4
    assert service.total == 4
    assert [s.stage_done for s in snapshots if s.phase == "importing"] == [
        0,
        1,
        2,
        3,
        4,
        4,
    ]
    assert snapshots[-1].phase == "done"
    assert snapshots[-1].percent == 100


@pytest.mark.parametrize("content", [b"", b"nope"])
def test_service_rejects_garbage(content):
    with pytest.raises(ProductSpreadsheetError):
        ProductSpreadsheetImportService(content)
