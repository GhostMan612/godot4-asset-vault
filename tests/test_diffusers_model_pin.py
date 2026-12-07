"""Tests for L2: pin the Diffusers model revision + record the weight digest.

- resolve_diffusers_model: default pin is a concrete commit SHA (not a
  floating branch/tag); LOCAL_DIFFUSERS_REVISION wins over the
  model@revision form, which wins over the default pin.
- generate_via_diffusers (mock torch/diffusers — neither is installed
  on this VM): every from_pretrained call passes revision=, and the
  meta carries model_revision + weight_digest.
- Weight digest: computed from the HF cache snapshot already on disk
  (never a download); deterministic, changes when a weight file
  changes, prefers the blob metadata etag when present, and reports
  "unavailable" when the pinned snapshot is not cached.
- image_forge.generate_image passes the triple through, and the
  sprite-sheet pack manifest records it as image_model.
"""

import contextlib
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import local_image_backend as lib  # noqa: E402
from studio_service import image_forge  # noqa: E402
from studio_service.foundry_config import FoundryConfig  # noqa: E402

PINNED = lib.DEFAULT_DIFFUSERS_REVISION
MODEL = lib.DEFAULT_DIFFUSERS_MODEL
REV = "a" * 40

PALETTE = {
    "primary": "#141824",
    "secondary": "#26324A",
    "accent": "#E6A23C",
    "highlight": "#4FD1C5",
}


@contextlib.contextmanager
def _clean_diffusers_env(**overrides):
    """Run with the Diffusers/HF env knobs removed, plus overrides."""
    keys = (
        "LOCAL_DIFFUSERS_MODEL",
        "LOCAL_DIFFUSERS_REVISION",
        "HF_HOME",
        "HF_HUB_CACHE",
    )
    saved = {key: os.environ.pop(key, None) for key in keys}
    os.environ.update(overrides)
    try:
        yield
    finally:
        for key in overrides:
            os.environ.pop(key, None)
        for key, val in saved.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


class _FakeImage:
    def save(self, path):
        from PIL import Image

        Image.new("RGB", (8, 8), (1, 2, 3)).save(path)


class _FakePipe:
    def to(self, device):
        return self

    def __call__(self, **kwargs):
        return types.SimpleNamespace(images=[_FakeImage()])


class _FakeAutoPipeline:
    calls: list = []

    @classmethod
    def from_pretrained(cls, model_id, **kwargs):
        cls.calls.append({"model_id": model_id, **kwargs})
        return _FakePipe()


def _fake_modules():
    fake_torch = types.ModuleType("torch")
    fake_torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    fake_torch.float16 = "float16"
    fake_torch.float32 = "float32"

    class _FakeGenerator:
        def __init__(self, device=None):
            pass

        def manual_seed(self, seed):
            return self

    fake_torch.Generator = _FakeGenerator
    fake_diffusers = types.ModuleType("diffusers")
    fake_diffusers.AutoPipelineForText2Image = _FakeAutoPipeline
    return {"torch": fake_torch, "diffusers": fake_diffusers}


class ResolveModelTests(unittest.TestCase):
    def test_default_pin_is_a_commit_sha(self):
        with _clean_diffusers_env():
            model_id, revision = lib.resolve_diffusers_model()
        self.assertEqual(model_id, MODEL)
        self.assertEqual(revision, PINNED)
        self.assertEqual(len(revision), 40)
        self.assertTrue(all(c in "0123456789abcdef" for c in revision))

    def test_env_revision_overrides_pin(self):
        with _clean_diffusers_env(LOCAL_DIFFUSERS_REVISION=REV):
            _, revision = lib.resolve_diffusers_model()
        self.assertEqual(revision, REV)

    def test_model_at_revision_form(self):
        with _clean_diffusers_env(LOCAL_DIFFUSERS_MODEL=f"org/other@{REV}"):
            model_id, revision = lib.resolve_diffusers_model()
        self.assertEqual(model_id, "org/other")
        self.assertEqual(revision, REV)

    def test_env_revision_wins_over_at_suffix(self):
        with _clean_diffusers_env(
            LOCAL_DIFFUSERS_MODEL=f"org/other@{REV}",
            LOCAL_DIFFUSERS_REVISION=PINNED,
        ):
            model_id, revision = lib.resolve_diffusers_model()
        self.assertEqual(model_id, "org/other")
        self.assertEqual(revision, PINNED)

    def test_parse_spec_variants(self):
        self.assertEqual(lib.parse_diffusers_model_spec("org/m"), ("org/m", None))
        self.assertEqual(lib.parse_diffusers_model_spec("org/m@"), ("org/m", None))
        self.assertEqual(
            lib.parse_diffusers_model_spec("  org/m @ abc  "), ("org/m", "abc")
        )
        self.assertEqual(lib.parse_diffusers_model_spec(""), ("", None))


class FromPretrainedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _FakeAutoPipeline.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, **kwargs):
        kwargs.setdefault("prompt", "a hero")
        kwargs.setdefault("negative_prompt", "blurry")
        kwargs.setdefault("output_path", self.root / "out.png")
        kwargs.setdefault("width", 64)
        kwargs.setdefault("height", 64)
        kwargs.setdefault("steps", 2)
        kwargs.setdefault("cfg", 6.5)
        kwargs.setdefault("seed", 7)
        kwargs.setdefault("model_id", MODEL)
        with mock.patch.dict(sys.modules, _fake_modules()):
            return lib.generate_via_diffusers(**kwargs)

    def test_pinned_revision_passed_on_every_call(self):
        # No HF cache anywhere: digest is honestly "unavailable".
        with _clean_diffusers_env(HF_HOME=str(self.root / "hf")):
            meta = self._call()
        self.assertEqual(len(_FakeAutoPipeline.calls), 1)
        call = _FakeAutoPipeline.calls[0]
        self.assertEqual(call["model_id"], MODEL)
        self.assertEqual(call["revision"], PINNED)
        self.assertEqual(meta["model_revision"], PINNED)
        self.assertEqual(meta["weight_digest"], lib.WEIGHT_DIGEST_UNAVAILABLE)
        self.assertTrue((self.root / "out.png").is_file())

    def test_explicit_revision_passed_through(self):
        with _clean_diffusers_env(HF_HOME=str(self.root / "hf")):
            meta = self._call(revision=REV)
        self.assertEqual(_FakeAutoPipeline.calls[0]["revision"], REV)
        self.assertEqual(meta["model_revision"], REV)


def _write_snapshot(root: Path, model_id: str, revision: str, files: dict) -> Path:
    """Build a fake HF cache snapshot; returns the snapshot dir."""
    cache_name = "models--" + model_id.replace("/", "--")
    snap = root / "hub" / cache_name / "snapshots" / revision
    for rel, content in files.items():
        path = snap / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return snap


def _expected_digest(files: dict) -> str:
    digest = hashlib.sha256()
    for rel in sorted(files):
        digest.update(f"{rel}\0{hashlib.sha256(files[rel]).hexdigest()}\n".encode("utf-8"))
    return f"sha256:{digest.hexdigest()}"


class WeightDigestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_digest_from_cached_snapshot(self):
        files = {
            "unet/diffusion_pytorch_model.safetensors": b"unet-bytes",
            "vae/diffusion_pytorch_model.fp16.safetensors": b"vae-bytes",
            "model_index.json": b'{"_class_name": "StableDiffusionXLPipeline"}',
        }
        snap = _write_snapshot(self.root, MODEL, PINNED, files)
        with _clean_diffusers_env(HF_HOME=str(self.root)):
            digest = lib.diffusers_weight_digest(MODEL, PINNED)
            # Deterministic across runs, and the snapshot dir resolves.
            self.assertEqual(lib.diffusers_snapshot_dir(MODEL, PINNED), snap)
        weight_files = {k: v for k, v in files.items() if not k.endswith(".json")}
        self.assertEqual(digest, _expected_digest(weight_files))

    def test_digest_changes_when_a_weight_changes(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"v1"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        with _clean_diffusers_env(HF_HOME=str(self.root)):
            before = lib.diffusers_weight_digest(MODEL, PINNED)
            snap = lib.diffusers_snapshot_dir(MODEL, PINNED)
            (snap / "unet/diffusion_pytorch_model.safetensors").write_bytes(b"v2")
            after = lib.diffusers_weight_digest(MODEL, PINNED)
        self.assertNotEqual(before, after)

    def test_digest_unavailable_without_cache(self):
        with _clean_diffusers_env(HF_HOME=str(self.root / "empty-hf")):
            self.assertEqual(
                lib.diffusers_weight_digest(MODEL, PINNED),
                lib.WEIGHT_DIGEST_UNAVAILABLE,
            )
            self.assertIsNone(lib.diffusers_snapshot_dir(MODEL, PINNED))

    def test_digest_prefers_blob_etag_over_reading_bytes(self):
        # Snapshot entry is a symlink into blobs/ with a .json sidecar
        # whose etag is the blob SHA-256: the digest trusts the etag and
        # never reads the (here deliberately different) blob bytes.
        blob_bytes = b"blob-content"
        blob_sha = hashlib.sha256(blob_bytes).hexdigest()
        claimed = hashlib.sha256(b"other-content").hexdigest()
        cache_name = "models--" + MODEL.replace("/", "--")
        blobs = self.root / "hub" / cache_name / "blobs"
        blobs.mkdir(parents=True)
        (blobs / blob_sha).write_bytes(blob_bytes)
        (blobs / (blob_sha + ".json")).write_text(
            json.dumps({"etag": claimed}), encoding="utf-8"
        )
        snap = self.root / "hub" / cache_name / "snapshots" / PINNED
        snap.mkdir(parents=True)
        (snap / "model.safetensors").symlink_to(
            Path("..") / ".." / "blobs" / blob_sha
        )
        with _clean_diffusers_env(HF_HOME=str(self.root)):
            self.assertEqual(
                lib.compute_weight_digest(snap),
                _expected_digest({"model.safetensors": b"other-content"}),
            )


class GenerateImagePassthroughTests(unittest.TestCase):
    def test_generate_image_carries_revision_and_digest(self):
        cfg = FoundryConfig()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "img.png"
            from PIL import Image

            def fake_diffusers(*args, **kwargs):
                Image.new("RGB", (64, 64), (1, 2, 3)).save(kwargs["output_path"])
                return {
                    "backend": "diffusers",
                    "model_id": MODEL,
                    "model_revision": PINNED,
                    "weight_digest": "sha256:deadbeef",
                    "seed": kwargs["seed"],
                }

            with mock.patch.object(
                lib, "generate_via_diffusers", fake_diffusers
            ):
                res = image_forge.generate_image(
                    "a hero", out, width=64, height=64, backend="diffusers", cfg=cfg
                )
            self.assertEqual(res["source"], "diffusers")
            self.assertEqual(res["model_id"], MODEL)
            self.assertEqual(res["model_revision"], PINNED)
            self.assertEqual(res["weight_digest"], "sha256:deadbeef")
            self.assertTrue(out.is_file())


class SpriteManifestTests(unittest.TestCase):
    def test_manifest_records_image_model_for_diffusers(self):
        # The P04 sandbox requires forge outputs to live under the vault
        # root, so the staging dir is created inside ROOT and removed by
        # the TemporaryDirectory cleanup (same pattern as
        # test_manifest_self_entry.py).
        with tempfile.TemporaryDirectory(prefix=".test-stage-", dir=ROOT) as tmp:
            root = Path(tmp)

            def fake_generate_image(*args, **kwargs):
                from PIL import Image

                Image.new(
                    "RGB", (kwargs["width"], kwargs["height"]), (9, 9, 9)
                ).save(kwargs["output_path"])
                return {
                    "status": "ok",
                    "source": "diffusers",
                    "model_id": MODEL,
                    "model_revision": PINNED,
                    "weight_digest": "sha256:deadbeef",
                    "seed": kwargs["seed"],
                    "sha256": "x",
                }

            with mock.patch.object(
                image_forge, "generate_image", fake_generate_image
            ):
                res = image_forge.forge_sprite_package(
                    "a hero",
                    output_root=root,
                    cols=2,
                    rows=1,
                    cell=64,
                    backend="diffusers",
                    seed=7,
                    palette=PALETTE,
                )
            manifest = json.loads(
                (Path(res["output_dir"]) / "pack_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                manifest["image_model"],
                {
                    "model_id": MODEL,
                    "model_revision": PINNED,
                    "weight_digest": "sha256:deadbeef",
                },
            )

    def test_manifest_omits_image_model_for_procedural(self):
        with tempfile.TemporaryDirectory(prefix=".test-stage-", dir=ROOT) as tmp:
            res = image_forge.forge_sprite_package(
                "a hero",
                output_root=Path(tmp),
                cols=2,
                rows=1,
                cell=64,
                backend="procedural",
                seed=7,
                palette=PALETTE,
            )
            manifest = json.loads(
                (Path(res["output_dir"]) / "pack_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertNotIn("image_model", manifest)


if __name__ == "__main__":
    unittest.main()
