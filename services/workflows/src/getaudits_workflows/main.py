"""Process entry point: `uvicorn getaudits_workflows.main:app` (settings from the environment)."""

from getaudits_workflows.app import create_app
from getaudits_workflows.settings import WorkflowsSettings

app = create_app(WorkflowsSettings())
