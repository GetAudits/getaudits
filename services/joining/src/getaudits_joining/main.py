"""Process entry point: `uvicorn getaudits_joining.main:app` (settings from the environment)."""

from getaudits_joining.app import create_app
from getaudits_joining.settings import JoiningSettings

app = create_app(JoiningSettings())
