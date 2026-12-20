"""`GET /v1/openapi.json`: the public API reference, open to anyone (feature 011 T12; FR-011-11).

The gateway sends this one path to the platform public function without the key authorizer, so
developers can read the reference before they have a key.
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from getaudits_platform.public_reference import reference_bytes

router = APIRouter()


@router.get("/openapi.json", include_in_schema=False)
def openapi_document() -> Response:
    return Response(
        reference_bytes(),
        media_type="application/json",
        headers={"Cache-Control": "public, max-age=300"},
    )
