#!/usr/bin/env python3
"""Secret / API-key leak scanner for godot4-asset-vault (G5).

Stdlib-only, no new dependency: scans tracked files (``git ls-files``) for
known secret shapes and fails (exit 1) on the first finding. The vault's
REST API key is env-only and no secret has ever been found in the tree
(audit Track 11 G5); this script is the gate that keeps it that way.

Usage:
    python3 tools/leak_scan.py              # scan all tracked files
    python3 tools/leak_scan.py path ...     # scan explicit paths
    python3 tools/leak_scan.py --staged     # scan staged files only
                                             # (what the pre-commit hook runs)

Exit codes: 0 = clean, 1 = one or more findings, 2 = usage error.

Design notes (false-positive control — the vault has placeholder keys,
test fixtures, and example tokens in docs/tests):

- Patterns match full token shapes (e.g. a GitHub PAT prefix plus 36+
  alphanumerics), never a bare prefix, so ``ghp_`` in prose does not trip.
- A finding is suppressed when its line carries a placeholder marker
  (``example``, ``placeholder``, ``changeme``, ``xxx``, ``dummy`` ...):
  documented example tokens stay committable, real tokens do not.
  The generic ``api_key = "..."`` pattern additionally requires a digit
  or capital in the value, so lowercase hyphenated fixture labels
  (``"super-secret-value"`` in test_rest_auth_bind.py) do not trip it.
- Binary files (NUL byte in the first 8 KiB) are skipped, so PNG/WAV
  asset bytes can never false-positive on a coincidental byte run.
- Findings print only the first four characters of the matched token
  plus the pattern name and location — the secret itself never lands
  in a log.
"""

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (name, regex) — order is the reporting order, not a priority order.
# Token shapes are written as regexes, never as literal example tokens,
# so this file itself scans clean.
PATTERNS = [
    ("github-pat", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github-fine-grained-pat", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("openai-key", re.compile(r"sk-(?:proj-|live-)?[A-Za-z0-9]{20,}")),
    ("stripe-key", re.compile(r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}")),
    (
        "secret-assignment",
        re.compile(
            r"(?i)(?:password|passwd|api[_-]?key|secret|access[_-]?token)"
            r"\s*[:=]\s*[\"']([^\"'\s]{16,})[\"']"
        ),
    ),
]

# Lower-case substrings that mark a line as a documented placeholder /
# example rather than a live secret. Deliberately line-scoped: a real
# token on its own line is never rescued by a marker elsewhere.
PLACEHOLDER_MARKERS = (
    "example",
    "placeholder",
    "changeme",
    "change_me",
    "replace_me",
    "replace-me",
    "your_",
    "your-",
    "xxx",
    "dummy",
    "fake",
    "sample",
    "mock",
    "redacted",
    "test-key",
    "test_key",
    "<",  # e.g. <paste-your-key-here>
)

_BINARY_PROBE_BYTES = 8192


@dataclass(frozen=True)
class Finding:
    """One matched secret shape: where it is and which pattern fired."""

    path: Path
    line_no: int
    pattern: str
    preview: str  # first 4 chars of the match + "..." — never the secret


def _is_placeholder(line: str) -> bool:
    lowered = line.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def scan_text(text: str, path: Path) -> list[Finding]:
    """Scan one text blob; return the findings in line order."""
    findings: list[Finding] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if _is_placeholder(line):
            continue
        for name, pattern in PATTERNS:
            match = pattern.search(line)
            if match:
                if name == "secret-assignment" and not re.search(
                    r"[0-9A-Z]", match.group(1)
                ):
                    # All-lowercase hyphenated phrase ("super-secret-value"):
                    # a test-fixture label, not a secret. Real keys mix in
                    # digits or capitals; the token-shape patterns above
                    # cover the formats this guard would ever miss.
                    continue
                findings.append(
                    Finding(path, line_no, name, match.group(0)[:4] + "...")
                )
                break  # one finding per line: the first pattern that fires
    return findings


def scan_file(path: Path) -> list[Finding]:
    """Scan one file; binary files are skipped silently (no findings)."""
    try:
        raw = path.read_bytes()
    except OSError:
        return []
    if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
        return []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    return scan_text(text, path)


def _git_ls_files(root: Path, staged: bool) -> list[Path]:
    """Tracked files (or staged files) from git; [] when git cannot answer."""
    args = ["git", "-C", str(root), "ls-files"] if not staged else [
        "git",
        "-C",
        str(root),
        "diff",
        "--cached",
        "--name-only",
        "--diff-filter=ACMR",
    ]
    try:
        out = subprocess.run(
            args, capture_output=True, text=True, check=True, timeout=60
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return []
    return [root / line for line in out.stdout.splitlines() if line.strip()]


def collect_files(root: Path, staged: bool = False) -> list[Path]:
    """Files to scan: git's answer, else a tree walk excluding .git."""
    files = _git_ls_files(root, staged)
    if files:
        return [p for p in files if p.is_file()]
    walked = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.parts:
            walked.append(path)
    return walked


def run_scan(paths: list[Path]) -> list[Finding]:
    """Scan every given path (files only); findings in path order."""
    findings: list[Finding] = []
    for path in paths:
        if path.is_file():
            findings.extend(scan_file(path))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan for leaked secrets / API keys (G5 gate)."
    )
    parser.add_argument("paths", nargs="*", help="files or dirs to scan")
    parser.add_argument(
        "--staged", action="store_true", help="scan staged files only"
    )
    parser.add_argument(
        "--root", default=str(ROOT), help="repo root (default: %(default)s)"
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    if args.paths and args.staged:
        parser.error("--staged cannot be combined with explicit paths")
    if args.staged:
        targets = collect_files(root, staged=True)
    elif args.paths:
        targets = []
        for given in args.paths:
            path = Path(given)
            if not path.is_absolute():
                path = root / path
            if path.is_dir():
                targets.extend(sorted(p for p in path.rglob("*") if p.is_file()))
            else:
                targets.append(path)
    else:
        targets = collect_files(root)

    findings = run_scan(targets)
    for finding in findings:
        print(f"{finding.path}:{finding.line_no}: {finding.pattern} ({finding.preview})")
    if findings:
        print(f"leak_scan: FAILED — {len(findings)} finding(s)")
        return 1
    print("leak_scan: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
