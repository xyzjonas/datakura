"""Third-party assets of the server-rendered HTML/PDF documents.

Vendored in `apps/warehouse/vendor` and inlined into the document - nothing is ever
fetched from a CDN at render time, so the rendering works in an air-gapped environment.
"""

from __future__ import annotations

import base64
from functools import cache
from pathlib import Path

VENDOR_DIR = Path(__file__).resolve().parents[2] / "vendor"


@cache
def bulma_css() -> str:
    """Bulma 1.0.4 (MIT), minified."""
    return (VENDOR_DIR / "bulma.min.css").read_text(encoding="utf-8")


@cache
def stemax_logo_data_uri() -> str:
    raw = (VENDOR_DIR / "stemax-logo.png").read_bytes()
    return f"data:image/png;base64,{base64.b64encode(raw).decode()}"
