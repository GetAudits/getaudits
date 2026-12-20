"""Relay app for the workflows relay function (009 T6; 005 plan A3).

An EventBridge rule posts to /events every minute; the app publishes `workflows.outbox`
(`approval.started`, `approval.decided`) to the events topic named by
`GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_workflows.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("workflows")
