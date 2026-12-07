#!/usr/bin/env python3
"""Flake-triage rerun harness (Q8, non-shuffle half).

Runs the stdlib-``unittest`` suite N consecutive times (default 5) and,
when a run fails, re-runs ONLY the failing tests instead of the whole
suite. Every run is recorded as one QA-M15-shaped JSON file under
``docs/qa/runs/<date>_<sha>.json`` (one file per run, per the closeout
QA D15 rule), with ``status`` in ``pass | fail | flaky | quarantined``.

Usage (from the repo root)::

    python3 scripts/rerun_suite.py [--runs N] [--reruns N]
        [--out PATH] [--suite NAME] [--quarantined TEST_ID ...]

Exit codes: 0 = all runs green with no quarantine active (clean);
1 = a flake was observed, a real failure remains, or a quarantine is
active (needs triage per ``docs/testing.md``); 2 = harness usage error.

Stdlib only — no pytest, no new dependencies. The test-runner decision
(D12) belongs to Glenn; do not adopt pytest in this file.

NOT BUILT HERE: the order-shuffle half of Q8. Shuffling test order
needs ``pytest-randomly`` or an equivalent unittest order-shuffler and
is gated on D12. There is deliberately no ``--shuffle`` flag on this
harness; see ``docs/testing.md`` ("What Q8 did not build").

``TMPDIR``: if unset, the harness points it at
``~/workspace/vault-load-scratch/tmp`` (created if missing) for itself
and every subprocess it spawns. The shared ``/tmp`` tmpfs (512 MB) has
filled up during earlier runs and caused ``Errno 28`` flakes in tests
that use ``tempfile``; see ``CONTRIBUTING.md``.
"""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TMPDIR = Path.home() / "workspace" / "vault-load-scratch" / "tmp"
RUNS_DIR = ROOT / "docs" / "qa" / "runs"
SCHEMA_VERSION = 1

STATUS_VALUES = ("pass", "fail", "flaky", "quarantined")

# unittest -v failure detail lines, e.g.:
#   FAIL: test_http_body_over_1mib_is_413 (test_nits_sweep.TestMcpHttp)
#   ERROR: test_x (test_y.TestZ)
_FAIL_LINE = re.compile(r"^(?:FAIL|ERROR): (\S+) \((\S+)\)\s*$", re.MULTILINE)
# unittest -v per-test lines, e.g.:
#   test_x (test_y.TestZ) ... skipped 'reason'
_SKIPPED_LINE = re.compile(
    r"^(\S+) \((\S+)\) \.\.\. skipped(?: '[^']*')?\s*$", re.MULTILINE
)
_RAN_LINE = re.compile(r"^Ran (\d+) tests?", re.MULTILINE)


def ensure_tmpdir(env=None):
    """Return an env mapping with TMPDIR set to the scratch dir if unset.

    Creates the scratch dir when it has to supply the default. Never
    overrides a TMPDIR the caller already set.
    """
    env = dict(os.environ if env is None else env)
    if not env.get("TMPDIR"):
        DEFAULT_TMPDIR.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(DEFAULT_TMPDIR)
    return env


def machine_id():
    """Host/machine identifier (the QA-M15 ``device_model`` analogue)."""
    return (
        f"{platform.node()} ({platform.machine()}, "
        f"{platform.system()} {platform.release()})"
    )


def git_sha():
    """Full HEAD sha, or ``"nogit"`` when git cannot answer."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "nogit"
    sha = out.stdout.strip()
    return sha if sha else "nogit"


def default_record_path(sha=None):
    """One-file-per-run path: ``docs/qa/runs/<YYYY-MM-DD>_<sha7>.json``."""
    sha = sha or git_sha()
    short = sha[:7] if sha != "nogit" else "nogit"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return RUNS_DIR / f"{stamp}_{short}.json"


def to_dotted_id(test_name, parenthesized):
    """Map a unittest ``FAIL:``/``skipped`` line to a runnable dotted id.

    The parenthesized part is the test's full id on this Python
    (``test_synth.TestSynth.test_flakes_once``) — older formats print
    only ``module.Class`` there, so append the test name when the id
    does not already end with it. Discovery imports test modules
    top-level (``test_nits_sweep``), but the rerun must address them
    as the ``tests`` package from the repo root.
    """
    dotted = parenthesized
    if not dotted.endswith("." + test_name):
        dotted = f"{dotted}.{test_name}"
    first = dotted.split(".", 1)[0]
    if first.startswith("test_") and not dotted.startswith("tests."):
        dotted = f"tests.{dotted}"
    return dotted


def parse_unittest_output(text):
    """Parse ``python -m unittest -v`` output into a result dict.

    Returns ``{"ran": int, "failures": [dotted ids],
    "errors": [dotted ids], "skipped": [dotted ids], "ok": bool}``.
    A run with no parseable ``Ran`` line (e.g. the interpreter died)
    reports ``ran`` 0 and ``ok`` False.
    """
    failures = []
    errors = []
    for match in _FAIL_LINE.finditer(text):
        test_name, module = match.group(1), match.group(2)
        dotted = to_dotted_id(test_name, module)
        # FAIL vs ERROR is decided by the line prefix, not the group.
        if match.group(0).startswith("FAIL:"):
            failures.append(dotted)
        else:
            errors.append(dotted)
    skipped = [
        to_dotted_id(m.group(1), m.group(2))
        for m in _SKIPPED_LINE.finditer(text)
    ]
    ran_match = _RAN_LINE.search(text)
    ran = int(ran_match.group(1)) if ran_match else 0
    # unittest prints a bare "OK" line only on a fully green run.
    ok = bool(re.search(r"^OK$", text, re.MULTILINE)) and not failures \
        and not errors
    return {
        "ran": ran,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "ok": ok,
    }


def run_unittest(test_ids=None, cwd=None, env=None):
    """Run unittest once; return (result dict, duration_s, raw output).

    With no ``test_ids`` this is a full discovery run
    (``python -m unittest discover -s tests -v``); otherwise only the
    given dotted ids run. Output is captured, never streamed, so a
    failing run's tail cannot be lost the way R3's first full-suite
    run was (piped to ``tail``, output gone).
    """
    cwd = str(cwd or ROOT)
    env = ensure_tmpdir(env)
    if test_ids:
        cmd = [sys.executable, "-m", "unittest", "-v", *test_ids]
    else:
        cmd = [sys.executable, "-m", "unittest", "discover",
               "-s", "tests", "-v"]
    start = time.monotonic()
    proc = subprocess.run(cmd, cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=3600)
    duration = time.monotonic() - start
    raw = proc.stdout + proc.stderr
    result = parse_unittest_output(raw)
    result["returncode"] = proc.returncode
    # A nonzero returncode with no parsed failures means the run died
    # before unittest could report (crash, timeout, import error
    # outside a test): never call that a pass.
    if proc.returncode != 0 and not result["failures"] \
            and not result["errors"]:
        result["ok"] = False
    return result, duration, raw


def classify(runs, reruns, quarantined):
    """Compute the QA-M15 ``status`` for a completed harness run.

    - ``pass``: every run green, no quarantine active.
    - ``flaky``: some run failed, but every failing test passed when
      re-run on its own (the failure did not reproduce in isolation).
    - ``fail``: a failing test still failed on rerun (real failure),
      or a run died with no parseable failures.
    - ``quarantined``: every run green AND a quarantine list was
      active with every listed test actually skipped in every run.
    """
    failed_runs = [r for r in runs if not r["ok"]]
    if not failed_runs:
        if quarantined:
            skipped_everywhere = all(
                set(quarantined) <= set(r["skipped"]) for r in runs
            )
            if skipped_everywhere:
                return "quarantined"
        return "pass"
    rerun_ok = all(r["ok"] for r in reruns)
    return "flaky" if reruns and rerun_ok else "fail"


def build_record(suite_name, runs, reruns, flakes, quarantined,
                 quarantine_notes, sha=None):
    """Assemble the QA-M15-shaped record dict for one harness run."""
    status = classify(runs, reruns, quarantined)
    return {
        "schema_version": SCHEMA_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "suite_name": suite_name,
        # QA-M15 field list, adapted for the vault per the R2 amendment
        # (Track 16/19): host/machine id stands in for `device_model`;
        # `android_api` is dropped (no Android in the vault); the
        # benchmark fields `cold_start_ms` / `peak_rss_mb` are not
        # carried on QA rerun records — the run/rerun/flake evidence
        # below replaces them. Storage stays one file per run
        # (docs/qa/runs/<date>_<sha>.json), not the book's single
        # accumulating file.
        "machine": machine_id(),
        "git_sha": sha or git_sha(),
        "status": status,
        "tool": "scripts/rerun_suite.py",
        "runs": runs,
        "reruns": reruns,
        "flakes": flakes,
        "quarantined": sorted(quarantined),
        "quarantine_notes": quarantine_notes,
    }


def write_record(record, path):
    """Write the record JSON (creating the runs dir) and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def run_harness(runs_n=5, reruns_n=2, suite_name="full-suite",
                quarantined=(), out=None, cwd=None):
    """Run the suite ``runs_n`` times with failing-test-only reruns.

    Returns ``(record, out_path_or_None)``. Each failing run triggers
    up to ``reruns_n`` reruns of only its failing tests; a rerun that
    passes marks the failure a flake, a rerun that still fails marks
    it a real failure and stops further reruns of that set.
    """
    quarantined = list(quarantined or ())
    runs = []
    reruns = []
    flakes = []
    quarantine_notes = []
    for index in range(1, runs_n + 1):
        result, duration, _raw = run_unittest(cwd=cwd)
        run_entry = {
            "index": index,
            "ok": result["ok"],
            "ran": result["ran"],
            "failures": result["failures"],
            "errors": result["errors"],
            "skipped": result["skipped"],
            "duration_s": round(duration, 2),
            "returncode": result["returncode"],
        }
        runs.append(run_entry)
        failed = result["failures"] + result["errors"]
        if not failed:
            continue
        if result["ran"] == 0:
            # Unparseable run (crash before unittest reported): there
            # are no test ids to rerun; the record keeps status fail.
            flakes.append({
                "test_id": None,
                "first_failed_run": index,
                "rerun_attempts": 0,
                "rerun_ok": False,
                "note": "run produced no parseable failures "
                        "(crash/timeout before unittest reported)",
            })
            continue
        rerun_ok = False
        for attempt in range(1, reruns_n + 1):
            r_result, r_duration, _r_raw = run_unittest(
                test_ids=failed, cwd=cwd)
            reruns.append({
                "run_index": index,
                "attempt": attempt,
                "test_ids": failed,
                "ok": r_result["ok"],
                "ran": r_result["ran"],
                "failures": r_result["failures"],
                "errors": r_result["errors"],
                "duration_s": round(r_duration, 2),
                "returncode": r_result["returncode"],
            })
            if r_result["ok"]:
                rerun_ok = True
                break
        for test_id in failed:
            flakes.append({
                "test_id": test_id,
                "first_failed_run": index,
                "rerun_attempts": len(
                    [r for r in reruns if r["run_index"] == index]),
                "rerun_ok": rerun_ok,
            })
    if quarantined and all(r["ok"] for r in runs):
        ran_quarantined = sorted(
            {t for r in runs for t in r["skipped"]} & set(quarantined))
        stale = sorted(set(quarantined) - set(ran_quarantined))
        if stale:
            quarantine_notes.append(
                "quarantined tests that ran (not skipped) in this "
                f"recording — quarantine may be stale: {stale}")
    record = build_record(suite_name, runs, reruns, flakes,
                          quarantined, quarantine_notes)
    out_path = None
    if out is not False:
        out_path = write_record(record, Path(out) if out
                                else default_record_path(record["git_sha"]))
    return record, out_path


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Q8 flake-triage rerun harness (non-shuffle half). "
                    "Runs the unittest suite N times; on failure, "
                    "re-runs only the failing tests and records the "
                    "result as one QA-M15 JSON file.")
    parser.add_argument("--runs", type=int, default=5,
                        help="consecutive full-suite runs (default: 5)")
    parser.add_argument("--reruns", type=int, default=2,
                        help="max reruns of a failing set (default: 2)")
    parser.add_argument("--suite", default="full-suite",
                        help="suite_name recorded in the JSON (default: "
                             "full-suite)")
    parser.add_argument("--out", default=None,
                        help="record path (default: "
                             "docs/qa/runs/<date>_<sha>.json)")
    parser.add_argument("--no-record", action="store_true",
                        help="do not write a record JSON")
    parser.add_argument("--quarantined", nargs="*", default=[],
                        metavar="TEST_ID",
                        help="dotted test ids currently quarantined "
                             "(skipped) per the runbook")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.runs < 1:
        print("error: --runs must be >= 1", file=sys.stderr)
        return 2
    if args.reruns < 1:
        print("error: --reruns must be >= 1", file=sys.stderr)
        return 2
    record, out_path = run_harness(
        runs_n=args.runs, reruns_n=args.reruns, suite_name=args.suite,
        quarantined=args.quarantined,
        out=False if args.no_record else args.out)
    ran_total = sum(r["ran"] for r in record["runs"])
    print(f"status: {record['status']} "
          f"({len(record['runs'])} runs, {ran_total} test executions, "
          f"{len(record['flakes'])} flake entries)")
    for flake in record["flakes"]:
        print(f"  flake: {flake['test_id']} "
              f"(run {flake['first_failed_run']}, "
              f"rerun_ok={flake['rerun_ok']})")
    if out_path is not None:
        print(f"record: {out_path}")
    if record["status"] == "pass":
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
