"""Process entry point: `uvicorn getaudits_reports.main:app` (settings from the environment)."""

from getaudits_reports.app import create_app
from getaudits_reports.settings import ReportsSettings

app = create_app(ReportsSettings())
