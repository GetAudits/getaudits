"""Identity provider (feature 002, plan A11): creates and controls sign-in accounts.

`CognitoIdentity` calls the Cognito admin operations through boto3 (research R3, R4). `FakeIdentity`
keeps accounts in memory, and can append each invitation to a JSON lines file so the local stack
and end-to-end tests can read it. Both are synchronous; routes call them in a worker thread.

009 T29 (plan A17) adds two calls. `sign_in_with_proof` finishes a mobile code sign-in: the
platform has checked the code and answers Cognito's custom challenge with a one-time proof that
the verify trigger redeems. `change_password` changes a signed-in person's own password with their
access token, so Cognito checks the current one.

013 T9 adds GetAudits' own email and password sign-in. `sign_in_with_password` checks the
password with Cognito's admin flow (`ADMIN_USER_PASSWORD_AUTH`, only callable with AWS
credentials, so the browser never signs in to Cognito itself); an invited person whose password is
temporary gets a `PasswordChallenge` instead of tokens, and `set_new_password` answers it.
"""

import base64
import hashlib
import hmac
import json
import secrets
import struct
import threading
import time
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from botocore.exceptions import ClientError


class IdentityError(Exception):
    """`code` is one of identity_exists, identity_not_found, identity_unavailable,
    identity_refused (a wrong password or proof), identity_code_wrong (a wrong second step
    code), identity_weak_password, identity_busy,
    identity_blocked (the pre-authentication trigger refused; the message says why) and
    identity_reset_required (the password must be reset first)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class IdentityProvider(Protocol):
    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        """Create the account, send the invitation, and return the account's subject."""
        ...

    def resend(self, *, email: str) -> None: ...

    def account_tenant(self, *, email: str) -> str | None:
        """The organisation the address's account belongs to, or None when it has none."""

    def create(
        self, *, email: str, first_name: str, last_name: str, tenant_id: str, password: str
    ) -> str:
        """An account with the password its owner chose, and no email about it (033). An account
        of the same organisation is taken up: the caller has checked that nobody there has it."""

    def set_password(self, *, email: str, password: str) -> None:
        """The person's own choice, in place of a temporary password (033)."""

    def disable(self, *, email: str) -> None: ...

    def enable(self, *, email: str) -> None: ...

    def sign_in_with_proof(
        self, *, email: str, subject: str, proof: str, client_id: str
    ) -> "Tokens": ...

    def change_password(self, *, access_token: str, previous: str, proposed: str) -> None: ...

    def sign_in_with_password(
        self, *, email: str, password: str, client_id: str
    ) -> "Tokens | PasswordChallenge | SecondStepChallenge": ...

    def set_new_password(
        self, *, email: str, session: str, proposed: str, client_id: str
    ) -> "Tokens": ...

    def begin_second_step(self, *, email: str, access_token: str) -> str:
        """A new key for the person's authenticator app; nothing changes until a right code."""
        ...

    def confirm_second_step(self, *, email: str, access_token: str, code: str) -> None: ...

    def answer_second_step(
        self, *, email: str, session: str, code: str, client_id: str
    ) -> "Tokens": ...

    def remove_second_step(self, *, email: str) -> None: ...

    def refresh(self, *, refresh_token: str, client_id: str) -> "Tokens": ...

    def end_session(self, *, refresh_token: str, client_id: str) -> None: ...


@dataclass(frozen=True)
class Tokens:
    id_token: str
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True)
class PasswordChallenge:
    """The password was right but is temporary: the person sets a new one with this session."""

    session: str


@dataclass(frozen=True)
class SecondStepChallenge:
    """The password was right; the person's authenticator code is still needed (031)."""

    session: str


def totp(key: str, at: float) -> str:
    """The six digits an authenticator app shows (RFC 6238); used by the local identity only."""
    raw = base64.b32decode(key + "=" * (-len(key) % 8))
    digest = hmac.new(raw, struct.pack(">Q", int(at // 30)), hashlib.sha1).digest()
    start = digest[-1] & 15
    number = struct.unpack(">I", digest[start : start + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def _post_local(url: str, body: dict[str, Any]) -> dict[str, Any]:
    if not url.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise IdentityError("identity_unavailable", "The fake issuer must be on this machine")
    request = urllib.request.Request(  # noqa: S310  (this machine only, checked above)
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as answer:  # noqa: S310  (as above)
        return json.loads(answer.read())


class FakeIdentity:
    """Accounts in memory. Code sign-ins mint a token from the local fake issuer when one is
    given (local stack), else return placeholder tokens (unit tests)."""

    def __init__(self, log_path: Path | None = None, issuer_url: str = "") -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self.passwords: dict[str, str] = {}
        self.proofs: list[dict[str, str]] = []
        # Email sign-in (013 T9): each account's password and whether it is still temporary.
        self.sign_in_passwords: dict[str, str] = {}
        self.temporary: set[str] = set()
        self.blocked: dict[str, str] = {}
        # Refresh tokens handed out and not ended, with their account's subject.
        self.sessions: dict[str, str] = {}
        # The session id each refresh token puts in its access tokens, as Cognito does (031).
        self.origins: dict[str, str] = {}
        # Second steps (031): keys being set up, keys in use, and passwords waiting for a code.
        self.pending_keys: dict[str, str] = {}
        self.second_steps: dict[str, str] = {}
        self.waiting: dict[str, str] = {}
        self._log_path = log_path
        self._issuer_url = issuer_url
        self._lock = threading.Lock()
        # The local stack runs the API and the internal app as two processes: each reads the
        # accounts the other made from the log (033 T3).
        self._writer = uuid.uuid4().hex
        self._read_to = 0

    def _log(self, event: dict[str, Any]) -> None:
        if self._log_path is not None:
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({**event, "writer": self._writer}) + "\n")

    def _catch_up(self) -> None:
        """Take over accounts and passwords another process wrote to the log since last time."""
        if self._log_path is None or not self._log_path.exists():
            return
        if self._log_path.stat().st_size < self._read_to:  # a fresh stack emptied it
            self._read_to = 0
        with self._log_path.open("rb") as fh:
            fh.seek(self._read_to)
            for line in fh:
                if not line.endswith(b"\n"):
                    break  # still being written
                self._read_to += len(line)
                event = json.loads(line)
                if event.get("writer") == self._writer:
                    continue
                email = event.get("email", "")
                if event.get("event") == "invite":
                    account = {"sub": event["sub"], "enabled": True}
                    self.users.setdefault(email, {**account, "tenant_id": event["tenant_id"]})
                elif event.get("event") == "password":
                    self.sign_in_passwords[email] = event["password"]
                    self.temporary.discard(email)

    def _get(self, email: str) -> dict[str, Any]:
        self._catch_up()
        user = self.users.get(email)
        if user is None:
            raise IdentityError("identity_not_found", "No sign-in account for this email")
        return user

    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        with self._lock:
            self._catch_up()
            if email in self.users:
                raise IdentityError("identity_exists", "A sign-in account exists for this email")
            sub = f"fake-{uuid.uuid4().hex}"
            self.users[email] = {"sub": sub, "enabled": True, "tenant_id": tenant_id}
            self._log({"event": "invite", "email": email, "sub": sub, "tenant_id": tenant_id})
            return sub

    def account_tenant(self, *, email: str) -> str | None:
        self._catch_up()
        user = self.users.get(email)
        return user["tenant_id"] if user else None

    def create(
        self, *, email: str, first_name: str, last_name: str, tenant_id: str, password: str
    ) -> str:
        if self.account_tenant(email=email) != tenant_id:
            self.invite(
                email=email, first_name=first_name, last_name=last_name, tenant_id=tenant_id
            )
        self.set_password(email=email, password=password)
        return self._get(email)["sub"]

    def set_password(self, *, email: str, password: str) -> None:
        with self._lock:
            self._get(email)
            if len(password) < 8:
                raise IdentityError("identity_weak_password", "The password is too weak")
            self.sign_in_passwords[email] = password
            self.temporary.discard(email)
            self._log({"event": "password", "email": email, "password": password})

    def resend(self, *, email: str) -> None:
        with self._lock:
            self._log({"event": "resend", "email": email, "sub": self._get(email)["sub"]})

    def disable(self, *, email: str) -> None:
        with self._lock:
            self._get(email)["enabled"] = False

    def enable(self, *, email: str) -> None:
        with self._lock:
            self._get(email)["enabled"] = True

    def sign_in_with_proof(self, *, email: str, subject: str, proof: str, client_id: str) -> Tokens:
        with self._lock:
            self.proofs.append({"email": email, "proof": proof, "client_id": client_id})
        return self._mint(subject, f"fake-refresh-{uuid.uuid4().hex}")

    def _code_right(self, key: str | None, code: str) -> bool:
        now = time.time()
        return key is not None and code in {totp(key, now + drift) for drift in (-30, 0, 30)}

    def begin_second_step(self, *, email: str, access_token: str) -> str:
        with self._lock:
            key = base64.b32encode(secrets.token_bytes(20)).decode()
            self.pending_keys[email] = key
            return key

    def confirm_second_step(self, *, email: str, access_token: str, code: str) -> None:
        with self._lock:
            if not self._code_right(self.pending_keys.get(email), code):
                raise IdentityError("identity_code_wrong", "The code is wrong")
            self.second_steps[email] = self.pending_keys.pop(email)

    def answer_second_step(self, *, email: str, session: str, code: str, client_id: str) -> Tokens:
        with self._lock:
            if self.waiting.get(session) != email:
                raise IdentityError("identity_refused", "The sign-in has expired")
            if not self._code_right(self.second_steps.get(email), code):
                raise IdentityError("identity_code_wrong", "The code is wrong")
            del self.waiting[session]
        return self._tokens_for(email)

    def remove_second_step(self, *, email: str) -> None:
        with self._lock:
            self.second_steps.pop(email, None)

    def _tokens_for(self, email: str) -> Tokens:
        return self._mint(self._get(email)["sub"], f"fake-refresh-{uuid.uuid4().hex}")

    def _mint(self, subject: str, refresh: str) -> Tokens:
        with self._lock:
            self.sessions[refresh] = subject
            origin = self.origins.setdefault(refresh, str(uuid.uuid4()))
        if self._issuer_url:
            asked = {"sub": subject, "origin_jti": origin}
            access = _post_local(f"{self._issuer_url}/token", asked)["access_token"]
            return Tokens(access, access, refresh, 3600)
        return Tokens(f"fake-id-{subject}", f"fake-access-{subject}", refresh, 3600)

    def refresh(self, *, refresh_token: str, client_id: str) -> Tokens:
        subject = self.sessions.get(refresh_token)
        disabled = {u["sub"] for u in self.users.values() if not u["enabled"]}
        if subject is None or subject in disabled:
            raise IdentityError("identity_refused", "The session has ended")
        return self._mint(subject, refresh_token)

    def end_session(self, *, refresh_token: str, client_id: str) -> None:
        with self._lock:
            self.sessions.pop(refresh_token, None)

    def sign_in_with_password(
        self, *, email: str, password: str, client_id: str
    ) -> Tokens | PasswordChallenge | SecondStepChallenge:
        with self._lock:
            self._catch_up()
            if email in self.blocked:
                raise IdentityError("identity_blocked", self.blocked[email])
            if email not in self.users or self.sign_in_passwords.get(email) != password:
                raise IdentityError("identity_refused", "The email or password is wrong")
            if email in self.temporary:
                return PasswordChallenge(session=f"fake-session-{email}")
            if email in self.second_steps:
                session = f"fake-second-{uuid.uuid4().hex}"
                self.waiting[session] = email
                return SecondStepChallenge(session=session)
        return self._tokens_for(email)

    def set_new_password(
        self, *, email: str, session: str, proposed: str, client_id: str
    ) -> Tokens:
        with self._lock:
            if session != f"fake-session-{email}" or email not in self.temporary:
                raise IdentityError("identity_refused", "The sign-in has expired")
            if len(proposed) < 10:
                raise IdentityError("identity_weak_password", "The password is too weak")
            self.sign_in_passwords[email] = proposed
            self.temporary.discard(email)
        return self._tokens_for(email)

    def change_password(self, *, access_token: str, previous: str, proposed: str) -> None:
        with self._lock:
            if self.passwords.get(access_token, previous) != previous:
                raise IdentityError("identity_refused", "The current password is wrong")
            if len(proposed) < 10:
                raise IdentityError("identity_weak_password", "The new password is too weak")
            self.passwords[access_token] = proposed


_KNOWN_ERRORS = {
    "UsernameExistsException": "identity_exists",
    "UserLambdaValidationException": "identity_blocked",
    "PasswordResetRequiredException": "identity_reset_required",
    "UserNotFoundException": "identity_not_found",
    "NotAuthorizedException": "identity_refused",
    "InvalidPasswordException": "identity_weak_password",
    "CodeMismatchException": "identity_code_wrong",
    "EnableSoftwareTokenMFAException": "identity_code_wrong",
    "ExpiredCodeException": "identity_refused",
    "LimitExceededException": "identity_busy",
    "TooManyRequestsException": "identity_busy",
}


def _error(exc: ClientError) -> IdentityError:
    code = exc.response.get("Error", {}).get("Code", "")
    return IdentityError(
        _KNOWN_ERRORS.get(code, "identity_unavailable"),
        "The sign-in service refused or failed the request",
    )


class CognitoIdentity:
    def __init__(self, client: Any, user_pool_id: str) -> None:
        self._client = client
        self._pool = user_pool_id

    def _call(self, operation: str, **params: Any) -> dict[str, Any]:
        try:
            return getattr(self._client, operation)(UserPoolId=self._pool, **params)
        except ClientError as exc:
            raise _error(exc) from exc

    def invite(self, *, email: str, first_name: str, last_name: str, tenant_id: str) -> str:
        return self._create(
            email, first_name, last_name, tenant_id, DesiredDeliveryMediums=["EMAIL"]
        )

    def _create(
        self, email: str, first_name: str, last_name: str, tenant_id: str, **delivery: Any
    ) -> str:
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
            **delivery,
        )
        attributes = result.get("User", {}).get("Attributes", [])
        sub = next((a["Value"] for a in attributes if a["Name"] == "sub"), None)
        if not sub:
            raise IdentityError("identity_unavailable", "The sign-in service returned no subject")
        return sub

    def _account(self, email: str) -> dict[str, str] | None:
        try:
            found = self._call("admin_get_user", Username=email)
        except IdentityError as exc:
            if exc.code == "identity_not_found":
                return None
            raise
        return {a["Name"]: a["Value"] for a in found.get("UserAttributes", [])}

    def account_tenant(self, *, email: str) -> str | None:
        account = self._account(email)
        return None if account is None else account.get("custom:tenant_id", "")

    def create(
        self, *, email: str, first_name: str, last_name: str, tenant_id: str, password: str
    ) -> str:
        account = self._account(email)
        if account is None:
            subject = self._create(
                email, first_name, last_name, tenant_id, MessageAction="SUPPRESS"
            )
        elif account.get("custom:tenant_id") == tenant_id:
            subject = account["sub"]
        else:
            raise IdentityError("identity_exists", "A sign-in account exists for this email")
        self.set_password(email=email, password=password)
        return subject

    def set_password(self, *, email: str, password: str) -> None:
        self._call("admin_set_user_password", Username=email, Password=password, Permanent=True)

    def resend(self, *, email: str) -> None:
        self._call("admin_create_user", Username=email, MessageAction="RESEND")

    def disable(self, *, email: str) -> None:
        self._call("admin_disable_user", Username=email)

    def enable(self, *, email: str) -> None:
        self._call("admin_enable_user", Username=email)

    def sign_in_with_proof(self, *, email: str, subject: str, proof: str, client_id: str) -> Tokens:
        # Marked as the mobile flow for the pre-authentication trigger (research R14 (d)).
        started = self._call(
            "admin_initiate_auth",
            ClientId=client_id,
            AuthFlow="CUSTOM_AUTH",
            AuthParameters={"USERNAME": email},
            ClientMetadata={"flow": "mobile"},
        )
        if started.get("ChallengeName") != "CUSTOM_CHALLENGE":
            raise IdentityError("identity_unavailable", "The sign-in service sent no challenge")
        answered = self._call(
            "admin_respond_to_auth_challenge",
            ClientId=client_id,
            ChallengeName="CUSTOM_CHALLENGE",
            Session=started["Session"],
            ChallengeResponses={"USERNAME": email, "ANSWER": proof},
            ClientMetadata={"flow": "mobile"},
        )
        result = answered.get("AuthenticationResult")
        if not result:
            raise IdentityError("identity_refused", "The sign-in service did not accept the code")
        return Tokens(
            id_token=result["IdToken"],
            access_token=result["AccessToken"],
            refresh_token=result["RefreshToken"],
            expires_in=int(result["ExpiresIn"]),
        )

    @staticmethod
    def _tokens(result: dict[str, Any]) -> Tokens:
        return Tokens(
            id_token=result["IdToken"],
            access_token=result["AccessToken"],
            refresh_token=result["RefreshToken"],
            expires_in=int(result["ExpiresIn"]),
        )

    def sign_in_with_password(
        self, *, email: str, password: str, client_id: str
    ) -> Tokens | PasswordChallenge | SecondStepChallenge:
        try:
            # Cognito runs the pre-authentication trigger, which applies the tenant's rules.
            answer = self._client.admin_initiate_auth(
                UserPoolId=self._pool,
                ClientId=client_id,
                AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": email, "PASSWORD": password},
            )
        except ClientError as exc:
            error = exc.response.get("Error", {})
            if error.get("Code") == "UserLambdaValidationException":
                # "PreAuthentication failed with error <the trigger's message>."
                message = str(error.get("Message", "")).split("failed with error ", 1)[-1]
                raise IdentityError("identity_blocked", message.strip().rstrip(".") + ".") from exc
            if error.get("Code") == "UserNotFoundException":
                # The same answer as a wrong password: the page says nothing about who exists.
                raise IdentityError("identity_refused", "The email or password is wrong") from exc
            raise _error(exc) from exc
        if answer.get("ChallengeName") == "NEW_PASSWORD_REQUIRED":
            return PasswordChallenge(session=answer["Session"])
        if answer.get("ChallengeName") == "SOFTWARE_TOKEN_MFA":
            return SecondStepChallenge(session=answer["Session"])
        result = answer.get("AuthenticationResult")
        if not result:
            raise IdentityError("identity_unavailable", "The sign-in service sent no tokens")
        return self._tokens(result)

    def set_new_password(
        self, *, email: str, session: str, proposed: str, client_id: str
    ) -> Tokens:
        answer = self._call(
            "admin_respond_to_auth_challenge",
            ClientId=client_id,
            ChallengeName="NEW_PASSWORD_REQUIRED",
            Session=session,
            ChallengeResponses={"USERNAME": email, "NEW_PASSWORD": proposed},
        )
        result = answer.get("AuthenticationResult")
        if not result:
            raise IdentityError("identity_unavailable", "The sign-in service sent no tokens")
        return self._tokens(result)

    def begin_second_step(self, *, email: str, access_token: str) -> str:
        try:
            return self._client.associate_software_token(AccessToken=access_token)["SecretCode"]
        except ClientError as exc:
            raise _error(exc) from exc

    def confirm_second_step(self, *, email: str, access_token: str, code: str) -> None:
        try:
            answer = self._client.verify_software_token(
                AccessToken=access_token, UserCode=code, FriendlyDeviceName="Authenticator app"
            )
        except ClientError as exc:
            raise _error(exc) from exc
        if answer.get("Status") != "SUCCESS":
            raise IdentityError("identity_code_wrong", "The code is wrong")
        self._call(
            "admin_set_user_mfa_preference",
            Username=email,
            SoftwareTokenMfaSettings={"Enabled": True, "PreferredMfa": True},
        )

    def answer_second_step(self, *, email: str, session: str, code: str, client_id: str) -> Tokens:
        answer = self._call(
            "admin_respond_to_auth_challenge",
            ClientId=client_id,
            ChallengeName="SOFTWARE_TOKEN_MFA",
            Session=session,
            ChallengeResponses={"USERNAME": email, "SOFTWARE_TOKEN_MFA_CODE": code},
        )
        result = answer.get("AuthenticationResult")
        if not result:
            raise IdentityError("identity_unavailable", "The sign-in service sent no tokens")
        return self._tokens(result)

    def remove_second_step(self, *, email: str) -> None:
        self._call(
            "admin_set_user_mfa_preference",
            Username=email,
            SoftwareTokenMfaSettings={"Enabled": False, "PreferredMfa": False},
        )
        try:
            self._client.admin_delete_software_token(UserPoolId=self._pool, Username=email)
        except ClientError as exc:
            # Off is what matters; without a key left there is nothing to delete.
            if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                raise _error(exc) from exc

    def change_password(self, *, access_token: str, previous: str, proposed: str) -> None:
        # Cognito checks the current password; needs the aws.cognito.signin.user.admin scope.
        try:
            self._client.change_password(
                AccessToken=access_token, PreviousPassword=previous, ProposedPassword=proposed
            )
        except ClientError as exc:
            raise _error(exc) from exc

    def refresh(self, *, refresh_token: str, client_id: str) -> Tokens:
        answer = self._call(
            "admin_initiate_auth",
            ClientId=client_id,
            AuthFlow="REFRESH_TOKEN_AUTH",
            AuthParameters={"REFRESH_TOKEN": refresh_token},
        )
        result = answer.get("AuthenticationResult")
        if not result:
            raise IdentityError("identity_refused", "The session has ended")
        # Cognito sends no new refresh token unless rotation is on; the one held stays good.
        return self._tokens({"RefreshToken": refresh_token, **result})

    def end_session(self, *, refresh_token: str, client_id: str) -> None:
        try:
            self._client.revoke_token(Token=refresh_token, ClientId=client_id)
        except ClientError as exc:
            raise _error(exc) from exc
