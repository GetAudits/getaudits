"""Identity provider (feature 002, plan A11): creates and controls sign-in accounts.

`CognitoIdentity` calls the Cognito admin operations through boto3 (research R3, R4). `FakeIdentity`
keeps accounts in memory, and can append each invitation to a JSON lines file so the local stack
and end-to-end tests can read it. Both are synchronous; routes call them in a worker thread.
"""

import json
import threading
import uuid
from pathlib import Path
from typing import Any, Protocol

from botocore.exceptions import ClientError


class IdentityError(Exception):
    """`code` is one of identity_exists, identity_not_found, identity_unavailable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class IdentityProvider(Protocol):
    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        """Create the account, send the invitation, and return the account's subject."""
        ...

    def resend(self, *, email: str) -> None: ...

    def disable(self, *, email: str) -> None: ...

    def enable(self, *, email: str) -> None: ...


class FakeIdentity:
    def __init__(self, log_path: Path | None = None) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self._log_path = log_path
        self._lock = threading.Lock()

    def _log(self, event: dict[str, Any]) -> None:
        if self._log_path is not None:
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event) + "\n")

    def _get(self, email: str) -> dict[str, Any]:
        user = self.users.get(email)
        if user is None:
            raise IdentityError("identity_not_found", "No sign-in account for this email")
        return user

    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        with self._lock:
            if email in self.users:
                raise IdentityError("identity_exists", "A sign-in account exists for this email")
            sub = f"fake-{uuid.uuid4().hex}"
            self.users[email] = {"sub": sub, "enabled": True, "tenant_id": tenant_id}
            self._log({"event": "invite", "email": email, "sub": sub, "tenant_id": tenant_id})
            return sub

    def resend(self, *, email: str) -> None:
        with self._lock:
            self._log({"event": "resend", "email": email, "sub": self._get(email)["sub"]})

    def disable(self, *, email: str) -> None:
        with self._lock:
            self._get(email)["enabled"] = False

    def enable(self, *, email: str) -> None:
        with self._lock:
            self._get(email)["enabled"] = True


_KNOWN_ERRORS = {
    "UsernameExistsException": "identity_exists",
    "UserNotFoundException": "identity_not_found",
}


class CognitoIdentity:
    def __init__(self, client: Any, user_pool_id: str) -> None:
        self._client = client
        self._pool = user_pool_id

    def _call(self, operation: str, **params: Any) -> dict[str, Any]:
        try:
            return getattr(self._client, operation)(UserPoolId=self._pool, **params)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            raise IdentityError(
                _KNOWN_ERRORS.get(code, "identity_unavailable"),
                "The sign-in service refused or failed the request",
            ) from exc

    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        result = self._call(
            "admin_create_user",
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
                {"Name": "given_name", "Value": first_name},
                {"Name": "family_name", "Value": last_name},
                {"Name": "custom:tenant_id", "Value": tenant_id},
            ],
            DesiredDeliveryMediums=["EMAIL"],
        )
        attributes = result.get("User", {}).get("Attributes", [])
        sub = next((a["Value"] for a in attributes if a["Name"] == "sub"), None)
        if not sub:
            raise IdentityError("identity_unavailable", "The sign-in service returned no subject")
        return sub

    def resend(self, *, email: str) -> None:
        self._call("admin_create_user", Username=email, MessageAction="RESEND")

    def disable(self, *, email: str) -> None:
        self._call("admin_disable_user", Username=email)

    def enable(self, *, email: str) -> None:
        self._call("admin_enable_user", Username=email)
