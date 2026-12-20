"""Actions public API process entry point: `uvicorn getaudits_actions.public_main:app` (011)."""

from getaudits_actions.public_app import create_actions_public_app
from getaudits_actions.settings import ActionsSettings

app = create_actions_public_app(ActionsSettings())
