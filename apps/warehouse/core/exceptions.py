import enum
from typing import NoReturn


class ErrorCode(enum.Enum):
    GENERIC_ERROR = ("GEN_0000", "Unknown generic error")
    NOT_FOUND = ("NOT_FOUND_0001", "Not found")
    NOT_FOUND_SELF = ("NOT_FOUND_0002", "'self' customer not found")

    FORBIDDEN = ("AUTH_0001", "Forbidden")
    USER_INVALID = ("USER_0001", "Invalid user data")
    DASHBOARD_LAYOUT_INVALID = ("USER_0002", "Invalid dashboard layout")

    INVALID_CONVERSION = ("PACKAGING_0001", "Invalid conversion")
    INVALID_BARCODE = (
        "PACKAGING_0002",
        "Invalid barcode: is not attached to the expected entity type",
    )

    GENERIC_WAREHOUSE_ERROR = ("WAR_0000", "WarehouseItem: bad request")
    INVALID_WAREHOUSE_ITEM = ("WAR_0001", "WarehouseItem: bad request")
    WAREHOUSE_ITEM_NOT_FOUND = ("WAR_0002", "WarehouseItem: not found")
    WAREHOUSE_ITEM_NOT_EDITABLE = ("WAR_0003", "WarehouseOrder: read only")

    OUTBOUND_ITEM_REQUIREMENT_MISMATCH = (
        "WAR_0005",
        "WarehouseItem: does not match order item requirements",
    )

    UNPACKING_DISABLED = ("WAR_0006", "WarehouseItem: unpacking disabled")

    OUTBOUND_ITEM_NOT_SUGGESTED = ("WAR_0007", "WarehouseItem: not the suggested item")
    WAREHOUSE_ITEM_RESERVED = (
        "WAR_0008",
        "WarehouseItem: reserved for another order",
    )
    WAREHOUSE_ITEM_ALREADY_ASSIGNED = (
        "WAR_0009",
        "WarehouseItem: already assigned to another row",
    )
    OUTBOUND_ITEM_PACKAGE_MISMATCH = (
        "WAR_0010",
        "WarehouseItem: package type does not match order item requirement",
    )
    OUTBOUND_ITEM_BATCH_MISMATCH = (
        "WAR_0011",
        "WarehouseItem: batch does not match order item requirement",
    )

    QUICK_SELL = ("WAR_0012", "Quick sell: request refused")

    OUTBOUND_ORDER_HAS_PICKED_ITEMS = (
        "WAR_0013",
        "OutboundOrder: goods were already picked, cannot be cancelled",
    )

    STOCK_ADJUSTMENT_INVALID = ("WAR_0014", "StockAdjustment: bad request")
    STOCK_ADJUSTMENT_CONFLICT = ("WAR_0015", "StockAdjustment: conflict")

    MISSING_PRODUCT_WEIGHT = ("WAR_0004", "Products without weight")

    DATA_IMPORT_FAILED = ("IMPORT_0001", "Data import failed")

    EMAIL_NOT_CONFIGURED = ("EMAIL_0001", "Email is not configured")
    EMAIL_SEND_FAILED = ("EMAIL_0002", "Email could not be sent")

    ARES_INVALID_ICO = ("ARES_0001", "Invalid company ID (IČO)")
    ARES_NOT_FOUND = ("ARES_0002", "Company not found in ARES")
    ARES_UNAVAILABLE = ("ARES_0003", "ARES registry is unavailable")

    INVALID_DOCUMENT_LAYOUT = ("TEMPLATE_0001", "Invalid document layout")
    INVALID_LABEL_LAYOUT = ("TEMPLATE_0003", "Invalid label layout")
    INVALID_TEMPLATE_ARCHIVE = ("TEMPLATE_0002", "Invalid document templates archive")
    INVALID_SETTINGS_BACKUP = ("BACKUP_0001", "Invalid settings backup file")

    @property
    def code(self):
        return self.value[0]

    @property
    def default_message(self):
        return self.value[1]


class TrackableException(Exception):
    code: ErrorCode = ErrorCode.GENERIC_ERROR


class ApiBaseException(TrackableException):
    code: ErrorCode = ErrorCode.GENERIC_ERROR
    http_status: int = 500

    def __init__(self, message: str, http_status: int | None = None):
        if http_status:
            self.http_status = http_status
        super().__init__(message)


class NotFoundException(ApiBaseException):
    code = ErrorCode.NOT_FOUND
    http_status = 404


class ForbiddenException(ApiBaseException):
    code = ErrorCode.FORBIDDEN
    http_status = 403


class UserValidationError(ApiBaseException):
    code = ErrorCode.USER_INVALID
    http_status = 400


class DashboardLayoutValidationError(ApiBaseException):
    code = ErrorCode.DASHBOARD_LAYOUT_INVALID
    http_status = 422


class SelfNotFoundException(ApiBaseException):
    code = ErrorCode.NOT_FOUND_SELF
    http_status = 404


class WarehouseGenericError(ApiBaseException):
    code = ErrorCode.GENERIC_WAREHOUSE_ERROR
    http_status = 400


class OutboundItemRequirementMismatchError(WarehouseGenericError):
    code = ErrorCode.OUTBOUND_ITEM_REQUIREMENT_MISMATCH


class OutboundOrderHasPickedItemsError(WarehouseGenericError):
    code = ErrorCode.OUTBOUND_ORDER_HAS_PICKED_ITEMS


class OutboundItemPackageMismatchError(OutboundItemRequirementMismatchError):
    code = ErrorCode.OUTBOUND_ITEM_PACKAGE_MISMATCH


class OutboundItemBatchMismatchError(OutboundItemRequirementMismatchError):
    code = ErrorCode.OUTBOUND_ITEM_BATCH_MISMATCH


class OutboundItemNotSuggestedError(WarehouseGenericError):
    code = ErrorCode.OUTBOUND_ITEM_NOT_SUGGESTED


class WarehouseItemReservedError(WarehouseGenericError):
    code = ErrorCode.WAREHOUSE_ITEM_RESERVED


class WarehouseItemAlreadyAssignedError(WarehouseGenericError):
    code = ErrorCode.WAREHOUSE_ITEM_ALREADY_ASSIGNED


class QuickSellError(WarehouseGenericError):
    """A quick sell (rychlý prodej) request that cannot be satisfied (message is Czech)."""

    code = ErrorCode.QUICK_SELL


class UnpackingDisabledError(WarehouseGenericError):
    code = ErrorCode.UNPACKING_DISABLED


class WarehouseItemBadRequestError(ApiBaseException):
    code = ErrorCode.INVALID_WAREHOUSE_ITEM
    http_status = 400


class WarehouseItemNotFoundError(ApiBaseException):
    code = ErrorCode.WAREHOUSE_ITEM_NOT_FOUND
    http_status = 404


class WarehouseOrderNotEditableError(ApiBaseException):
    code = ErrorCode.WAREHOUSE_ITEM_NOT_EDITABLE
    http_status = 400


class StockAdjustmentInvalidError(ApiBaseException):
    code = ErrorCode.STOCK_ADJUSTMENT_INVALID
    http_status = 400


class StockAdjustmentConflictError(ApiBaseException):
    """Wrong state (already decided), negative result, reserved goods, ..."""

    code = ErrorCode.STOCK_ADJUSTMENT_CONFLICT
    http_status = 409


class MissingProductWeightError(ApiBaseException):
    code = ErrorCode.MISSING_PRODUCT_WEIGHT
    http_status = 400


class DataImportFailedError(ApiBaseException):
    code = ErrorCode.DATA_IMPORT_FAILED
    http_status = 400


def raise_by_code(code: ErrorCode, message: str) -> NoReturn:
    exc = ApiBaseException(message)
    exc.code = code
    raise exc


class InvalidDocumentLayoutError(ApiBaseException):
    """A document layout refers to unknown / duplicated / too many attributes."""

    code = ErrorCode.INVALID_DOCUMENT_LAYOUT
    http_status = 422


class InvalidLabelLayoutError(ApiBaseException):
    """A label layout refers to unknown attributes or uses an option not allowed on its line."""

    code = ErrorCode.INVALID_LABEL_LAYOUT
    http_status = 422


class InvalidTemplateArchiveError(ApiBaseException):
    """The uploaded zip is not a valid export of document templates."""

    code = ErrorCode.INVALID_TEMPLATE_ARCHIVE
    http_status = 422


class InvalidSettingsBackupError(ApiBaseException):
    """The uploaded settings backup is malformed, of an unknown version or inconsistent."""

    code = ErrorCode.INVALID_SETTINGS_BACKUP
    http_status = 422


class EmailNotConfiguredError(ApiBaseException):
    code = ErrorCode.EMAIL_NOT_CONFIGURED
    http_status = 400


class EmailSendError(ApiBaseException):
    code = ErrorCode.EMAIL_SEND_FAILED
    http_status = 502


class AresInvalidIcoError(ApiBaseException):
    code = ErrorCode.ARES_INVALID_ICO
    http_status = 400


class AresNotFoundError(ApiBaseException):
    code = ErrorCode.ARES_NOT_FOUND
    http_status = 404


class AresUnavailableError(ApiBaseException):
    code = ErrorCode.ARES_UNAVAILABLE
    http_status = 502
