"""Process entry point: `uvicorn getaudits_schedules.main:app` (settings from the environment)."""

from getaudits_schedules.app import create_app
from getaudits_schedules.settings import SchedulesSettings

app = create_app(SchedulesSettings())
