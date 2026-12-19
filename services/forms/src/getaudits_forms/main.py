"""Process entry point: `uvicorn getaudits_forms.main:app` (settings from the environment)."""

from getaudits_forms.app import create_app
from getaudits_forms.settings import FormsSettings

app = create_app(FormsSettings())
