"""Schedules public API process entry point: `uvicorn getaudits_schedules.public_main:app` (011)."""

from getaudits_schedules.public_app import create_schedules_public_app
from getaudits_schedules.settings import SchedulesSettings

app = create_schedules_public_app(SchedulesSettings())
