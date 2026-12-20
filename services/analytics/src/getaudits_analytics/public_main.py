"""Analytics public API process entry point: `uvicorn getaudits_analytics.public_main:app`."""

from getaudits_analytics.public_app import create_analytics_public_app
from getaudits_analytics.settings import AnalyticsSettings

app = create_analytics_public_app(AnalyticsSettings())
