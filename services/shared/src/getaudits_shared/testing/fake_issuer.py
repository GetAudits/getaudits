"""A fake token issuer with a throwaway RSA key. Tests and the local stack only.

As a server for the end to end stack (plan, Local development):
    python -m getaudits_shared.testing.fake_issuer --port 8701 --users users.json
`users.json` maps each test subject to its tenant id. `POST /token` with `{"sub": ...}` returns
an access token; `GET /.well-known/jwks.json` serves the public key. Binds to 127.0.0.1 only.
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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


TOKEN_LIFETIME = 3600


class IssuerServer(ThreadingHTTPServer):
    """HTTP front for a FakeIssuer; `users` maps subject to tenant id."""

    def __init__(
        self, port: int, users: dict[str, str], client_id: str, invites: Path | None = None
    ) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.users = users
        self.invites = invites
        self.issuer = FakeIssuer(f"http://127.0.0.1:{self.server_address[1]}", client_id)

    def invited_tenant(self, sub: str) -> str | None:
        """Tenant of a subject the fake identity invited after start (local stack only)."""
        if self.invites is None or not self.invites.exists():
            return None
        for line in self.invites.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("event") == "invite" and event.get("sub") == sub:
                return event.get("tenant_id")
        return None


class _Handler(BaseHTTPRequestHandler):
    server: IssuerServer

    def _send(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/.well-known/jwks.json":
            self._send(200, self.server.issuer.jwks())
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/token":
            self._send(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            asked = json.loads(self.rfile.read(length) or b"{}")
            sub, origin = asked.get("sub"), asked.get("origin_jti")
        except (ValueError, AttributeError):
            sub = origin = None
        if not isinstance(sub, str) or not sub:
            self._send(400, {"error": "bad_request", "message": 'send {"sub": "<subject>"}'})
            return
        tenant_id = self.server.users.get(sub) or self.server.invited_tenant(sub)
        if tenant_id is None:
            self._send(404, {"error": "unknown_subject", "message": f"no test user {sub!r}"})
            return
        session = {"origin_jti": origin} if isinstance(origin, str) and origin else {}
        token = self.server.issuer.mint(sub, tenant_id, expires_in=TOKEN_LIFETIME, **session)
        self._send(
            200, {"access_token": token, "token_type": "Bearer", "expires_in": TOKEN_LIFETIME}
        )

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"fake issuer: {format % args}\n")


def make_server(
    port: int, users: dict[str, str], client_id: str = "fake-client", invites: Path | None = None
) -> IssuerServer:
    return IssuerServer(port, users, client_id, invites)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fake token issuer (local and tests only)")
    parser.add_argument("--port", type=int, default=8701)
    parser.add_argument("--users", type=Path, required=True, help="JSON: subject -> tenant id")
    parser.add_argument("--client-id", default="fake-client")
    parser.add_argument("--invites", type=Path, help="JSON lines from the fake identity")
    args = parser.parse_args(argv)
    users = json.loads(args.users.read_text(encoding="utf-8"))
    server = make_server(args.port, users, args.client_id, args.invites)
    print(f"fake issuer on {server.issuer.issuer} with {len(users)} users", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
