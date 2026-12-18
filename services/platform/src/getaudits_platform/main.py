"""Process entry point: `uvicorn getaudits_platform.main:app` (settings from the environment)."""

from getaudits_shared.settings import BaseServiceSettings

from getaudits_platform.app import create_app

app = create_app(BaseServiceSettings())
