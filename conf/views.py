# views.py
import posixpath

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.views.generic import TemplateView
from django.views.static import serve
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from decouple import config


@method_decorator(ensure_csrf_cookie, name="dispatch")
class VueAppView(TemplateView):
    template_name = "index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["sentry_dsn"] = config("VUE_SENTRY_DSN", default="")
        context["sentry_environment"] = config("SENTRY_ENV", default="development")
        return context


PUBLIC_MEDIA_PREFIXES = ("avatars/",)


SAFE_INLINE_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt"}


def serve_media(request: HttpRequest, path: str) -> HttpResponse:
    """
    Serve uploaded media regardless of DEBUG (django's `static()` helper is a no-op
    in production). Avatars are public, everything else (invoices...) needs a login.
    """
    # normalize first, so "avatars/../invoices/x.pdf" can't sneak past the prefix check
    path = posixpath.normpath(path).lstrip("/")
    if not path.startswith(PUBLIC_MEDIA_PREFIXES) and not request.user.is_authenticated:
        raise Http404
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    if not path.startswith(PUBLIC_MEDIA_PREFIXES):
        # user uploads: never let the browser sniff/execute them (HTML/SVG XSS)
        response["X-Content-Type-Options"] = "nosniff"
        if posixpath.splitext(path)[1].lower() not in SAFE_INLINE_EXTENSIONS:
            response["Content-Disposition"] = "attachment"
    return response


# Files emitted by vite-plugin-pwa (+ icons) that must live at the site root: a service worker
# can only control the scope it is served from, and the catch-all would answer with the HTML shell.
# Used as the URL pattern, so anything else falls through to the Vue catch-all.
PWA_ROOT_FILES = (
    r"(?:sw\.js|workbox-[\w-]+\.js|manifest\.webmanifest|favicon\.ico|logo\.svg"
    r"|apple-touch-icon-\d+x\d+\.png|pwa-\d+x\d+\.png|maskable-icon-\d+x\d+\.png)"
)


def serve_pwa_file(request: HttpRequest, filename: str) -> HttpResponse:
    response = serve(request, filename, document_root=settings.PWA_ROOT)
    if filename == "sw.js" or filename.endswith(".webmanifest"):
        # browsers must always revalidate these, or updates never roll out
        response["Cache-Control"] = "no-cache"
    return response
