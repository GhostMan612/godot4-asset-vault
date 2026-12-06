"""Stdlib benchmark harness (R2, perf/benchmark-harness).

Measures the PERF audit's benchmark set with the standard library only —
``time.perf_counter`` for wall time, ``tracemalloc`` for Python-heap peak
+ top-10 allocations, ``resource.ru_maxrss`` for the process-RSS delta —
and records each run as a versioned QA-M15 JSON results file, one file
per run at ``docs/qa/runs/<date>_<sha>.json`` (closeout QA D15 path).

Two-phase measurement (deliberate): timing repetitions run CLEAN, with
no tracer active, so the medians are honest wall times; one separate
profiling repetition runs under ``tracemalloc`` for the heap peak and
the top-10 allocations. Tracing every timing rep would distort the
numbers — on this VM the audit's own run showed ``tracemalloc`` slowing
the ``_biquad`` Python loop ~18x (0.536 s baseline vs 9.78 s traced)
and the procedural forge ~5x (33.35 s vs 161.93 s) — so the tracer
never touches a timed rep. The forge leg skips even the profiling rep
(``profile=False``): a traced forge costs ~160 s for numbers the
``png_save`` leg's profiling already covers.

Deliberate deviation from the plan as written (report :166): the plan
says "add pytest-benchmark" and its acceptance says
"``pytest --benchmark-only`` runs locally and in CI". That is NOT done
here. Adopting pytest is test-runner decision D12, which belongs to
Glenn — a decision-grade choice must never be settled inside a PR body.
This harness is stdlib ``unittest`` with identical measurements and no
new dependency; the pytest-benchmark acceptance is deferred to D12.

Baselines below are the measured numbers from the consolidated audit
report (``godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md``,
"Measured baselines", this VM — 1.5 shared CPUs, noisy, medians where
repeated, run-to-run variance up to ~2.4x). They are the numbers R2
exists to re-capture properly; do not quote them as stable. The
already-measured ``verify_assets.py`` baselines (6.21 s cold / 1.74 s
warm) are the harness's first baseline numbers (Track 8 amendment).
"""

from __future__ import annotations

import json
import math
import platform
import resource
import statistics
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESULTS_SCHEMA_VERSION = 1

STATUS_VALUES = ("pass", "fail", "flaky", "quarantined")

# Report baselines (audit 2026-12-04, this VM, medians where repeated).
# Units are seconds unless the key says otherwise.
BASELINES: dict[str, float] = {
    # integrated_loudness, 8 s / 44.1 kHz (352,800 samples): n=5, 0.489-0.568.
    "integrated_loudness_8s_s": 0.536,
    # PNG save, 1080x1920 gradient+grain image.
    "png_save_level6_s": 2.61,
    "png_save_level6_bytes": 2337286,
    "png_save_level3_s": 0.40,
    "png_save_level3_bytes": 2440471,
    "png_save_level1_s": 0.48,
    "png_save_level1_bytes": 2618148,
    # render_gradient_backdrop.
    "render_gradient_backdrop_1080x1920_s": 0.34,
    "render_gradient_backdrop_1080x1920_peak_rss_mb": 111.5,
    "render_gradient_backdrop_2560x2560_s": 1.81,
    "render_gradient_backdrop_2560x2560_peak_rss_mb": 300.6,
    # forge_full_package procedural (cProfile): PNG encode 21.3 s (64%),
    # _biquad 2.78 s, zlib 2.93 s, ZIP 29.71 MB, 76 artifacts.
    "forge_full_package_procedural_s": 33.35,
    # forge_pipeline self-test (plan+audio+full), single run.
    "forge_pipeline_self_test_s": 106.93,
    # generate_android_apk_package: 16.81 s / 17.31 s, 47 files, 18.51 MB.
    "generate_android_apk_package_s": 17.06,
    # forge_plan / forge_audio_pack (NumPy fallback).
    "forge_plan_s": 0.04,
    "forge_audio_pack_s": 0.95,
    # forge_status: refused peers vs black-holing peers.
    "forge_status_refused_peers_s": 0.036,
    "forge_status_blackhole_peers_s": 17.17,
    # verify_assets.py — the harness's first baseline numbers (Track 8).
    "verify_assets_cold_s": 6.21,
    "verify_assets_warm_s": 1.74,
    # MCP stdio: ping behind one slow tool call.
    "mcp_stdio_ping_behind_slow_call_s": 180.48,
}


def machine_id() -> str:
    """Host/machine identifier — the QA-M15 ``device_model`` analogue.

    The machine the harness ran on (this VM, Glenn's laptop, Moto G for
    the S2 device legs): hostname + arch + OS.
    """
    uname = platform.uname()
    return f"{uname.node} ({uname.machine}, {uname.system} {uname.release})"


def git_sha(root: Path | str = ROOT) -> str:
    """Repo head at run time; ``"unknown"`` when git cannot answer."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        return out.stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return "unknown"


def _short_sha(sha: str) -> str:
    return sha[:7] if sha and sha != "unknown" else "unknown"


def _rss_mb() -> float:
    """Current process peak RSS in MiB (Linux ``ru_maxrss`` is KiB)."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def measure(fn: Callable[[], Any], *, reps: int = 3, profile: bool = True) -> dict[str, Any]:
    """Time ``fn`` ``reps`` times; return the measurement record.

    Timing reps run CLEAN (no tracer): wall time via ``time.perf_counter``
    and the process-RSS delta via ``ru_maxrss`` (monotonic process peak,
    so the delta is the rep's own growth, floored at 0). One separate
    profiling rep then runs ``fn`` under ``tracemalloc`` for the
    Python-heap peak and the top-10 allocating lines — the tracer never
    touches a timed rep, because tracing distorts the timings it is
    supposed to measure (see the module docstring). With
    ``profile=False`` the profiling rep is skipped and the heap fields
    are ``None`` (used for the forge leg, where a traced run costs
    ~160 s). The record reports medians across timing reps; ``samples_s``
    keeps every rep so a later run is comparable field-by-field.
    """
    if reps < 1:
        raise ValueError(f"reps must be >= 1, got {reps}")
    samples: list[float] = []
    rss_deltas: list[float] = []
    for _ in range(reps):
        rss_before = _rss_mb()
        start = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - start)
        rss_deltas.append(max(0.0, _rss_mb() - rss_before))
    if profile:
        tracemalloc.start()
        try:
            fn()
        finally:
            _, tracemalloc_peak = tracemalloc.get_traced_memory()
            snapshot = tracemalloc.take_snapshot()
            tracemalloc.stop()
        peak_tracemalloc_mb: float | None = round(tracemalloc_peak / (1024.0 * 1024.0), 3)
        top_allocations: list[dict[str, Any]] = [
            {
                "traceback": " | ".join(str(frame) for frame in stat.traceback),
                "size_mb": round(stat.size / (1024.0 * 1024.0), 3),
                "count": stat.count,
            }
            for stat in snapshot.statistics("lineno")[:10]
        ]
    else:
        peak_tracemalloc_mb = None
        top_allocations = []
    return {
        "reps": reps,
        "samples_s": [round(s, 4) for s in samples],
        "median_s": round(statistics.median(samples), 4),
        "mean_s": round(statistics.mean(samples), 4),
        "min_s": round(min(samples), 4),
        "max_s": round(max(samples), 4),
        # Tracemalloc peak from the separate profiling rep (Python heap,
        # MiB); None when profiling was skipped.
        "peak_tracemalloc_mb": peak_tracemalloc_mb,
        # Median process-RSS growth across timing reps (MiB).
        "peak_rss_mb": round(statistics.median(rss_deltas), 3),
        # Top-10 allocations from the profiling rep (Track 8 amendment).
        "top_allocations": top_allocations,
    }


def build_results(
    suite_name: str,
    measurements: dict[str, dict[str, Any]],
    *,
    status: str,
    root: Path | str = ROOT,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """Build one run's results record in the QA-M15 v1.2 field shape.

    Fields (book v1.2, adapted for the vault): ``timestamp_utc``,
    ``suite_name``, ``machine`` (host/machine identifier, the
    ``device_model`` analogue), ``git_sha``, ``cold_start_ms`` (wall time
    of the first timed repetition of the first benchmark in this run —
    the cold rep before caches warm — in milliseconds),
    ``peak_rss_mb`` (the heaviest benchmark's median RSS growth in this
    run), ``status`` (enum ``pass | fail | flaky | quarantined``).
    ``android_api`` is DROPPED — no Android in the vault harness; no
    null field is carried for it. ``schema_version`` versions the file;
    ``measurements`` carries every benchmark's record; ``baselines``
    carries the committed report numbers for comparison.
    """
    if status not in STATUS_VALUES:
        raise ValueError(f"status must be one of {STATUS_VALUES}, got {status!r}")
    if not measurements:
        raise ValueError("measurements must not be empty")
    ts = timestamp or datetime.now(timezone.utc)
    cold_samples = next(
        (m["samples_s"] for m in measurements.values() if m.get("samples_s")), []
    )
    cold_start_ms = round(cold_samples[0] * 1000.0, 1) if cold_samples else 0.0
    peak_rss_mb = round(
        max((m.get("peak_rss_mb") or 0.0) for m in measurements.values()), 3
    )
    return {
        "schema_version": RESULTS_SCHEMA_VERSION,
        "timestamp_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "suite_name": suite_name,
        "machine": machine_id(),
        "git_sha": git_sha(root),
        "cold_start_ms": cold_start_ms,
        "peak_rss_mb": peak_rss_mb,
        "status": status,
        "measurements": measurements,
        "baselines": dict(BASELINES),
    }


def results_path(root: Path | str, sha: str, when: datetime | None = None) -> Path:
    """One file per run at the closeout QA D15 path.

    ``docs/qa/runs/<date>_<sha>.json``; a second run on the same date
    with the same head gains a ``_<HHMMSS>`` UTC suffix so no run ever
    overwrites another.
    """
    ts = when or datetime.now(timezone.utc)
    runs_dir = Path(root) / "docs" / "qa" / "runs"
    base = f"{ts.strftime('%Y-%m-%d')}_{_short_sha(sha)}"
    candidate = runs_dir / f"{base}.json"
    if candidate.exists():
        candidate = runs_dir / f"{base}_{ts.strftime('%H%M%S')}.json"
    return candidate


def write_results_json(
    results: dict[str, Any], root: Path | str = ROOT
) -> Path:
    """Write ``results`` to its one-file-per-run path; return the path."""
    path = results_path(root, results["git_sha"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return path


def compare_runs(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Compare two runs field-by-field.

    Comparable only when both runs share ``suite_name`` and ``git_sha``;
    otherwise ``comparable`` is False with the reason. Each shared
    measurement reports both medians and the absolute / percentage
    delta, so a regression (or a fix) is visible per benchmark.
    """
    if a.get("suite_name") != b.get("suite_name"):
        return {
            "comparable": False,
            "reason": f"suite_name differs: {a.get('suite_name')!r} vs {b.get('suite_name')!r}",
            "measurements": {},
        }
    if a.get("git_sha") != b.get("git_sha"):
        return {
            "comparable": False,
            "reason": f"git_sha differs: {a.get('git_sha')!r} vs {b.get('git_sha')!r}",
            "measurements": {},
        }
    out: dict[str, Any] = {"comparable": True, "reason": "", "measurements": {}}
    for name, ma in a.get("measurements", {}).items():
        mb = b.get("measurements", {}).get(name)
        if mb is None:
            out["measurements"][name] = {"comparable": False, "reason": "missing in second run"}
            continue
        median_a = float(ma["median_s"])
        median_b = float(mb["median_s"])
        delta = median_b - median_a
        pct = (delta / median_a * 100.0) if median_a else math.inf
        out["measurements"][name] = {
            "comparable": True,
            "median_s_first": median_a,
            "median_s_second": median_b,
            "delta_s": round(delta, 4),
            "delta_pct": round(pct, 2) if pct != math.inf else None,
            "peak_rss_mb_first": ma.get("peak_rss_mb"),
            "peak_rss_mb_second": mb.get("peak_rss_mb"),
            "status_first": a.get("status"),
            "status_second": b.get("status"),
        }
    return out


# ---------------------------------------------------------------------------
# The benchmark suite (R2 scope, report :166)
# ---------------------------------------------------------------------------

SUITE_NAME = "benchmark-harness"

# Deterministic 8 s / 44.1 kHz clip (352,800 samples) for the loudness leg.
_CLIP_RATE = 44100
_CLIP_SECONDS = 8


def _loudness_clip():
    import numpy as np

    rng = np.random.default_rng(20261204)
    return (rng.standard_normal(_CLIP_RATE * _CLIP_SECONDS) * 0.1).astype(np.float64)


def _gradient_image():
    from studio_service.android_apk_bundle import render_gradient_backdrop

    return render_gradient_backdrop(
        1080, 1920, (18, 24, 48), (4, 8, 20), (90, 140, 220), seed=1
    )


def run_suite(
    root: Path | str = ROOT,
    *,
    reps: int = 3,
    forge_reps: int = 1,
    include_forge_full: bool = True,
    include_verify_assets: bool = True,
) -> dict[str, Any]:
    """Run every R2 benchmark and return the results record (unwritten).

    Order matters: ``integrated_loudness`` runs first so its first rep
    is the run's cold rep (``cold_start_ms``). ``forge_full_package``
    runs once by default (it is minutes-scale in the worst case) under
    ``generated_bundles/benchmark-tmp/`` (gitignored) and the output is
    removed afterwards. ``verify_assets`` runs twice via subprocess
    (first = cold-ish, second = warm) against the repo tree.
    """
    import io
    import shutil
    import tempfile

    from PIL import Image

    from studio_service.forge_pipeline import forge_full_package, forge_status
    from studio_service.foundry_config import FoundryConfig
    from studio_service.loudness import integrated_loudness

    root = Path(root)
    measurements: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    clip = _loudness_clip()

    def _run(name: str, fn, n: int, profile: bool = True) -> None:
        try:
            measurements[name] = measure(fn, reps=n, profile=profile)
        except Exception as exc:  # noqa: BLE001 - a failed bench fails the run, not the harness
            errors[name] = f"{type(exc).__name__}: {exc}"
            print(f"benchmark {name} FAILED: {errors[name]}", file=sys.stderr)
            measurements[name] = {
                "reps": n,
                "samples_s": [],
                "median_s": None,
                "mean_s": None,
                "min_s": None,
                "max_s": None,
                "peak_tracemalloc_mb": None,
                "peak_rss_mb": None,
                "top_allocations": [],
                "error": errors[name],
            }

    _run("integrated_loudness_8s", lambda: integrated_loudness(clip, _CLIP_RATE), reps)
    _run("render_gradient_backdrop_1080x1920", _gradient_image, reps)

    image = _gradient_image()

    def _save_png(level: int) -> None:
        buf = io.BytesIO()
        image.save(buf, format="PNG", compress_level=level)

    _run("png_save_level6", lambda: _save_png(6), reps)
    _run("png_save_level3", lambda: _save_png(3), reps)

    # Refused peers: default FoundryConfig points at 127.0.0.1 services
    # (Ollama 11450, TCS 8000/9450) that refuse connections on this VM,
    # so the probes fail fast (report baseline 0.036 s). On a machine
    # where those services listen, the same call measures the live
    # timing instead — the number is a measurement, not an assertion.
    _run("forge_status_refused_peers", lambda: forge_status(FoundryConfig()), reps)

    if include_forge_full:
        tmp = Path(tempfile.mkdtemp(prefix="benchmark-tmp-", dir=root / "generated_bundles"))
        try:
            # No profiling rep: a traced forge costs ~160 s on this VM
            # for numbers the png_save leg's profiling already covers.
            _run(
                "forge_full_package_procedural",
                lambda: forge_full_package(
                    "Benchmark pack: tactical sci-fi UI",
                    app_name="BenchmarkApp",
                    package_id="com.benchmark.app",
                    backend="procedural",
                    seed=42,
                    output_root=tmp,
                    cfg=FoundryConfig(),
                ),
                forge_reps,
                profile=False,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    if include_verify_assets:
        def _verify_once() -> None:
            proc = subprocess.run(
                [sys.executable, str(root / "tools" / "verify_assets.py"), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"verify_assets.py exited {proc.returncode}: "
                    f"{(proc.stdout + proc.stderr)[-500:]}"
                )

        _run("verify_assets", _verify_once, 2)

    status = "fail" if errors else "pass"
    results = build_results(SUITE_NAME, measurements, status=status, root=root)
    if errors:
        results["errors"] = errors
    return results


def main(argv: list[str] | None = None) -> int:
    """CLI entry point (see tools/run_benchmarks.py)."""
    import argparse

    ap = argparse.ArgumentParser(description="Run the R2 benchmark harness and write a QA-M15 results JSON.")
    ap.add_argument("--root", default=str(ROOT), help="repo root (default: parent of studio_service/)")
    ap.add_argument("--reps", type=int, default=3, help="repetitions per benchmark (default 3; forge_full uses --forge-reps)")
    ap.add_argument("--forge-reps", type=int, default=1, help="repetitions for forge_full_package (default 1)")
    ap.add_argument("--no-forge-full", action="store_true", help="skip the forge_full_package leg")
    ap.add_argument("--no-verify-assets", action="store_true", help="skip the verify_assets leg")
    ap.add_argument("--out", default=None, help="write the results JSON to this path instead of docs/qa/runs/<date>_<sha>.json")
    args = ap.parse_args(argv)

    root = Path(args.root)
    results = run_suite(
        root,
        reps=args.reps,
        forge_reps=args.forge_reps,
        include_forge_full=not args.no_forge_full,
        include_verify_assets=not args.no_verify_assets,
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    else:
        out_path = write_results_json(results, root)
    print(f"suite={results['suite_name']} status={results['status']} sha={results['git_sha']}")
    for name, m in results["measurements"].items():
        print(f"  {name}: median_s={m['median_s']} peak_rss_mb={m['peak_rss_mb']}")
    print(f"results: {out_path}")
    return 0 if results["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
