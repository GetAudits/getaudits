"""Text messages for mobile codes (feature 009 T29; FR-009-36; plan A17).

`SnsSms` publishes one transactional SMS through Amazon SNS with the sender id and the Indian DLT
entity and template ids (research R14 (e)). DLT registers each message text as its own
template, so the verify message can carry a second template id (`kind="verify"`). `FakeSms`
keeps the messages in memory and can append each one to a JSON lines file, so the local stack and
end-to-end tests can read the code. Both are synchronous; routes call them in a worker thread.
Leaving the SMS sandbox, the monthly spend limit
and the DLT registration are runbook steps (T31); without them nothing is configured and mobile
sign-in cannot be turned on.
"""

import json
import threading
from pathlib import Path
from typing import Any, Literal, Protocol

from botocore.exceptions import ClientError

Kind = Literal["sign_in", "verify"]


class SmsError(Exception):
    """The message could not be handed to the SMS service."""


class SmsSender(Protocol):
    def send(self, *, phone: str, message: str, kind: Kind = "sign_in") -> None:
        """Send `message` to `phone`, a number in E.164 form; `kind` picks the DLT template."""
        ...


class FakeSms:
    def __init__(self, log_path: Path | None = None) -> None:
        self.sent: list[dict[str, str]] = []
        self._log_path = log_path
        self._lock = threading.Lock()

    def send(self, *, phone: str, message: str, kind: Kind = "sign_in") -> None:
        del kind  # the fake has no templates
        with self._lock:
            entry = {"phone": phone, "message": message}
            self.sent.append(entry)
            if self._log_path is not None:
                with self._log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry) + "\n")


class SnsSms:
    def __init__(
        self,
        client: Any,
        *,
        sender_id: str = "",
        entity_id: str = "",
        template_id: str = "",
        verify_template_id: str = "",
    ) -> None:
        self._client = client
        self._templates: dict[str, str] = {
            "sign_in": template_id,
            "verify": verify_template_id or template_id,
        }
        self._attributes: dict[str, dict[str, str]] = {
            "AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}
        }
        for name, value in (
            ("AWS.SNS.SMS.SenderID", sender_id),
            ("AWS.MM.SMS.EntityId", entity_id),
        ):
            if value:
                self._attributes[name] = {"DataType": "String", "StringValue": value}

    def send(self, *, phone: str, message: str, kind: Kind = "sign_in") -> None:
        attributes = dict(self._attributes)
        if template := self._templates[kind]:
            attributes["AWS.MM.SMS.TemplateId"] = {"DataType": "String", "StringValue": template}
        try:
            self._client.publish(PhoneNumber=phone, Message=message, MessageAttributes=attributes)
        except ClientError as exc:
            raise SmsError("The SMS service refused or failed the message") from exc
