"""Relay app for the schedules relay function (005 T3; 005 plan A3).

An EventBridge rule posts to /events every minute; the app publishes `schedules.outbox` to the
events topic named by `GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_schedules.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("schedules")
