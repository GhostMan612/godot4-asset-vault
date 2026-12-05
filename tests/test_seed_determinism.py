"""P03 seed determinism: same brief, two processes -> same seed.

The seed is derived from the brief (SHA-256) when the caller passes none,
so two independent processes must agree exactly. The procedural renderer
is used — no ComfyUI/Diffusers/Ollama, no network. Skipped if Pillow or
NumPy (the procedural renderer's deps) are unavailable.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_DRIVER = (
    "import json, sys; sys.path.insert(0, {root!r}); "
    "from pathlib import Path; "
    "from studio_service.image_forge import generate_image; "
    "meta = generate_image(prompt={prompt!r}, output_path=Path({out!r}), "
    "width=512, height=512, backend='procedural', seed=None); "
    "print(json.dumps({{'seed': meta['seed'], 'sha256': meta['sha256']}}))"
)


def _run_one(prompt: str, out_dir: Path) -> dict:
    out_path = out_dir / "sheet.png"
    code = _DRIVER.format(root=str(ROOT), prompt=prompt, out=str(out_path))
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=180,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise AssertionError(f"generate_image subprocess failed:\n{proc.stdout}\n{proc.stderr}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


class TestSeedDeterminism(unittest.TestCase):
    @unittest.skipUnless(
        importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("numpy") is not None,
        "procedural renderer needs Pillow + NumPy",
    )
    def test_same_brief_two_processes_same_seed(self):
        prompt = "deterministic test knight, blue tabard"
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            first = _run_one(prompt, Path(tmp1))
            second = _run_one(prompt, Path(tmp2))
        self.assertEqual(first["seed"], second["seed"])
        # Same seed + same prompt -> byte-identical procedural pixels.
        self.assertEqual(first["sha256"], second["sha256"])

    @unittest.skipUnless(
        importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("numpy") is not None,
        "procedural renderer needs Pillow + NumPy",
    )
    def test_different_brief_different_seed(self):
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            first = _run_one("deterministic test knight, blue tabard", Path(tmp1))
            second = _run_one("deterministic test knight, red tabard", Path(tmp2))
        self.assertNotEqual(first["seed"], second["seed"])


if __name__ == "__main__":
    unittest.main()
