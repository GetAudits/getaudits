"""Access token checking (Cognito access tokens, or the fake issuer in tests)."""

from collections.abc import Callable
from typing import Any

import jwt
from fastapi import Request
from jwt import PyJWKClient, PyJWKSet, PyJWTError
from pydantic import BaseModel

from getaudits_shared.db import validate_tenant_id
from getaudits_shared.errors import ApiError


class Claims(BaseModel):
    sub: str
    tenant_id: str
    token_use: str
    exp: int
    # The same in every token of one sign-in (031); empty when the issuer sends none.
    origin_jti: str = ""


def _unauthorized(code: str, message: str) -> ApiError:
    return ApiError(401, code, message)


class TokenVerifier:
    """Checks signature, issuer, client id, token_use == access, and expiry."""

    def __init__(
        self,
        issuer: str,
        client_id: str,
        jwks_url: str,
        *,
        jwks_fetcher: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self.issuer = issuer
        self.client_id = client_id
        self.jwks_url = jwks_url
        self._fetcher = jwks_fetcher
        self._client = None if jwks_fetcher else PyJWKClient(jwks_url, cache_keys=True)

    def _key_for(self, token: str) -> Any:
        if self._client is not None:
            return self._client.get_signing_key_from_jwt(token).key
        kid = jwt.get_unverified_header(token).get("kid")
        assert self._fetcher is not None  # noqa: S101  (narrowing for the type checker)
        for key in PyJWKSet.from_dict(self._fetcher()).keys:
            if key.key_id == kid:
                return key.key
        raise PyJWTError("signing key not found")

    def verify(self, token: str) -> Claims:
        try:
            payload = jwt.decode(
                token,
                self._key_for(token),
                algorithms=["RS256"],
                issuer=self.issuer,
                options={"require": ["exp", "iss", "sub"], "verify_aud": False},
            )
        except jwt.ExpiredSignatureError as exc:
            raise _unauthorized("token_expired", "Token has expired") from exc
        except PyJWTError as exc:
            raise _unauthorized("invalid_token", "Token is not valid") from exc
        if payload.get("token_use") != "access":
            raise _unauthorized("invalid_token", "Token is not an access token")
        if payload.get("client_id") != self.client_id:
            raise _unauthorized("invalid_token", "Token was issued to another client")
        raw_tenant = payload.get("tenant_id")
        if not isinstance(raw_tenant, str) or not raw_tenant:
            raise _unauthorized("missing_tenant", "Token has no tenant_id claim")
        try:
            tenant_id = validate_tenant_id(raw_tenant)
        except ValueError as exc:
            raise _unauthorized("invalid_token", "Token tenant_id is not valid") from exc
        return Claims(
            sub=payload["sub"],
            tenant_id=tenant_id,
            token_use="access",  # noqa: S106  (a claim value, not a credential)
            exp=int(payload["exp"]),
            origin_jti=str(payload.get("origin_jti") or ""),
        )


def current_claims(request: Request) -> Claims:
    """FastAPI dependency. The app stores its verifier at app.state.token_verifier."""
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized("missing_token", "Bearer token required")
    verifier: TokenVerifier = request.app.state.token_verifier
    return verifier.verify(token.strip())
