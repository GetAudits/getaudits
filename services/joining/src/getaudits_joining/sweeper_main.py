"""Process entry point of the daily job: `uvicorn getaudits_joining.sweeper_main:app`."""

from getaudits_joining.sweeper_app import create_joining_sweeper_app

app = create_joining_sweeper_app()
