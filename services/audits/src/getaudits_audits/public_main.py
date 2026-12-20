"""Audits public API process entry point: `uvicorn getaudits_audits.public_main:app` (011)."""

from getaudits_audits.public_app import create_audits_public_app
from getaudits_audits.settings import AuditsSettings

app = create_audits_public_app(AuditsSettings())
