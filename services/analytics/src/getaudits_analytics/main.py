"""Process entry point: `uvicorn getaudits_analytics.main:app` (settings from the environment)."""

from getaudits_analytics.app import create_app
from getaudits_analytics.settings import AnalyticsSettings

app = create_app(AnalyticsSettings())
