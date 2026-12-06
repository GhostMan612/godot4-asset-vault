#!/usr/bin/env python3
"""Run the R2 benchmark harness and write a QA-M15 results JSON.

Usage (from the repo root):

    python3 tools/run_benchmarks.py [--reps 3] [--forge-reps 1]
        [--no-forge-full] [--no-verify-assets] [--out PATH]

Writes one versioned results file per run at
``docs/qa/runs/<date>_<sha>.json`` (closeout QA D15 path) and prints a
summary. Exits non-zero when any benchmark fails.

Stdlib only — no pytest, no pytest-benchmark (see
``studio_service/benchmark.py``: the pytest-benchmark acceptance is
deferred to test-runner decision D12, which belongs to Glenn).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.benchmark import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
