"""Process entry point: `uvicorn getaudits_copilot.main:app` (settings from the environment)."""

from getaudits_copilot.app import create_app
from getaudits_copilot.settings import CopilotSettings

app = create_app(CopilotSettings())
