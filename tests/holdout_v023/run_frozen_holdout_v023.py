#!/usr/bin/env python3
"""DEPRECATED compatibility shim — renamed to tests/regression_v023/run_regression_v023.py.

In v0.2.4, the 160-document batch exposed during v0.2.3 is strictly classified as
`regression_v023`, NOT an independent holdout.
The historical frozen first-run report remains untouched at `docs/audits/v023-frozen-holdout-report.json`.
"""

from __future__ import annotations

import sys
from pathlib import Path

REG_SCRIPT = Path(__file__).resolve().parent.parent / "regression_v023" / "run_regression_v023.py"
if __name__ == "__main__":
    sys.path.insert(0, str(REG_SCRIPT.parent))
    import run_regression_v023  # type: ignore

    sys.stderr.write("[DEPRECATED] holdout_v023 has been renamed to regression_v023 (NOT an independent holdout).\n")
    sys.exit(run_regression_v023.main())
