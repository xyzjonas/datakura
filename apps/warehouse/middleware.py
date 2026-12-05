import re

from django.http import HttpRequest, HttpResponse, JsonResponse

from apps.warehouse.core.services.idempotency import (
    Outcome,
    idempotency_service,
)

IDEMPOTENCY_HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotent-Replayed"
# the client can tell a "still running" 409 from a business 409 by this header
IN_PROGRESS_HEADER = "Idempotency-In-Progress"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _error(status: int, message: str) -> JsonResponse:
    return JsonResponse(
        {"success": False, "message": message, "error": None}, status=status
    )


class IdempotencyKeyMiddleware:
    """
    Applies a write at most once per (user, `Idempotency-Key`). Must run after
    authentication; requests without the header (or reads) are untouched.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        key = request.headers.get(IDEMPOTENCY_HEADER)
        if (
            not key
            or request.method in SAFE_METHODS
            or not request.path.startswith("/api/")
            or not request.user.is_authenticated
        ):
            return self.get_response(request)

        if not KEY_PATTERN.match(key):
            return _error(400, f"Invalid {IDEMPOTENCY_HEADER} header")

        assert request.method is not None
        begin = idempotency_service.begin(
            request.user,  # type: ignore[arg-type]
            key,
            request.method,
            request.path,
        )
        if begin.outcome is Outcome.KEY_REUSED:
            return _error(
                422, f"{IDEMPOTENCY_HEADER} was already used for another request"
            )
        if begin.outcome is Outcome.IN_PROGRESS:
            in_progress = _error(409, "The original request is still being processed")
            in_progress[IN_PROGRESS_HEADER] = "1"
            in_progress["Retry-After"] = "2"
            return in_progress
        if begin.outcome is Outcome.REPLAY:
            record = begin.record
            assert record is not None and record.status_code is not None
            replayed = HttpResponse(
                bytes(record.body),
                status=record.status_code,
                content_type=record.content_type or None,
            )
            replayed[REPLAYED_HEADER] = "true"
            return replayed

        record = begin.record
        assert record is not None
        try:
            response = self.get_response(request)
        except BaseException:
            idempotency_service.abort(record)
            raise
        if response.streaming:
            idempotency_service.abort(record)
            return response
        idempotency_service.finish(
            record,
            response.status_code,
            response.get("Content-Type", ""),
            response.content,
        )
        return response
