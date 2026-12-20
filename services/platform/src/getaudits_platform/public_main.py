"""Platform public API process entry point: `uvicorn getaudits_platform.public_main:app` (011)."""

from getaudits_platform.public_app import create_platform_public_app
from getaudits_platform.settings import PlatformSettings

app = create_platform_public_app(PlatformSettings())
