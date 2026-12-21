"""Relay app for the media relay function (009 T9; plan A2, A8).

An EventBridge rule posts to /events every minute; the app publishes `media.outbox` (media
report requests) to the events topic named by `GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_media.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("media")
