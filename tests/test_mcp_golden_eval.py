"""Golden tool-selection eval (R23, m5c).

A deterministic eval for the MCP tool surface: 17 real prompts in
``tests/golden/forge_plan_cases.jsonl`` map to an expected tool, an
expected tool sequence, and required args. The eval checks each prompt
against the live ``TOOLS`` descriptions/schemas — keyword matching over
tool names, descriptions, schema property names and enum values — with
NO LLM involved. It never calls live Ollama: the forge-plan half runs
against a deterministic mock LLM (see below).

Track 8 (QA) amendment — golden-set shape: the fixture is
``tests/golden/forge_plan_cases.jsonl`` (brief -> expected tool sequence
+ expected plan fields), run against a deterministic mock LLM, with
per-case pass/fail and an aggregate score + CI threshold
(``GOLDEN_SCORE_THRESHOLD``). Recall@K is N/A for the forge: there is
no retrieval, no vector store, no embeddings — the forge's LLM use is
plan generation. The R5 stdout-purity gate is reused inside the eval
harness: ``run_golden_eval`` returns its report instead of printing,
and the aggregate test asserts the eval produces zero stdout (the same
assertion shape as ``test_import_produces_zero_stdout``).

Track 10 (Local AI) amendment — schema-conformant LLM outputs: the
fixture asserts the L1 expected shapes for the plan/palette/cue JSON
the mock LLM returns (``validate_plan_json`` / ``validate_palette_json``
/ ``validate_cue_json``). The shapes are taken from the live code
paths that consume them — ``plan_assets``'s cleaning bounds, the
shared hex validator (M27), and ``_sanitize_cues``'s roles/buses/peak/
fade bounds — so a mock that emits valid-JSON-wrong-shape fails the
eval the same way a live model would fall back (M28).

Acceptance: the eval passes; deliberately breaking a tool description
fails the eval. The sensitivity tests below prove the second half in
the suite itself (a neutered ``forge_plan`` description flips all 8
plan cases to ``forge_full_package``), and the same breakage was
demonstrated in a scratch run for the PR body.
"""

import copy
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools as tools  # noqa: E402
from studio_service import android_apk_bundle as bundle  # noqa: E402
from studio_service import image_forge  # noqa: E402

GOLDEN_FIXTURE = ROOT / "tests" / "golden" / "forge_plan_cases.jsonl"
# CI threshold: a golden set with a known failure is a broken eval,
# not a threshold to tune — every case must pass.
GOLDEN_SCORE_THRESHOLD = 1.0
# The winning tool must beat the runner-up by at least this much, so a
# small description drift (one lost keyword) trips the eval before the
# selection itself flips.
MIN_SELECTION_MARGIN = 2

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SLUG_RE = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")
# Cue-sheet bounds, mirroring _sanitize_cues in audio_studio_tools.
_CUE_ROLES = {"sfx", "ui", "vox", "bgm", "ambience"}
_CUE_BUSES = {"SFX", "VOX", "Music", "Ambience"}
# Name tokens count most (the tool's own name), then description
# tokens, then schema tokens (property names, enum values).
_NAME_WEIGHT = 3
_DESCRIPTION_WEIGHT = 2
_SCHEMA_WEIGHT = 1


def load_golden_cases(path: Path = GOLDEN_FIXTURE) -> list[dict]:
    """Load the golden fixture: one JSON object per line, no blanks."""
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            cases.append(json.loads(line))
    return cases


# ---------------------------------------------------------------------------
# Deterministic tool selection (no LLM): keyword matching over TOOLS.
# ---------------------------------------------------------------------------


def _tokens(text: object) -> list[str]:
    return _TOKEN_RE.findall(str(text).lower())


def _token_match(a: str, b: str) -> bool:
    """Equal, or one is a prefix of the other (``plan``/``planned``,
    ``sprite``/``sprites``). The length guard keeps 2-letter tokens
    such as ``ui`` exact-only, so ``fi`` never matches ``feature``."""
    return a == b or (len(a) >= 4 and b.startswith(a)) or (len(b) >= 4 and a.startswith(b))


def _walk_schema(schema: object, out: list[str]) -> None:
    """Collect schema tokens: property names (recursively) and enum
    values — the schema half of the tool's advertised surface."""
    if not isinstance(schema, dict):
        return
    props = schema.get("properties")
    if isinstance(props, dict):
        for name, sub in props.items():
            out.extend(_tokens(name))
            if isinstance(sub, dict):
                enum = sub.get("enum")
                if isinstance(enum, list):
                    for value in enum:
                        out.extend(_tokens(value))
                _walk_schema(sub, out)
    items = schema.get("items")
    if isinstance(items, dict):
        _walk_schema(items, out)


def _tool_profile(tool: dict) -> dict[str, int]:
    """token -> best weight for one tool: description tokens, then
    schema tokens (never downgrading a token already seen)."""
    profile: dict[str, int] = {}
    for tok in _tokens(tool.get("description", "")):
        profile[tok] = max(profile.get(tok, 0), _DESCRIPTION_WEIGHT)
    schema_tokens: list[str] = []
    _walk_schema(tool.get("input_schema") or {}, schema_tokens)
    for tok in schema_tokens:
        profile[tok] = max(profile.get(tok, 0), _SCHEMA_WEIGHT)
    return profile


def _score_tool(prompt_tokens: list[str], profile: dict[str, int], name_tokens: list[str]) -> int:
    """Each distinct prompt token contributes its best matching weight
    once: a name-token hit beats a description hit beats a schema hit."""
    total = 0
    for tok in set(prompt_tokens):
        best = 0
        for name_tok in name_tokens:
            if _token_match(tok, name_tok):
                best = max(best, _NAME_WEIGHT)
        for profile_tok, weight in profile.items():
            if _token_match(tok, profile_tok):
                best = max(best, weight)
        total += best
    return total


def select_tool(prompt: str, tools_map: dict) -> list[tuple[int, str]]:
    """Rank every tool for ``prompt``: ``[(score, name), ...]`` best
    first, ties broken by name so the ranking is deterministic."""
    scored = [
        (_score_tool(_tokens(prompt), _tool_profile(tool), _tokens(name.replace("_", " "))), name)
        for name, tool in tools_map.items()
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return scored


# ---------------------------------------------------------------------------
# L1 expected-shape validators (Track 10 amendment): the schema-contract
# assertions for the plan/palette/cue JSON a mock LLM returns. Bounds
# mirror the live consumers, not the handbook: plan_assets' _safe_int
# ranges, the shared hex validator (M27), _sanitize_cues' roles/buses/
# peak/fade bounds. Each returns a list of errors; [] is conformant.
# ---------------------------------------------------------------------------


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_plan_json(obj: object) -> list[str]:
    """Expected shape of the ``_ollama_chat`` plan JSON consumed by
    ``plan_assets``: sprites/backgrounds/splash/ui lists of 1-4 items,
    slug-style names, short prompts, frames 2-16, dimensions 256-2560."""
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["plan JSON must be an object"]
    for key in ("sprites", "backgrounds", "splash", "ui"):
        items = obj.get(key)
        if not isinstance(items, list):
            errors.append(f"plan.{key} must be a list")
            continue
        if not 1 <= len(items) <= 4:
            errors.append(f"plan.{key} must have 1-4 items, got {len(items)}")
        for index, item in enumerate(items):
            where = f"plan.{key}[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{where} must be an object")
                continue
            name = item.get("name")
            if not isinstance(name, str) or not _SLUG_RE.match(name):
                errors.append(f"{where}.name must be a slug-style string, got {name!r}")
            prompt = item.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                errors.append(f"{where}.prompt must be a non-empty string")
            if key == "sprites":
                frames = item.get("frames")
                if frames is not None and (not _is_int(frames) or not 2 <= frames <= 16):
                    errors.append(f"{where}.frames must be an int in 2..16, got {frames!r}")
            if key == "backgrounds":
                for dim in ("width", "height"):
                    value = item.get(dim)
                    if value is not None and (not _is_int(value) or not 256 <= value <= 2560):
                        errors.append(f"{where}.{dim} must be an int in 256..2560, got {value!r}")
    return errors


def validate_palette_json(obj: object) -> list[str]:
    """Expected shape of the palette JSON consumed by
    ``expand_brief_via_local_llm``: four 6-digit hex colors (checked
    with the production validator), a mood, and a tagline within the
    80-char Play max."""
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["palette JSON must be an object"]
    for key in ("primary", "secondary", "accent", "highlight"):
        if not bundle.is_valid_hex_color(obj.get(key)):
            errors.append(f"palette.{key} must be a 6-digit hex color, got {obj.get(key)!r}")
    for key in ("mood", "tagline"):
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"palette.{key} must be a non-empty string")
    tagline = obj.get("tagline")
    if isinstance(tagline, str) and len(tagline) > 80:
        errors.append(f"palette.tagline exceeds the 80-char Play max ({len(tagline)})")
    return errors


def validate_cue_json(obj: object) -> list[str]:
    """Expected shape of the cue-sheet JSON consumed by
    ``generate_cue_sheet`` / ``_sanitize_cues``: a ``cues`` list whose
    entries name a source, use a known role/bus, and stay inside the
    peak (-6..-1 dB) and fade (0..10 ms) bounds."""
    errors: list[str] = []
    cues = obj.get("cues") if isinstance(obj, dict) else None
    if not isinstance(cues, list):
        return ["cue JSON must be an object with a 'cues' list"]
    if not cues:
        errors.append("cue JSON has no cues")
    for index, cue in enumerate(cues):
        where = f"cues[{index}]"
        if not isinstance(cue, dict):
            errors.append(f"{where} must be an object")
            continue
        cue_id = cue.get("id")
        if not isinstance(cue_id, str) or not cue_id.strip():
            errors.append(f"{where}.id must be a non-empty string")
        source = cue.get("source")
        if not isinstance(source, str) or not source.strip():
            errors.append(f"{where}.source must be a non-empty string")
        role = cue.get("role")
        if role not in _CUE_ROLES:
            errors.append(f"{where}.role must be one of {sorted(_CUE_ROLES)}, got {role!r}")
        bus = cue.get("bus")
        if bus not in _CUE_BUSES:
            errors.append(f"{where}.bus must be one of {sorted(_CUE_BUSES)}, got {bus!r}")
        peak = cue.get("target_peak_db")
        if not _is_number(peak) or not -6.0 <= peak <= -1.0:
            errors.append(f"{where}.target_peak_db must be a number in -6.0..-1.0, got {peak!r}")
        fade = cue.get("fade_ms")
        if not _is_int(fade) or not 0 <= fade <= 10:
            errors.append(f"{where}.fade_ms must be an int in 0..10, got {fade!r}")
        loop = cue.get("loop")
        if not isinstance(loop, bool):
            errors.append(f"{where}.loop must be a bool, got {loop!r}")
    return errors


# ---------------------------------------------------------------------------
# Argument / schema conformance: the fixture's args must satisfy the
# tool's input_schema (required present, no unknown args, JSON types
# and enum values match) — checked recursively for object args.
# ---------------------------------------------------------------------------

_JSON_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": _is_number,
    "integer": _is_int,
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


def _check_value_against_schema(value: object, schema: dict, where: str, failures: list[str]) -> None:
    expected = schema.get("type")
    if expected and expected in _JSON_TYPE_CHECKS and not _JSON_TYPE_CHECKS[expected](value):
        failures.append(f"{where}: expected {expected}, got {type(value).__name__}")
        return
    enum = schema.get("enum")
    if isinstance(enum, list) and value not in enum:
        failures.append(f"{where}: {value!r} not in enum {enum}")
    if expected == "object" and isinstance(value, dict):
        _check_args_against_schema(value, schema, where, failures)
    if expected == "array" and isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                _check_value_against_schema(item, items, f"{where}[{index}]", failures)


def _check_args_against_schema(args: object, schema: dict, where: str, failures: list[str]) -> None:
    if not isinstance(args, dict):
        failures.append(f"{where}: arguments must be an object")
        return
    props = schema.get("properties") or {}
    for key, value in args.items():
        if key not in props:
            failures.append(f"{where}: unknown argument {key!r} (not in tool schema)")
            continue
        _check_value_against_schema(value, props[key], f"{where}.{key}", failures)


# ---------------------------------------------------------------------------
# The eval harness: pure function, no stdout (R5 gate shape — see the
# aggregate test). Returns the per-case report + aggregate score.
# ---------------------------------------------------------------------------


def run_golden_eval(cases: list[dict], tools_map: dict) -> dict:
    """Run the golden eval over ``cases`` against ``tools_map``.

    Per case: (1) the selector must pick ``expected_tool`` with at
    least ``MIN_SELECTION_MARGIN`` over the runner-up; (2) every
    ``keywords`` term must appear in the expected tool's description
    (the tripwire a broken description hits); (3) every tool in
    ``expected_tool_sequence`` must exist, with its required args
    present and schema-conformant; (4) any mock LLM JSON in the case
    must be schema-conformant per the L1 validators.
    """
    results = []
    for case in cases:
        failures: list[str] = []
        expected = case["expected_tool"]
        ranked = select_tool(case["prompt"], tools_map)
        best_score, best = ranked[0]
        runner_score, runner = ranked[1]
        margin = best_score - runner_score
        if best != expected:
            failures.append(f"selected {best} (score {best_score}), expected {expected}")
        if margin < MIN_SELECTION_MARGIN:
            failures.append(
                f"selection margin {margin} < {MIN_SELECTION_MARGIN} "
                f"(winner {best} {best_score}, runner-up {runner} {runner_score})"
            )
        tool = tools_map.get(expected)
        if tool is None:
            failures.append(f"expected tool {expected!r} not in TOOLS")
        else:
            description = tool.get("description", "")
            for keyword in case.get("keywords", []):
                if keyword.lower() not in description.lower():
                    failures.append(f"keyword {keyword!r} missing from {expected} description")
        sequence = case.get("expected_tool_sequence", [expected])
        if not sequence or sequence[0] != expected:
            failures.append(f"tool sequence {sequence} must start with {expected}")
        args_map = case.get("args", {})
        for name in sequence:
            seq_tool = tools_map.get(name)
            if seq_tool is None:
                failures.append(f"sequence tool {name!r} not in TOOLS")
                continue
            schema = seq_tool.get("input_schema") or {}
            supplied = args_map.get(name)
            if supplied is None:
                failures.append(f"no args supplied for sequence tool {name!r}")
                continue
            for required in schema.get("required", []):
                if required not in supplied:
                    failures.append(f"sequence tool {name!r} missing required arg {required!r}")
            _check_args_against_schema(supplied, schema, f"{case['id']}:{name}", failures)
        if "mock_plan" in case:
            failures.extend(validate_plan_json(case["mock_plan"]))
        if "mock_palette" in case:
            failures.extend(validate_palette_json(case["mock_palette"]))
        if "mock_cues" in case:
            failures.extend(validate_cue_json({"cues": case["mock_cues"]}))
        results.append(
            {
                "id": case["id"],
                "passed": not failures,
                "failures": failures,
                "selected_tool": best,
                "score": best_score,
                "margin": margin,
            }
        )
    passed = sum(1 for result in results if result["passed"])
    total = len(results)
    return {
        "cases": results,
        "passed": passed,
        "failed": total - passed,
        "total": total,
        "score": passed / total if total else 0.0,
        "threshold": GOLDEN_SCORE_THRESHOLD,
    }


class TestGoldenFixture(unittest.TestCase):
    def test_fixture_shape(self):
        # R23 scope: 10-20 real prompts; one JSON object per line.
        cases = load_golden_cases()
        self.assertGreaterEqual(len(cases), 10)
        self.assertLessEqual(len(cases), 20)
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)), "golden case ids must be unique")
        for case in cases:
            self.assertIn(case["expected_tool"], tools.TOOLS)
            self.assertIn("prompt", case)
            self.assertIn("args", case)

    def test_fixture_covers_more_than_one_tool(self):
        # A golden set that only ever selects forge_plan would prove
        # nothing about tool selection.
        cases = load_golden_cases()
        selected = {case["expected_tool"] for case in cases}
        self.assertGreaterEqual(len(selected), 8)


class TestGoldenEval(unittest.TestCase):
    def test_golden_eval_passes_at_threshold(self):
        cases = load_golden_cases()
        # R5 stdout-purity gate, reused inside the eval harness: the
        # harness returns its report instead of printing, so running it
        # must produce exactly zero stdout — the same assertion shape
        # as test_import_produces_zero_stdout.
        with redirect_stdout(io.StringIO()) as captured:
            report = run_golden_eval(cases, tools.TOOLS)
        self.assertEqual(captured.getvalue(), "")
        self.assertEqual(report["total"], len(cases))
        self.assertGreaterEqual(
            report["score"],
            report["threshold"],
            "golden eval below threshold "
            f"({report['passed']}/{report['total']} passed): "
            + "; ".join(
                f"{result['id']}: {', '.join(result['failures'])}"
                for result in report["cases"]
                if not result["passed"]
            ),
        )
        for result in report["cases"]:
            self.assertTrue(result["passed"], f"golden case {result['id']}: {result['failures']}")

    def test_golden_eval_reports_per_case_results(self):
        # The report carries per-case pass/fail (Track 8 amendment),
        # so a future failure names the case instead of just a score.
        report = run_golden_eval(load_golden_cases(), tools.TOOLS)
        self.assertEqual(len(report["cases"]), report["total"])
        for result in report["cases"]:
            self.assertIn("id", result)
            self.assertIn("passed", result)
            self.assertIn("failures", result)
            self.assertIn("selected_tool", result)
            self.assertIn("margin", result)


class TestGoldenMockLlmEndToEnd(unittest.TestCase):
    """Track 8 amendment: the golden plan cases run against a
    deterministic mock LLM — never live Ollama. Both LLM call sites
    are patched: the palette chat (android_apk_bundle._ollama_chat)
    and the plan chat (image_forge._ollama_chat). The mock outputs
    must actually be applied: a plan that fell back to every default
    would carry source "deterministic_fallback" and the default
    palette, and fail the field assertions below."""

    def test_plan_cases_run_against_mock_llm(self):
        cases = [case for case in load_golden_cases() if "mock_plan" in case]
        self.assertEqual(len(cases), 8)
        for case in cases:
            with self.subTest(case=case["id"]):
                with (
                    mock.patch.object(
                        image_forge, "_ollama_chat", return_value=json.dumps(case["mock_plan"])
                    ),
                    mock.patch.object(
                        bundle, "_ollama_chat", return_value=json.dumps(case["mock_palette"])
                    ),
                ):
                    result = tools.call_tool("forge_plan", case["args"]["forge_plan"])
                self.assertEqual(result["status"], "ok")
                plan = result["plan"]
                expected = case["expected_plan"]
                self.assertEqual(plan["palette"], expected["palette"])
                self.assertEqual(
                    [item["name"] for item in plan["sprites"]], expected["sprite_names"]
                )
                self.assertEqual(
                    [item["name"] for item in plan["backgrounds"]],
                    expected["background_names"],
                )
                self.assertEqual(
                    [item["name"] for item in plan["splash"]], expected["splash_names"]
                )
                self.assertEqual([item["name"] for item in plan["ui"]], expected["ui_names"])
                self.assertTrue(plan["source"].startswith(expected["source_prefix"]))

    def test_cue_case_runs_against_mock_llm(self):
        case = next(c for c in load_golden_cases() if c["id"] == "cue-sheet")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_dir = root / "sfx"
            source_dir.mkdir()
            for name in case["mock_cue_sources"]:
                (source_dir / name).write_bytes(b"RIFF")
            with (
                mock.patch.object(tools, "ROOT", root),
                mock.patch.object(
                    tools, "_ollama_generate", return_value=json.dumps({"cues": case["mock_cues"]})
                ),
            ):
                result = tools.generate_cue_sheet(case["args"]["generate_cue_sheet"])
            on_disk = json.loads((root / "packed" / "cue_sheet.json").read_text())
        self.assertTrue(result["llm_used"])
        self.assertEqual(result["dropped_sources"], [])
        got = [(c["id"], c["source"], c["role"], c["bus"]) for c in result["cue_sheet"]["cues"]]
        expected = [
            (c["id"], c["source"], c["role"], c["bus"]) for c in case["expected_cues"]
        ]
        self.assertEqual(got, expected)
        self.assertEqual(
            [c["source"] for c in on_disk["cues"]],
            [c["source"] for c in case["expected_cues"]],
        )


class TestGoldenEvalSensitivity(unittest.TestCase):
    """Acceptance, second half: deliberately breaking the tool surface
    must fail the eval. All mutations are in-memory copies of TOOLS /
    the fixture — nothing on disk is touched."""

    def test_broken_tool_description_fails_eval(self):
        # Neuter forge_plan's description: the discriminating words
        # (manifest, palette, sprites, pixels) are gone, so every plan
        # prompt now selects forge_full_package instead.
        cases = load_golden_cases()
        broken = copy.deepcopy(tools.TOOLS)
        broken["forge_plan"]["description"] = "Turn a brief into a plan."
        report = run_golden_eval(cases, broken)
        self.assertLess(report["score"], report["threshold"])
        failed = {result["id"] for result in report["cases"] if not result["passed"]}
        plan_ids = {case["id"] for case in cases if case["expected_tool"] == "forge_plan"}
        self.assertEqual(failed & plan_ids, plan_ids)
        plan_results = [r for r in report["cases"] if r["id"] in plan_ids]
        self.assertTrue(
            all(r["selected_tool"] == "forge_full_package" for r in plan_results),
            "broken forge_plan description should flip plan prompts to forge_full_package",
        )

    def test_broken_tool_schema_fails_eval(self):
        # Drop the required "brief" arg from forge_plan's schema: the
        # fixture's args no longer satisfy the tool.
        cases = load_golden_cases()
        broken = copy.deepcopy(tools.TOOLS)
        del broken["forge_plan"]["input_schema"]["properties"]["brief"]
        broken["forge_plan"]["input_schema"]["required"] = []
        report = run_golden_eval(cases, broken)
        self.assertLess(report["score"], report["threshold"])
        plan_result = next(r for r in report["cases"] if r["id"] == "plan-tactical-shooter")
        self.assertFalse(plan_result["passed"])
        self.assertTrue(any("brief" in failure for failure in plan_result["failures"]))

    def test_wrong_shape_mock_plan_fails_eval(self):
        # Valid JSON, wrong shape: sprites as a string, not a list —
        # the L1 plan-shape assertion must catch it (Track 10).
        cases = load_golden_cases()
        mutated = copy.deepcopy(cases)
        plan_case = next(c for c in mutated if c["id"] == "plan-tactical-shooter")
        plan_case["mock_plan"]["sprites"] = "hero, enemy_grunt"
        report = run_golden_eval(mutated, tools.TOOLS)
        self.assertLess(report["score"], report["threshold"])
        result = next(r for r in report["cases"] if r["id"] == "plan-tactical-shooter")
        self.assertTrue(any("plan.sprites must be a list" in f for f in result["failures"]))

    def test_wrong_shape_mock_palette_fails_eval(self):
        # Valid JSON, wrong shape: an LLM-invented "#GGGGGG" is not a
        # hex color — the shared M27 validator must reject it.
        cases = load_golden_cases()
        mutated = copy.deepcopy(cases)
        plan_case = next(c for c in mutated if c["id"] == "plan-tactical-shooter")
        plan_case["mock_palette"]["primary"] = "#GGGGGG"
        report = run_golden_eval(mutated, tools.TOOLS)
        self.assertLess(report["score"], report["threshold"])
        result = next(r for r in report["cases"] if r["id"] == "plan-tactical-shooter")
        self.assertTrue(any("palette.primary" in f for f in result["failures"]))

    def test_wrong_shape_mock_cue_fails_eval(self):
        # Valid JSON, wrong shape: an invented role plus an
        # out-of-range peak — the _sanitize_cues bounds must catch it.
        cases = load_golden_cases()
        mutated = copy.deepcopy(cases)
        cue_case = next(c for c in mutated if c["id"] == "cue-sheet")
        cue_case["mock_cues"][0]["role"] = "laser"
        cue_case["mock_cues"][0]["target_peak_db"] = -99.0
        report = run_golden_eval(mutated, tools.TOOLS)
        self.assertLess(report["score"], report["threshold"])
        result = next(r for r in report["cases"] if r["id"] == "cue-sheet")
        self.assertTrue(any("cues[0].role" in f for f in result["failures"]))
        self.assertTrue(any("cues[0].target_peak_db" in f for f in result["failures"]))


if __name__ == "__main__":
    unittest.main()
