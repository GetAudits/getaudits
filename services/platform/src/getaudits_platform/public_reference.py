"""The public API reference document (feature 011 T12; FR-011-11; plan A12).

`tools/public_openapi.py` writes `public_openapi.json` into this package from every service's
public app, the same bytes as `docs/public-api/openapi.json`; the platform serves it at
`GET /v1/openapi.json` (no key needed) and to the API keys page.
"""

from __future__ import annotations

from functools import cache
from importlib.resources import files


@cache
def reference_bytes() -> bytes:
    return files("getaudits_platform").joinpath("public_openapi.json").read_bytes()
