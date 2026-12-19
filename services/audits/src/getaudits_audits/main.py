"""Process entry point: `uvicorn getaudits_audits.main:app` (settings from the environment)."""

from getaudits_audits.app import create_app
from getaudits_audits.settings import AuditsSettings

app = create_app(AuditsSettings())
