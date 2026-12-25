"""009 T29 (plan A17): the Cognito sign-in triggers allow only the methods a tenant offers, and a
custom sign-in finishes only with a proof the platform redeems."""

from __future__ import annotations

import io
import json
import runpy
import sys
import types
from typing import Any

import pytest
from lambdas.sign_in.handler import Refused, handler

TENANT = "a" * 32


def event(source: str, **request: Any) -> dict[str, Any]:
    attributes = {"custom:tenant_id": TENANT, "email": "ana@example.com"}
    return {"triggerSource": source, "request": {"userAttributes": attributes, **request}}


def rules(password: bool, mobile: bool):
    calls: list[tuple[str, str, dict[str, Any]]] = []

    def invoke(op: str, tenant: str, args: dict[str, Any]) -> Any:
        calls.append((op, tenant, args))
        return {"passwordSignIn": password, "mobileSignIn": mobile}

    return invoke, calls


def test_password_sign_in_needs_password_on():
    invoke, calls = rules(password=True, mobile=False)
    handler(event("PreAuthentication_Authentication"), None, invoke)
    assert calls == [("sign_in_rules", TENANT, {})]
    invoke, _ = rules(password=False, mobile=True)
    with pytest.raises(Refused):
        handler(event("PreAuthentication_Authentication"), None, invoke)


def test_an_unknown_email_passes_untouched_so_cognito_answers_as_a_wrong_password():
    invoke, calls = rules(password=False, mobile=False)
    unknown = {
        "triggerSource": "PreAuthentication_Authentication",
        "request": {"userAttributes": {}, "userNotFound": True},
    }
    assert handler(unknown, None, invoke) == unknown
    assert calls == []


def test_mobile_sign_in_needs_mobile_on():
    mobile = event("PreAuthentication_Authentication", validationData={"flow": "mobile"})
    invoke, _ = rules(password=False, mobile=True)
    handler(mobile, None, invoke)
    invoke, _ = rules(password=True, mobile=False)
    with pytest.raises(Refused):
        handler(mobile, None, invoke)


def test_a_uuid_tenant_id_is_accepted_like_the_pre_token_trigger():
    uuid_tenant = "0f8fad5b-d9cb-469f-a165-70867728950e"
    ev = event("PreAuthentication_Authentication")
    ev["request"]["userAttributes"]["custom:tenant_id"] = uuid_tenant
    invoke, calls = rules(password=True, mobile=False)
    handler(ev, None, invoke)
    assert calls[0][1] == uuid_tenant


def test_no_tenant_or_no_answer_from_the_platform_refuses():
    no_tenant = event("PreAuthentication_Authentication")
    no_tenant["request"]["userAttributes"]["custom:tenant_id"] = ""
    with pytest.raises(Refused):
        handler(no_tenant, None, rules(True, True)[0])

    def broken(*_: Any) -> Any:
        raise RuntimeError("down")

    with pytest.raises(Refused):
        handler(event("PreAuthentication_Authentication"), None, broken)


def test_define_issues_one_custom_challenge_then_tokens_only_for_a_right_answer():
    first = handler(event("DefineAuthChallenge_Authentication", session=[]), None)["response"]
    assert first == {
        "challengeName": "CUSTOM_CHALLENGE",
        "issueTokens": False,
        "failAuthentication": False,
    }
    right = [{"challengeName": "CUSTOM_CHALLENGE", "challengeResult": True}]
    done = handler(event("DefineAuthChallenge_Authentication", session=right), None)["response"]
    assert done == {"issueTokens": True, "failAuthentication": False}
    wrong = [{"challengeName": "CUSTOM_CHALLENGE", "challengeResult": False}]
    for session in (wrong, [{"challengeName": "SRP_A", "challengeResult": True}], right * 2):
        out = handler(event("DefineAuthChallenge_Authentication", session=session), None)
        assert out["response"] == {"issueTokens": False, "failAuthentication": True}
    unknown = event("DefineAuthChallenge_Authentication", session=[], userNotFound=True)
    assert handler(unknown, None)["response"]["failAuthentication"] is True


def test_create_puts_nothing_secret_in_the_challenge():
    out = handler(event("CreateAuthChallenge_Authentication", session=[]), None)["response"]
    assert out["privateChallengeParameters"] == {}
    assert out["publicChallengeParameters"] == {"kind": "proof"}


def test_verify_is_right_only_when_the_platform_redeems_the_proof():
    seen: list[Any] = []

    def invoke(op: str, tenant: str, args: dict[str, Any]) -> Any:
        seen.append((op, tenant, args))
        return {"right": args["proof"] == "f" * 32}

    good = event("VerifyAuthChallengeResponse_Authentication", challengeAnswer="f" * 32)
    assert handler(good, None, invoke)["response"] == {"answerCorrect": True}
    assert seen[0] == (
        "redeem_sign_in_proof",
        TENANT,
        {"email": "ana@example.com", "proof": "f" * 32},
    )
    bad = event("VerifyAuthChallengeResponse_Authentication", challengeAnswer="0" * 32)
    assert handler(bad, None, invoke)["response"] == {"answerCorrect": False}

    def broken(*_: Any) -> Any:
        raise RuntimeError("down")

    assert handler(good, None, broken)["response"] == {"answerCorrect": False}


def test_in_lambda_the_client_is_made_at_start_and_reused(monkeypatch: pytest.MonkeyPatch):
    # Loading boto3 during a request used up the 5 seconds Cognito waits (#678).
    made: list[str] = []

    class Client:
        def invoke(self, **_: Any) -> dict[str, Any]:
            result = {"ok": True, "result": {"passwordSignIn": True}}
            return {"Payload": io.BytesIO(json.dumps(result).encode())}

    fake = types.ModuleType("boto3")
    fake.client = lambda name: made.append(name) or Client()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "boto3", fake)
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "sign-in")
    monkeypatch.setenv("GETAUDITS_PLATFORM_FUNCTION", "platform-internal")
    started = runpy.run_module("lambdas.sign_in.handler")
    assert made == ["lambda"]
    for _ in range(2):
        started["handler"](event("PreAuthentication_Authentication"), None)
    assert made == ["lambda"]
