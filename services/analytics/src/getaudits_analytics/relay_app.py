"""Relay app for the analytics relay function (009 T16; plan A2, A11).

An EventBridge rule posts to /events every minute; the app publishes `analytics.outbox` (its
activity log rows, for the platform's audit trail) to the events topic named by
`GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_analytics.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("analytics")
