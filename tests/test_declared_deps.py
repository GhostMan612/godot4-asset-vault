"""Tests for P37 (M32, m23): dependencies are declared, and optional
deps stay guarded.

- Every third-party module imported at top level anywhere under tools/,
  studio_service/ or tests/ is declared in requirements.txt (and
  pyproject.toml) — a fresh venv + `pip install -r requirements.txt`
  can import the whole tree.
- Optional deps (cairosvg, diffusers, torch) never appear as a
  top-level import: they are lazy (function body) or try/except-guarded,
  so importing the forge never crashes for want of an optional dep.
- The audit's m23 list was partly stale (verified 5 Dec 2026): `sys`
  in audio_studio_tools IS used, `dataclass` in foundry_config IS used,
  and the `Optional`/`Field`/`Any`/`shutil` imports it named do not
  exist. The real unused imports ruff found (forge_pipeline FORGE_DIR,
  `io` in two tests, an f-string without placeholders) were removed.
"""

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Import name -> distribution name in requirements.txt.
THIRD_PARTY = {"numpy": "numpy", "PIL": "Pillow", "yt_dlp": "yt-dlp"}
# Optional deps: allowed only lazily / behind a guard, never top-level.
OPTIONAL = {"cairosvg", "diffusers", "torch"}


def _top_level_imports(path: Path) -> list[tuple[str, int]]:
    tree = ast.parse(path.read_text())
    found = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module.split(".")[0], node.lineno))
    return found


def _all_imports(path: Path) -> list[tuple[str, int, bool]]:
    """(top module, lineno, is_top_level) for every import in the file."""
    tree = ast.parse(path.read_text())
    found = []
    for node in ast.walk(tree):
        top_level = node in tree.body
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name.split(".")[0], node.lineno, top_level))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module.split(".")[0], node.lineno, top_level))
    return found


def _declared() -> set[str]:
    reqs = (ROOT / "requirements.txt").read_text()
    declared = set()
    for line in reqs.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        declared.add(re.split(r"[=<>!~\s\[]", line, maxsplit=1)[0].strip().lower())
    return declared


class TestDeclaredDeps(unittest.TestCase):
    def test_requirements_pins_runtime_deps(self):
        declared = _declared()
        self.assertIn("numpy", declared)
        self.assertIn("pillow", declared)
        text = (ROOT / "requirements.txt").read_text()
        self.assertRegex(text, r"(?m)^numpy==\S+$")
        self.assertRegex(text, r"(?m)^Pillow==\S+$")

    def test_pyproject_matches_requirements(self):
        pyproject = (ROOT / "pyproject.toml").read_text()
        for line in (ROOT / "requirements.txt").read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                self.assertIn(f'"{line}"', pyproject, line)

    def test_every_top_level_third_party_import_is_declared(self):
        declared = _declared()
        stdlib = sys.stdlib_module_names
        local_modules = {"studio_service", "tools"}
        local_modules.update(p.stem for p in (ROOT / "tools").glob("*.py"))
        local_modules.update(p.stem for p in ROOT.glob("*.py"))
        for directory in ("tools", "studio_service", "tests"):
            for path in sorted((ROOT / directory).rglob("*.py")):
                for mod, lineno in _top_level_imports(path):
                    if mod in stdlib or mod in local_modules:
                        continue
                    if mod in OPTIONAL:
                        self.fail(
                            f"{path}:{lineno}: optional dep {mod!r} imported "
                            "at top level — it must stay lazy/guarded"
                        )
                    self.assertIn(
                        THIRD_PARTY.get(mod, mod).lower(),
                        declared,
                        f"{path}:{lineno}: top-level import {mod!r} "
                        "is not declared in requirements.txt",
                    )

    def test_optional_deps_never_top_level(self):
        for directory in ("tools", "studio_service"):
            for path in sorted((ROOT / directory).rglob("*.py")):
                for mod, lineno, top_level in _all_imports(path):
                    if mod in OPTIONAL:
                        self.assertFalse(
                            top_level,
                            f"{path}:{lineno}: optional dep {mod!r} "
                            "imported at top level",
                        )


if __name__ == "__main__":
    unittest.main()
