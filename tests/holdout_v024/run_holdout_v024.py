#!/usr/bin/env python3
"""DEPRECATED compatibility shim — renamed to tests/regression_v024/run_regression_v024.py.

In v0.2.5, the 32-document batch exposed during v0.2.4 blind evaluation is strictly
classified as `regression_v024`, NOT an independent holdout.
The historical frozen first-run report remains untouched at `docs/audits/v024-blind-holdout-report.json`.
"""

from __future__ import annotations

import sys
from pathlib import Path

REG_SCRIPT = Path(__file__).resolve().parent.parent / "regression_v024" / "run_regression_v024.py"
if __name__ == "__main__":
    sys.path.insert(0, str(REG_SCRIPT.parent))
    import run_regression_v024  # type: ignore

    sys.stderr.write("[DEPRECATED] holdout_v024 has been renamed to regression_v024 (NOT an independent holdout).\n")
    sys.exit(run_regression_v024.main())
