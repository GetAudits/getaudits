"""Relay app for the actions relay function (006 T5; 005 plan A3).

An EventBridge rule posts to /events every minute; the app publishes `actions.outbox` to the
events topic named by `GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_audits.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("actions")
