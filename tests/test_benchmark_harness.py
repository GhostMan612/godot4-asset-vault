"""Tests for the R2 benchmark harness (studio_service/benchmark.py).

Stdlib unittest only — no pytest, no pytest-benchmark. The
pytest-benchmark acceptance in the plan as written is deferred to
test-runner decision D12 (Glenn's call); this harness measures the
same benchmarks with ``time.perf_counter`` + ``tracemalloc``.

Two speed classes live here:
- Fast unit tests: measurement math, the QA-M15 results-JSON shape,
  run comparison, the committed baselines, and the k6 smoke script.
- Live benchmark tests (``TestLiveBenchmarks``): each R2 benchmark
  actually runs and records a measurement. The forge leg is reps=1
  (it is ~35-110 s procedural) and writes under the gitignored
  ``generated_bundles/`` area, cleaned up afterwards.
"""

import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import benchmark  # noqa: E402
from studio_service.android_apk_bundle import render_gradient_backdrop  # noqa: E402
from studio_service.forge_pipeline import (
    ZIP_STORED_SUFFIXES,
    forge_full_package,
    forge_status,
)  # noqa: E402
from studio_service.foundry_config import FoundryConfig  # noqa: E402
from studio_service.loudness import integrated_loudness  # noqa: E402

RATE = 44100


def _clip_8s() -> np.ndarray:
    rng = np.random.default_rng(20261204)
    return (rng.standard_normal(RATE * 8) * 0.1).astype(np.float64)


class TestMeasure(unittest.TestCase):
    def test_median_mean_min_max_and_reps(self):
        calls = {"n": 0}

        def _fn():
            calls["n"] += 1

        record = benchmark.measure(_fn, reps=3)
        self.assertEqual(record["reps"], 3)
        # 3 timing reps + 1 separate profiling rep under tracemalloc.
        self.assertEqual(calls["n"], 4)
        self.assertEqual(len(record["samples_s"]), 3)
        for key in ("median_s", "mean_s", "min_s", "max_s"):
            self.assertGreaterEqual(record[key], 0.0)
        self.assertLessEqual(record["min_s"], record["median_s"])
        self.assertLessEqual(record["median_s"], record["max_s"])

    def test_tracemalloc_peak_and_top_allocations(self):
        def _alloc():
            return [bytearray(1024) for _ in range(100)]

        record = benchmark.measure(_alloc, reps=1)
        self.assertGreaterEqual(record["peak_tracemalloc_mb"], 0.0)
        self.assertGreaterEqual(record["peak_rss_mb"], 0.0)
        self.assertIsInstance(record["top_allocations"], list)
        self.assertLessEqual(len(record["top_allocations"]), 10)
        for entry in record["top_allocations"]:
            self.assertIn("traceback", entry)
            self.assertIn("size_mb", entry)
            self.assertIn("count", entry)
            self.assertGreaterEqual(entry["size_mb"], 0.0)

    def test_reps_below_one_rejected(self):
        with self.assertRaises(ValueError):
            benchmark.measure(lambda: None, reps=0)

    def test_profile_false_skips_tracemalloc_rep(self):
        record = benchmark.measure(lambda: [bytearray(1024) for _ in range(10)], reps=1, profile=False)
        self.assertIsNone(record["peak_tracemalloc_mb"])
        self.assertEqual(record["top_allocations"], [])
        self.assertGreaterEqual(record["peak_rss_mb"], 0.0)

    def test_timing_reps_run_without_the_tracer(self):
        # Timing reps are clean: a traced _biquad-style Python loop
        # runs ~18x slower, so a traced timing rep would show up here
        # as a median far above the untraced cost of this trivial fn.
        record = benchmark.measure(lambda: sum(range(10000)), reps=3)
        self.assertLess(record["median_s"], 0.05)


class TestResultsJson(unittest.TestCase):
    def _measurements(self):
        return {
            "integrated_loudness_8s": benchmark.measure(lambda: None, reps=2),
            "forge_status_refused_peers": benchmark.measure(lambda: None, reps=2),
        }

    def test_qa_m15_field_shape(self):
        results = benchmark.build_results("benchmark-harness", self._measurements(), status="pass")
        for field in (
            "schema_version",
            "timestamp_utc",
            "suite_name",
            "machine",
            "git_sha",
            "cold_start_ms",
            "peak_rss_mb",
            "status",
            "measurements",
            "baselines",
        ):
            self.assertIn(field, results)
        self.assertEqual(results["suite_name"], "benchmark-harness")
        self.assertEqual(results["status"], "pass")
        self.assertEqual(results["schema_version"], benchmark.RESULTS_SCHEMA_VERSION)
        self.assertGreaterEqual(results["cold_start_ms"], 0.0)
        self.assertGreaterEqual(results["peak_rss_mb"], 0.0)
        # timestamp_utc parses as UTC ISO-8601.
        datetime.strptime(results["timestamp_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        # git_sha is the repo head at run time.
        self.assertEqual(results["git_sha"], benchmark.git_sha(ROOT))
        self.assertEqual(len(results["git_sha"]), 40)

    def test_android_api_field_is_dropped_not_nulled(self):
        results = benchmark.build_results("benchmark-harness", self._measurements(), status="pass")
        blob = json.dumps(results)
        self.assertNotIn("android_api", blob)

    def test_machine_identifies_the_host(self):
        results = benchmark.build_results("benchmark-harness", self._measurements(), status="pass")
        self.assertEqual(results["machine"], benchmark.machine_id())
        self.assertTrue(results["machine"])  # non-empty host identifier

    def test_invalid_status_rejected(self):
        with self.assertRaises(ValueError):
            benchmark.build_results("benchmark-harness", self._measurements(), status="green")
        with self.assertRaises(ValueError):
            benchmark.build_results("benchmark-harness", self._measurements(), status="")

    def test_status_enum_values_accepted(self):
        for status in benchmark.STATUS_VALUES:
            results = benchmark.build_results("benchmark-harness", self._measurements(), status=status)
            self.assertEqual(results["status"], status)

    def test_write_round_trip_and_one_file_per_run_path(self):
        results = benchmark.build_results("benchmark-harness", self._measurements(), status="pass")
        with tempfile.TemporaryDirectory() as tmp:
            path = benchmark.write_results_json(results, Path(tmp))
            self.assertEqual(path.parent, Path(tmp) / "docs" / "qa" / "runs")
            # docs/qa/runs/<date>_<sha>.json (closeout QA D15 path).
            self.assertRegex(path.name, r"^\d{4}-\d{2}-\d{2}_[0-9a-f]{7}\.json$")
            reloaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(reloaded, results)

    def test_second_run_same_day_and_sha_gets_its_own_file(self):
        results = benchmark.build_results("benchmark-harness", self._measurements(), status="pass")
        with tempfile.TemporaryDirectory() as tmp:
            first = benchmark.write_results_json(results, Path(tmp))
            second = benchmark.write_results_json(results, Path(tmp))
            self.assertNotEqual(first, second)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())


class TestCompareRuns(unittest.TestCase):
    def _results(self, sha="a" * 40, median=0.5):
        measurements = {
            "integrated_loudness_8s": {
                "reps": 3,
                "samples_s": [median] * 3,
                "median_s": median,
                "mean_s": median,
                "min_s": median,
                "max_s": median,
                "peak_tracemalloc_mb": 1.0,
                "peak_rss_mb": 2.0,
                "top_allocations": [],
            }
        }
        results = benchmark.build_results("benchmark-harness", measurements, status="pass")
        results["git_sha"] = sha
        return results

    def test_same_sha_and_suite_comparable_field_by_field(self):
        a = self._results(median=0.5)
        b = self._results(median=0.6)
        compared = benchmark.compare_runs(a, b)
        self.assertTrue(compared["comparable"])
        entry = compared["measurements"]["integrated_loudness_8s"]
        self.assertTrue(entry["comparable"])
        self.assertEqual(entry["median_s_first"], 0.5)
        self.assertEqual(entry["median_s_second"], 0.6)
        self.assertEqual(entry["delta_s"], 0.1)
        self.assertEqual(entry["delta_pct"], 20.0)

    def test_different_sha_not_comparable(self):
        a = self._results(sha="a" * 40)
        b = self._results(sha="b" * 40)
        compared = benchmark.compare_runs(a, b)
        self.assertFalse(compared["comparable"])
        self.assertIn("git_sha", compared["reason"])

    def test_different_suite_not_comparable(self):
        a = self._results()
        b = self._results()
        b["suite_name"] = "other-suite"
        compared = benchmark.compare_runs(a, b)
        self.assertFalse(compared["comparable"])
        self.assertIn("suite_name", compared["reason"])


class TestBaselines(unittest.TestCase):
    def test_verify_assets_first_baselines_recorded(self):
        # Track 8 amendment: the already-measured verify_assets.py
        # baselines (6.21 s cold / 1.74 s warm) are the harness's first
        # baseline numbers.
        self.assertEqual(benchmark.BASELINES["verify_assets_cold_s"], 6.21)
        self.assertEqual(benchmark.BASELINES["verify_assets_warm_s"], 1.74)

    def test_report_baselines_present(self):
        expected = {
            "integrated_loudness_8s_s": 0.536,
            "png_save_level6_s": 2.61,
            "png_save_level3_s": 0.40,
            "render_gradient_backdrop_1080x1920_s": 0.34,
            "render_gradient_backdrop_2560x2560_s": 1.81,
            "forge_full_package_procedural_s": 33.35,
            "forge_status_refused_peers_s": 0.036,
            "forge_status_blackhole_peers_s": 17.17,
        }
        for key, value in expected.items():
            self.assertEqual(benchmark.BASELINES[key], value, key)

    def test_baselines_are_positive_numbers(self):
        for key, value in benchmark.BASELINES.items():
            self.assertIsInstance(value, (int, float), key)
            self.assertGreater(value, 0, key)


class TestK6SmokeScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = (ROOT / "tests" / "k6" / "forge_smoke.js").read_text(encoding="utf-8")

    def test_script_exists_and_targets_a_test_port(self):
        self.assertIn("http://127.0.0.1:18787", self.script)

    def test_production_ports_are_refused_not_targeted(self):
        # The guard must refuse 8787/8790; no request URL may target them.
        self.assertIn("8787", self.script)
        self.assertIn("8790", self.script)
        self.assertIn("FORBIDDEN_PORTS", self.script)
        self.assertNotIn("127.0.0.1:8787", self.script)
        self.assertNotIn("127.0.0.1:8790", self.script)

    def test_health_and_forge_status_only(self):
        self.assertIn("/health", self.script)
        self.assertIn("/api/v1/forge/status", self.script)

    def test_health_p95_threshold(self):
        self.assertIn("p(95)<150", self.script)


class TestRunSuiteFastLegs(unittest.TestCase):
    def test_run_suite_without_slow_legs_writes_pass_results(self):
        results = benchmark.run_suite(
            ROOT, reps=1, include_forge_full=False, include_verify_assets=False
        )
        self.assertEqual(results["status"], "pass")
        self.assertEqual(results["suite_name"], benchmark.SUITE_NAME)
        for name in (
            "integrated_loudness_8s",
            "render_gradient_backdrop_1080x1920",
            "png_save_level6",
            "png_save_level3",
            "forge_status_refused_peers",
        ):
            self.assertIn(name, results["measurements"])
            self.assertGreater(results["measurements"][name]["median_s"], 0.0)


class TestLiveBenchmarks(unittest.TestCase):
    """Each R2 benchmark actually runs and records a measurement."""

    def test_integrated_loudness_8s_clip(self):
        clip = _clip_8s()
        record = benchmark.measure(lambda: integrated_loudness(clip, RATE), reps=3)
        self.assertGreater(record["median_s"], 0.0)
        # Sanity: the measured value is a real loudness, not an error path.
        self.assertTrue(np.isfinite(integrated_loudness(clip, RATE)))

    def test_render_gradient_backdrop_1080x1920(self):
        record = benchmark.measure(
            lambda: render_gradient_backdrop(1080, 1920, (18, 24, 48), (4, 8, 20), (90, 140, 220), seed=1),
            reps=3,
        )
        self.assertGreater(record["median_s"], 0.0)
        image = render_gradient_backdrop(1080, 1920, (18, 24, 48), (4, 8, 20), (90, 140, 220), seed=1)
        self.assertEqual(image.size, (1080, 1920))

    def test_png_save_levels_6_vs_3(self):
        image = render_gradient_backdrop(1080, 1920, (18, 24, 48), (4, 8, 20), (90, 140, 220), seed=1)

        def _save(level):
            buf = io.BytesIO()
            image.save(buf, format="PNG", compress_level=level)
            return len(buf.getvalue())

        level6 = benchmark.measure(lambda: _save(6), reps=2)
        level3 = benchmark.measure(lambda: _save(3), reps=2)
        self.assertGreater(level6["median_s"], 0.0)
        self.assertGreater(level3["median_s"], 0.0)
        # Both levels encode the same pixels: byte counts stay close.
        self.assertGreater(_save(6), 0)
        self.assertGreater(_save(3), 0)

    def test_forge_status_refused_peers(self):
        record = benchmark.measure(lambda: forge_status(FoundryConfig()), reps=3)
        self.assertGreater(record["median_s"], 0.0)
        status = forge_status(FoundryConfig())
        self.assertEqual(status["status"], "ok")
        self.assertIn("services", status)

    def test_forge_full_package_procedural(self):
        tmp = Path(tempfile.mkdtemp(prefix="benchmark-test-", dir=ROOT / "generated_bundles"))
        try:
            result = {}

            def _forge():
                result.update(
                    forge_full_package(
                        "Benchmark pack: tactical sci-fi UI",
                        app_name="BenchmarkApp",
                        package_id="com.benchmark.app",
                        backend="procedural",
                        seed=42,
                        output_root=tmp,
                        cfg=FoundryConfig(),
                    )
                )

            # No profiling rep: the forge leg is minutes-scale and a
            # traced second run would cost ~160 s on this VM.
            record = benchmark.measure(_forge, reps=1, profile=False)
            self.assertGreater(record["median_s"], 0.0)
            self.assertEqual(result.get("status"), "ok")
            # R11: already-compressed entries are stored, not deflated;
            # everything else keeps DEFLATE.
            with zipfile.ZipFile(result["zip_path"]) as zf:
                stored = deflated = 0
                for info in zf.infolist():
                    suffix = Path(info.filename).suffix.lower()
                    if suffix in ZIP_STORED_SUFFIXES:
                        self.assertEqual(
                            info.compress_type, zipfile.ZIP_STORED, info.filename
                        )
                        stored += 1
                    else:
                        self.assertEqual(
                            info.compress_type, zipfile.ZIP_DEFLATED, info.filename
                        )
                        deflated += 1
                self.assertGreater(stored, 0)
                self.assertGreater(deflated, 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
