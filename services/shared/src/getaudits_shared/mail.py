"""Sending email (006 plan A19; moved to shared in T11 so the actions service can send
third-party codes itself, without the code passing through events).

`SesTransport` sends with Amazon SES (`send_email`, the stage's configuration set, message
tags) in AWS; `FileTransport` appends one JSON line per email for local runs and the end-to-end
tests. Neither logs the body, which may hold a one-time code.
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

_ADDRESS = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+$")


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None
    tags: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _ADDRESS.match(self.to):
            raise ValueError("An email goes to one plain address")


class EmailTransport(Protocol):
    def send(self, email: Email) -> str | None: ...


class FileTransport:
    """Local runs only: one JSON line per email in `path`."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def send(self, email: Email) -> str | None:
        line = json.dumps(
            {
                "at": datetime.now(UTC).isoformat(),
                "to": email.to,
                "subject": email.subject,
                "text": email.text,
                "html": email.html,
                "tags": email.tags,
            }
        )
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as out:
                out.write(line + "\n")
        return None


class SesTransport:
    def __init__(self, sender: str, configuration_set: str | None, *, client: Any = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("ses")
        self.client = client
        self.sender = sender
        self.configuration_set = configuration_set

    def send(self, email: Email) -> str | None:
        body: dict[str, Any] = {"Text": {"Data": email.text, "Charset": "UTF-8"}}
        if email.html is not None:
            body["Html"] = {"Data": email.html, "Charset": "UTF-8"}
        kwargs: dict[str, Any] = {
            "Source": self.sender,
            "Destination": {"ToAddresses": [email.to]},
            "Message": {"Subject": {"Data": email.subject, "Charset": "UTF-8"}, "Body": body},
            "Tags": [{"Name": k, "Value": v} for k, v in email.tags.items()],
        }
        if self.configuration_set:
            kwargs["ConfigurationSetName"] = self.configuration_set
        return self.client.send_email(**kwargs).get("MessageId")


def transport_from_env() -> EmailTransport | None:
    """`GETAUDITS_SES_SENDER` (and `GETAUDITS_SES_CONFIGURATION_SET`) in AWS;
    `GETAUDITS_MAIL_FILE` locally; neither means email is not configured."""
    sender = os.environ.get("GETAUDITS_SES_SENDER")
    if sender:
        return SesTransport(sender, os.environ.get("GETAUDITS_SES_CONFIGURATION_SET"))
    path = os.environ.get("GETAUDITS_MAIL_FILE")
    if path:
        return FileTransport(path)
    return None
