"""Process entry point: `uvicorn getaudits_media.main:app` (settings from the environment)."""

from getaudits_media.app import create_app
from getaudits_media.settings import MediaSettings

app = create_app(MediaSettings())
