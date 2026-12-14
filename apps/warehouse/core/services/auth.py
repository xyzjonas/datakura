from __future__ import annotations

from django.http import HttpRequest
from django.middleware.csrf import get_token

from apps.warehouse.core.schemas.auth import CsrfData


class AuthService:
    def get_csrf_data(self, request: HttpRequest) -> CsrfData:
        """Return the CSRF token; get_token() also makes the middleware set the csrftoken cookie.

        Needed by clients without the SSR shell (the Capacitor APK), which can't read the
        token from the <meta> tag.
        """
        return CsrfData(token=get_token(request))


auth_service = AuthService()
