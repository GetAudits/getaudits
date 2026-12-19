"""Access grants for module services (ADR-005; feature 003 plan A2 to A5).

The platform service signs a short-lived grant (ES256 JWT) that carries the caller's usable
permission capsules, reduced to one service's feature rows and scope dimensions. The host sends
it as `X-Access-Grant`. A module service verifies the Cognito token first, then the grant, and
checks actions and scope from it, so it never reads the platform schema or calls the platform
while handling a request.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from fastapi import Depends, Request
from jwt import PyJWKClient, PyJWKSet, PyJWTError
from jwt.algorithms import ECAlgorithm
from pydantic import BaseModel, Field

from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError

ISSUER = "getaudits-platform"
ALGORITHM = "ES256"
GRANT_TTL_SECONDS = 300
HEADER = "X-Access-Grant"


class GrantCapsule(BaseModel):
    """One usable permission capsule, reduced to a service's rows and dimensions."""

    policy_id: str
    grants: dict[str, list[str]] = Field(default_factory=dict)  # feature -> actions
    checklist_ids: list[str] = Field(default_factory=list)  # empty: no restriction


class GrantClaims(BaseModel):
    sub: str
    tenant_id: str
    user_id: str
    user_name: str
    licence: str
    owner: bool = False
    service: str
    capsules: list[GrantCapsule] = Field(default_factory=list)
    exp: int = 0


class Signer(Protocol):
    kid: str

    def sign(self, message: bytes) -> bytes:
        """Raw 64-byte r||s ES256 signature of `message`."""
        ...

    def public_key(self) -> ec.EllipticCurvePublicKey: ...


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _kid(public_key: ec.EllipticCurvePublicKey) -> str:
    der = public_key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return hashlib.sha256(der).hexdigest()[:16]


def _raw_signature(der: bytes) -> bytes:
    r, s = decode_dss_signature(der)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


class LocalSigner:
    """ES256 with a key held in memory (local stack and tests)."""

    def __init__(self, private_key: ec.EllipticCurvePrivateKey) -> None:
        if not isinstance(private_key.curve, ec.SECP256R1):
            raise ValueError("access grant keys must be P-256")
        self._key = private_key
        self.kid = _kid(private_key.public_key())

    @classmethod
    def generate(cls) -> LocalSigner:
        return cls(ec.generate_private_key(ec.SECP256R1()))

    @classmethod
    def from_pem_file(cls, path: Path) -> LocalSigner:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ValueError("access grant key file must hold an EC private key")
        return cls(key)

    @staticmethod
    def write_new_key(path: Path) -> None:
        key = ec.generate_private_key(ec.SECP256R1())
        path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )

    def sign(self, message: bytes) -> bytes:
        return _raw_signature(self._key.sign(message, ec.ECDSA(hashes.SHA256())))

    def public_key(self) -> ec.EllipticCurvePublicKey:
        return self._key.public_key()


class KmsSigner:
    """ES256 with an AWS KMS asymmetric key (ECC_NIST_P256, SIGN_VERIFY).

    `client` is a boto3 KMS client. KMS answers DER signatures; JWT needs raw r||s.
    """

    def __init__(self, client: Any, key_id: str) -> None:
        self._client = client
        self._key_id = key_id
        self._public: ec.EllipticCurvePublicKey | None = None
        self.kid = _kid(self.public_key())

    def sign(self, message: bytes) -> bytes:
        result = self._client.sign(
            KeyId=self._key_id,
            Message=message,
            MessageType="RAW",
            SigningAlgorithm="ECDSA_SHA_256",
        )
        return _raw_signature(result["Signature"])

    def public_key(self) -> ec.EllipticCurvePublicKey:
        if self._public is None:
            der = self._client.get_public_key(KeyId=self._key_id)["PublicKey"]
            key = serialization.load_der_public_key(der)
            if not isinstance(key, ec.EllipticCurvePublicKey):
                raise ValueError("KMS key is not an EC key")
            self._public = key
        return self._public


def jwks_of(signer: Signer) -> dict[str, Any]:
    jwk = ECAlgorithm.to_jwk(signer.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": signer.kid, "alg": ALGORITHM, "use": "sig"}]}


def issue_grant(
    signer: Signer,
    claims: GrantClaims,
    *,
    now: int | None = None,
    ttl: int = GRANT_TTL_SECONDS,
) -> str:
    issued = int(time.time()) if now is None else now
    header = {"alg": ALGORITHM, "typ": "JWT", "kid": signer.kid}
    payload = {
        "iss": ISSUER,
        "aud": claims.service,
        "sub": claims.sub,
        "tid": claims.tenant_id,
        "uid": claims.user_id,
        "name": claims.user_name,
        "lic": claims.licence,
        "own": claims.owner,
        "caps": [
            {"p": c.policy_id, "g": c.grants, **({"k": c.checklist_ids} if c.checklist_ids else {})}
            for c in claims.capsules
        ],
        "iat": issued,
        "exp": issued + ttl,
        "jti": secrets.token_hex(8),
    }
    signing_input = ".".join(
        _b64(json.dumps(part, separators=(",", ":"), sort_keys=True).encode())
        for part in (header, payload)
    )
    return f"{signing_input}.{_b64(signer.sign(signing_input.encode('ascii')))}"


class GrantVerifier:
    """Checks a grant for one service against the platform's public keys."""

    def __init__(
        self,
        service: str,
        jwks_url: str = "",
        *,
        jwks_fetcher: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        if not jwks_url and jwks_fetcher is None:
            raise ValueError("a JWKS url or fetcher is required")
        self.service = service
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
        raise PyJWTError("grant key not found")

    def verify(self, token: str, claims: Claims) -> GrantClaims:
        try:
            payload = jwt.decode(
                token,
                self._key_for(token),
                algorithms=[ALGORITHM],
                issuer=ISSUER,
                audience=self.service,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise ApiError(401, "grant_expired", "Access grant has expired") from exc
        except (PyJWTError, ValueError) as exc:
            raise ApiError(401, "grant_invalid", "Access grant is not valid") from exc
        if payload["sub"] != claims.sub or payload.get("tid") != claims.tenant_id:
            raise ApiError(403, "grant_mismatch", "Access grant belongs to another sign-in")
        try:
            return GrantClaims(
                sub=payload["sub"],
                tenant_id=payload["tid"],
                user_id=payload["uid"],
                user_name=payload["name"],
                licence=payload["lic"],
                owner=bool(payload.get("own", False)),
                service=payload["aud"],
                capsules=[
                    GrantCapsule(
                        policy_id=c["p"], grants=c.get("g", {}), checklist_ids=c.get("k", [])
                    )
                    for c in payload.get("caps", [])
                ],
                exp=int(payload["exp"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(401, "grant_invalid", "Access grant is not valid") from exc


def current_grant(request: Request, claims: Claims = Depends(current_claims)) -> GrantClaims:  # noqa: B008
    """FastAPI dependency. The app stores its verifier at app.state.grant_verifier."""
    token = request.headers.get(HEADER, "").strip()
    if not token:
        raise ApiError(401, "missing_grant", "Access grant required")
    verifier: GrantVerifier = request.app.state.grant_verifier
    return verifier.verify(token, claims)


def grants_action(grant: GrantClaims, feature: str, action: str) -> bool:
    return any(action in c.grants.get(feature, ()) for c in grant.capsules)


def scope_ids(
    grant: GrantClaims, feature: str, action: str, dimension: str = "checklist_ids"
) -> set[str] | None:
    """Ids the caller may reach with `action`: None means no restriction; empty means none."""
    found: set[str] = set()
    for capsule in grant.capsules:
        if action not in capsule.grants.get(feature, ()):
            continue
        ids = getattr(capsule, dimension)
        if not ids:
            return None
        found.update(ids)
    return found
