"""Make `app`, `stacks` and `lambdas` importable from infra/ (the CDK app is not a package)."""

import sys
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
if str(INFRA) not in sys.path:
    sys.path.insert(0, str(INFRA))
