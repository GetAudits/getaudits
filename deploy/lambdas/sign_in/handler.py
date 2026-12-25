"""Cognito sign-in triggers (feature 009 T29; FR-009-35, 36; plan A17; research R14).

One function answers four triggers of the user pool:

- pre-authentication: refuses a sign-in the tenant does not offer. An attempt the platform marks
  as the mobile flow (`validationData.flow == "mobile"`, from its client metadata) needs mobile
  sign-in on; any other attempt is a password sign-in and needs password sign-in on.
- define auth challenge: a custom sign-in is one custom challenge; a right answer issues tokens,
  anything else fails. Any other challenge in the session fails.
- create auth challenge: the challenge carries nothing secret. The code went by SMS from the
  platform, which checks it and answers with a one-time proof.
- verify auth challenge response: the answer is right only when the platform redeems it as the
  person's live proof, so nobody can finish a custom sign-in without the platform.

The tenant comes from the user's `custom:tenant_id`. The platform internal function is invoked
directly (`GETAUDITS_PLATFORM_FUNCTION`); when it cannot answer, the sign-in is refused. Only the
standard library and boto3, which the Lambda runtime provides.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from functools import cache
from typing import Any

# The shapes the pre-token trigger and getaudits_shared accept: 32 lowercase hex, or a UUID.
TENANT = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
Invoke = Callable[[str, str, dict[str, Any]], Any]


class Refused(Exception):  # noqa: N818  (Cognito shows the message; the name reads as the outcome)
    """Raising from a pre-authentication trigger refuses the sign-in."""


@cache
def _client() -> Any:
    import boto3

    return boto3.client("lambda")


# In Lambda the client is made while the function starts, where the time does not count towards
# the 5 seconds Cognito waits for a trigger. Made during a request it used most of them (#678).
if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
    _client()


def _platform(op: str, tenant_id: str, args: dict[str, Any]) -> Any:
    answer = _client().invoke(
        FunctionName=os.environ["GETAUDITS_PLATFORM_FUNCTION"],
        InvocationType="RequestResponse",
        Payload=json.dumps({"op": op, "tenant_id": tenant_id, "args": args}),
    )
    if answer.get("FunctionError"):
        raise RuntimeError("the platform internal function failed")
    body = json.loads(answer["Payload"].read() or b"null")
    if not isinstance(body, dict) or body.get("ok") is not True:
        raise RuntimeError("the platform internal function refused")
    return body.get("result")


def _tenant(event: dict[str, Any]) -> str | None:
    tenant = event.get("request", {}).get("userAttributes", {}).get("custom:tenant_id", "")
    return tenant if TENANT.fullmatch(tenant) else None


def pre_authentication(event: dict[str, Any], invoke: Invoke) -> dict[str, Any]:
    # An unknown email still reaches this trigger (the pool hides whether users exist). Let it
    # through untouched: Cognito then answers as for a wrong password, so neither the message nor
    # an organisation's rules tell anyone who has an account (013 T9).
    if event.get("request", {}).get("userNotFound"):
        return event
    tenant = _tenant(event)
    if tenant is None:
        raise Refused("This account belongs to no organisation.")
    try:
        rules = invoke("sign_in_rules", tenant, {})
    except Exception as exc:
        raise Refused("Sign-in is not available now. Try again.") from exc
    data = event.get("request", {}).get("validationData") or {}
    if data.get("flow") == "mobile":
        if not rules.get("mobileSignIn"):
            raise Refused("This organisation does not sign in by mobile.")
    elif not rules.get("passwordSignIn"):
        raise Refused("This organisation signs in by mobile number. Use your sign-in address.")
    return event


def define_challenge(event: dict[str, Any]) -> dict[str, Any]:
    request = event.get("request", {})
    session = request.get("session") or []
    response = {"issueTokens": False, "failAuthentication": True}
    if request.get("userNotFound"):
        pass
    elif not session:
        response = {
            "challengeName": "CUSTOM_CHALLENGE",
            "issueTokens": False,
            "failAuthentication": False,
        }
    elif (
        len(session) == 1
        and session[0].get("challengeName") == "CUSTOM_CHALLENGE"
        and session[0].get("challengeResult") is True
    ):
        response = {"issueTokens": True, "failAuthentication": False}
    event["response"] = response
    return event


def create_challenge(event: dict[str, Any]) -> dict[str, Any]:
    event["response"] = {
        "publicChallengeParameters": {"kind": "proof"},
        "privateChallengeParameters": {},
        "challengeMetadata": "PROOF",
    }
    return event


def verify_challenge(event: dict[str, Any], invoke: Invoke) -> dict[str, Any]:
    request = event.get("request", {})
    tenant = _tenant(event)
    email = request.get("userAttributes", {}).get("email", "")
    answer = request.get("challengeAnswer", "")
    right = False
    if tenant and email and isinstance(answer, str) and answer:
        try:
            right = bool(
                invoke("redeem_sign_in_proof", tenant, {"email": email, "proof": answer})["right"]
            )
        except Exception:
            right = False
    event["response"] = {"answerCorrect": right}
    return event


def handler(event: dict[str, Any], _context: Any, invoke: Invoke | None = None) -> dict[str, Any]:
    call = invoke or _platform
    source = event.get("triggerSource", "")
    if source == "PreAuthentication_Authentication":
        return pre_authentication(event, call)
    if source == "DefineAuthChallenge_Authentication":
        return define_challenge(event)
    if source == "CreateAuthChallenge_Authentication":
        return create_challenge(event)
    if source == "VerifyAuthChallengeResponse_Authentication":
        return verify_challenge(event, call)
    return event
