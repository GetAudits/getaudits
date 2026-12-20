"""Process entry point: `uvicorn getaudits_notifications.main:app` (settings from the env)."""

from getaudits_notifications.app import create_app
from getaudits_notifications.settings import NotificationsSettings

app = create_app(NotificationsSettings())
