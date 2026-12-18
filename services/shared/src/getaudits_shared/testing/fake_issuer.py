"""A fake token issuer with a throwaway RSA key. Tests and the local stack only."""

import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm


class FakeIssuer:
    def __init__(
        self,
        issuer: str = "https://fake-issuer.test",
        client_id: str = "fake-client",
        kid: str = "fake-key-1",
    ) -> None:
        self.issuer = issuer
        self.client_id = client_id
        self.kid = kid
        self._key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    @property
    def jwks_url(self) -> str:
        return f"{self.issuer}/.well-known/jwks.json"

    def jwks(self) -> dict[str, Any]:
        import json

        jwk = json.loads(RSAAlgorithm.to_jwk(self._key.public_key()))
        jwk.update({"kid": self.kid, "alg": "RS256", "use": "sig"})
        return {"keys": [jwk]}

    def mint(
        self,
        sub: str,
        tenant_id: str | None,
        *,
        expires_in: int = 3600,
        **claims: Any,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": sub,
            "iss": self.issuer,
            "client_id": self.client_id,
            "token_use": "access",
            "iat": now,
            "exp": now + expires_in,
        }
        if tenant_id is not None:
            payload["tenant_id"] = tenant_id
        payload.update(claims)
        return jwt.encode(payload, self._key, algorithm="RS256", headers={"kid": self.kid})
