"""Tests for the Q8 flake-triage rerun harness (scripts/rerun_suite.py).

Stdlib unittest only — no pytest, no new dependencies (D12).

Two classes live here:
- Fast unit tests: unittest-output parsing, status classification, the
  QA-M15 record shape, the one-file-per-run naming, TMPDIR defaulting.
- Live harness tests (``TestLiveHarness``): the harness actually runs
  against a synthetic suite in a temp dir — a passing test, a
  deterministic failure, and a flake (fails on first run, passes on
  rerun) — proving the failing-test-only rerun path end to end.
"""

import importlib.util
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SPEC = importlib.util.spec_from_file_location(
    "rerun_suite", str(ROOT / "scripts" / "rerun_suite.py"))
rerun_suite = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rerun_suite)


def _sample_output(ok=True, failures=(), errors=(), ran=3, skipped=()):
    lines = []
    for name, module in failures:
        lines.append(f"FAIL: {name} ({module})")
    for name, module in errors:
        lines.append(f"ERROR: {name} ({module})")
    for name, module in skipped:
        lines.append(f"{name} ({module}) ... skipped 'quarantined: see runbook'")
    lines.append(f"Ran {ran} tests")
    lines.append("OK" if ok else "FAILED (failures=1)")
    return "\n".join(lines) + "\n"


class TestParseUnittestOutput(unittest.TestCase):
    def test_green_run_parses(self):
        result = rerun_suite.parse_unittest_output(_sample_output(ok=True))
        self.assertTrue(result["ok"])
        self.assertEqual(result["ran"], 3)
        self.assertEqual(result["failures"], [])
        self.assertEqual(result["errors"], [])

    def test_failure_ids_become_dotted_tests_ids(self):
        text = _sample_output(
            ok=False,
            failures=[("test_http_body_over_1mib_is_413",
                       "test_nits_sweep.TestMcpHttp")],
            errors=[("test_x", "test_y.TestZ")],
            ran=491)
        result = rerun_suite.parse_unittest_output(text)
        self.assertFalse(result["ok"])
        self.assertEqual(result["ran"], 491)
        self.assertEqual(
            result["failures"],
            ["tests.test_nits_sweep.TestMcpHttp."
             "test_http_body_over_1mib_is_413"])
        self.assertEqual(result["errors"], ["tests.test_y.TestZ.test_x"])

    def test_real_full_id_fail_lines_parse(self):
        # Verbatim shape from a live run on this Python: the parens
        # carry the full dotted id, not just module.Class.
        text = (
            "test_flakes_once (test_synth.TestSynth.test_flakes_once)"
            " ... FAIL\n"
            "FAIL: test_flakes_once "
            "(test_synth.TestSynth.test_flakes_once)\n"
            "Ran 3 tests\n"
            "FAILED (failures=1)\n")
        result = rerun_suite.parse_unittest_output(text)
        self.assertFalse(result["ok"])
        self.assertEqual(
            result["failures"],
            ["tests.test_synth.TestSynth.test_flakes_once"])

    def test_discovery_module_is_prefixed_with_tests_package(self):
        # Discovery imports modules top-level; the rerun must address
        # them as the tests package from the repo root.
        self.assertEqual(
            rerun_suite.to_dotted_id("test_a", "test_b.TestC"),
            "tests.test_b.TestC.test_a")
        self.assertEqual(
            rerun_suite.to_dotted_id("test_a", "tests.test_b.TestC"),
            "tests.test_b.TestC.test_a")

    def test_full_id_parenthesized_form_is_not_doubled(self):
        # This Python prints the full id in parens:
        #   FAIL: test_a (test_b.TestC.test_a)
        # — the test name must not be appended a second time.
        self.assertEqual(
            rerun_suite.to_dotted_id(
                "test_a", "test_b.TestC.test_a"),
            "tests.test_b.TestC.test_a")

    def test_non_test_module_is_not_prefixed(self):
        # e.g. unittest.loader._FailedTest on an import error: the
        # dotted id is already runnable and must not gain a tests.
        # prefix.
        self.assertEqual(
            rerun_suite.to_dotted_id(
                "test_x", "unittest.loader._FailedTest.test_x"),
            "unittest.loader._FailedTest.test_x")

    def test_skipped_lines_parse(self):
        text = _sample_output(
            ok=True, skipped=[("test_a", "test_b.TestC")], ran=3)
        result = rerun_suite.parse_unittest_output(text)
        self.assertTrue(result["ok"])
        self.assertEqual(result["skipped"], ["tests.test_b.TestC.test_a"])

    def test_unparseable_output_is_not_ok(self):
        result = rerun_suite.parse_unittest_output(
            "Traceback (most recent call last):\n  ...\n")
        self.assertFalse(result["ok"])
        self.assertEqual(result["ran"], 0)


class TestClassify(unittest.TestCase):
    def _run(self, ok=True, skipped=()):
        return {"ok": ok, "ran": 1, "failures": [], "errors": [],
                "skipped": list(skipped), "duration_s": 0.1}

    def test_all_green_is_pass(self):
        self.assertEqual(
            rerun_suite.classify([self._run(), self._run()], [], []),
            "pass")

    def test_failure_then_clean_rerun_is_flaky(self):
        runs = [self._run(), self._run(ok=False)]
        reruns = [{"ok": True}]
        self.assertEqual(rerun_suite.classify(runs, reruns, []), "flaky")

    def test_failure_then_failed_rerun_is_fail(self):
        runs = [self._run(ok=False)]
        reruns = [{"ok": False}]
        self.assertEqual(rerun_suite.classify(runs, reruns, []), "fail")

    def test_failure_with_no_rerun_is_fail(self):
        # A run that died with no parseable failures has no test ids
        # to rerun; it must never classify as flaky.
        runs = [self._run(ok=False)]
        self.assertEqual(rerun_suite.classify(runs, [], []), "fail")

    def test_green_with_active_quarantine_is_quarantined(self):
        q = ["tests.test_b.TestC.test_a"]
        runs = [self._run(skipped=q), self._run(skipped=q)]
        self.assertEqual(rerun_suite.classify(runs, [], q), "quarantined")

    def test_green_with_stale_quarantine_is_pass(self):
        # Quarantined test ran instead of being skipped: the
        # quarantine is stale, but the suite is green — pass, with the
        # staleness noted on the record (see TestBuildRecord).
        q = ["tests.test_b.TestC.test_a"]
        runs = [self._run(skipped=[])]
        self.assertEqual(rerun_suite.classify(runs, [], q), "pass")


class TestBuildRecord(unittest.TestCase):
    def test_qa_m15_shape_fields(self):
        record = rerun_suite.build_record(
            "full-suite",
            [{"ok": True, "ran": 491, "failures": [], "errors": [],
              "skipped": [], "duration_s": 1.0, "index": 1}],
            [], [], [], [])
        for field in ("timestamp_utc", "suite_name", "machine",
                      "git_sha", "status"):
            self.assertIn(field, record, f"missing QA-M15 field {field}")
        self.assertEqual(record["schema_version"], 1)
        self.assertEqual(record["status"], "pass")
        self.assertIn(record["status"], rerun_suite.STATUS_VALUES)

    def test_status_enum_is_the_qa_d15_enum(self):
        self.assertEqual(rerun_suite.STATUS_VALUES,
                         ("pass", "fail", "flaky", "quarantined"))

    def test_record_path_is_one_file_per_run(self):
        path = rerun_suite.default_record_path("3184783" + "0" * 33)
        self.assertEqual(path.parent.name, "runs")
        self.assertEqual(path.parent.parent.name, "qa")
        self.assertTrue(path.name.startswith("20"),
                        f"record name must start with the date: {path.name}")
        self.assertIn("_3184783", path.name)
        self.assertTrue(path.name.endswith(".json"))

    def test_write_record_round_trips(self):
        record = rerun_suite.build_record("full-suite", [], [], [], [], [])
        with tempfile.TemporaryDirectory() as tmp:
            path = rerun_suite.write_record(
                record, Path(tmp) / "2026-12-06_3184783.json")
            loaded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["status"], "pass")
        self.assertEqual(loaded["git_sha"], record["git_sha"])


class TestEnsureTmpdir(unittest.TestCase):
    def test_existing_tmpdir_is_kept(self):
        env = rerun_suite.ensure_tmpdir({"TMPDIR": "/somewhere/else"})
        self.assertEqual(env["TMPDIR"], "/somewhere/else")

    def test_missing_tmpdir_defaults_to_scratch(self):
        env = rerun_suite.ensure_tmpdir({"HOME": "/nonexistent-home"})
        self.assertEqual(env["TMPDIR"],
                         str(rerun_suite.DEFAULT_TMPDIR))
        self.assertTrue(Path(env["TMPDIR"]).is_dir())


class TestLiveHarness(unittest.TestCase):
    """The harness against a synthetic suite in a temp dir."""

    def _write_suite(self, tmp):
        tests_dir = Path(tmp) / "tests"
        tests_dir.mkdir()
        (tests_dir / "__init__.py").write_text("", encoding="utf-8")
        (tests_dir / "test_synth.py").write_text(textwrap.dedent("""\
            import os
            import unittest
            from pathlib import Path

            MARKER = Path(os.environ["SYNTH_MARKER"])

            class TestSynth(unittest.TestCase):
                def test_always_passes(self):
                    self.assertTrue(True)

                def test_flakes_once(self):
                    # Fails on the first discovery run, passes after:
                    # a synthetic flake for the rerun path.
                    if not MARKER.exists():
                        MARKER.write_text("seen", encoding="utf-8")
                        self.fail("synthetic first-run flake")

                def test_always_fails(self):
                    if os.environ.get("SYNTH_INCLUDE_REAL_FAILURE"):
                        self.fail("synthetic real failure")
            """), encoding="utf-8")
        return tmp

    def test_flake_is_rerun_only_and_classified_flaky(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_suite(tmp)
            env = dict(os.environ)
            env["SYNTH_MARKER"] = str(Path(tmp) / "marker")
            # Point the harness at the synthetic root: run_unittest
            # takes cwd, but discovery is hardcoded to -s tests, so
            # run the pieces directly against the temp cwd.
            result, _dur, _raw = rerun_suite.run_unittest(cwd=tmp, env=env)
            self.assertFalse(result["ok"])
            self.assertEqual(
                result["failures"],
                ["tests.test_synth.TestSynth.test_flakes_once"])
            rerun, _d2, _r2 = rerun_suite.run_unittest(
                test_ids=result["failures"], cwd=tmp, env=env)
            self.assertTrue(rerun["ok"])
            status = rerun_suite.classify(
                [dict(result, index=1)], [dict(rerun, run_index=1)], [])
            self.assertEqual(status, "flaky")

    def test_real_failure_stays_fail_after_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_suite(tmp)
            env = dict(os.environ)
            env["SYNTH_MARKER"] = str(Path(tmp) / "marker")
            env["SYNTH_INCLUDE_REAL_FAILURE"] = "1"
            result, _dur, _raw = rerun_suite.run_unittest(cwd=tmp, env=env)
            self.assertFalse(result["ok"])
            rerun, _d2, _r2 = rerun_suite.run_unittest(
                test_ids=result["failures"] + result["errors"],
                cwd=tmp, env=env)
            self.assertFalse(rerun["ok"])
            status = rerun_suite.classify(
                [dict(result, index=1)], [dict(rerun, run_index=1)], [])
            self.assertEqual(status, "fail")


if __name__ == "__main__":
    unittest.main()
