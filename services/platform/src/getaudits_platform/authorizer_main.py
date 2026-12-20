"""Authorizer process entry point: `uvicorn getaudits_platform.authorizer_main:app` (011 T2)."""

from getaudits_platform.authorizer_app import create_authorizer_app
from getaudits_platform.settings import PlatformSettings

app = create_authorizer_app(PlatformSettings())
