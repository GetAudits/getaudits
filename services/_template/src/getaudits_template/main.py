"""Process entry point: `uvicorn getaudits_template.main:app` (settings from the environment)."""

from getaudits_shared.settings import BaseServiceSettings

from getaudits_template.app import create_app

app = create_app(BaseServiceSettings())
