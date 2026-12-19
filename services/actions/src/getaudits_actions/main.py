"""Process entry point: `uvicorn getaudits_actions.main:app` (settings from the environment)."""

from getaudits_actions.app import create_app
from getaudits_actions.settings import ActionsSettings

app = create_app(ActionsSettings())
