"""Make `lambdas` importable from deploy/ (Terraform zips the trigger code; it is no package)."""

import sys
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2]
if str(DEPLOY) not in sys.path:
    sys.path.insert(0, str(DEPLOY))
