"""Process entry point: `uvicorn getaudits_platform.main:app` (settings from the environment)."""

from getaudits_platform.app import create_app
from getaudits_platform.settings import PlatformSettings

app = create_app(PlatformSettings())
