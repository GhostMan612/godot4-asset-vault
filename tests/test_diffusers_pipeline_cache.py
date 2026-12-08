"""Tests for REA pass 2, Diffusers §2.4 P1/P2/P6/P11 (+ InvokeAI I3 dedup):
vault-native pipeline cache, explicit install, offload ladder, OOM
classification. torch/diffusers/huggingface_hub are mocked — none is
installed on this VM — following tests/test_diffusers_model_pin.py.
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

PINNED = lib.DEFAULT_DIFFUSERS_REVISION
MODEL = lib.DEFAULT_DIFFUSERS_MODEL
REV = "b" * 40


@contextlib.contextmanager
def _clean_diffusers_env(**overrides):
    keys = (
        "LOCAL_DIFFUSERS_MODEL",
        "LOCAL_DIFFUSERS_REVISION",
        "LOCAL_DIFFUSERS_OFFLOAD",
        "LOCAL_DIFFUSERS_CACHE_BYTES",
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
    """Records offload calls; raises OOM on __call__ while rung is 'none'."""

    instances: list = []

    def __init__(self):
        self.rung = "none"
        self.offload_calls: list[str] = []
        type(self).instances.append(self)

    def to(self, device):
        return self

    def enable_model_cpu_offload(self):
        self.rung = "model"
        self.offload_calls.append("model")

    def enable_sequential_cpu_offload(self):
        self.rung = "sequential"
        self.offload_calls.append("sequential")

    def __call__(self, **kwargs):
        if self.rung == "none" and getattr(self, "oom_on_none", False):
            raise OutOfMemoryError("CUDA out of memory")
        return types.SimpleNamespace(images=[_FakeImage()])


class OutOfMemoryError(RuntimeError):
    pass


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
    fake_torch.OutOfMemoryError = OutOfMemoryError

    class _FakeGenerator:
        def __init__(self, device=None):
            pass

        def manual_seed(self, seed):
            return self

    fake_torch.Generator = _FakeGenerator
    fake_diffusers = types.ModuleType("diffusers")
    fake_diffusers.AutoPipelineForText2Image = _FakeAutoPipeline
    return {"torch": fake_torch, "diffusers": fake_diffusers}


def _write_snapshot(root: Path, model_id: str, revision: str, files: dict) -> Path:
    cache_name = "models--" + model_id.replace("/", "--")
    snap = root / "hub" / cache_name / "snapshots" / revision
    for rel, content in files.items():
        path = snap / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return snap


class PipelineCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _FakeAutoPipeline.calls = []
        _FakePipe.instances = []
        lib.clear_pipeline_cache()

    def tearDown(self):
        lib.clear_pipeline_cache()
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
        with _clean_diffusers_env(HF_HOME=str(self.root / "hf")):
            with mock.patch.dict(sys.modules, _fake_modules()):
                return lib.generate_via_diffusers(**kwargs)

    def test_second_call_is_a_cache_hit(self):
        meta1 = self._call()
        meta2 = self._call()
        self.assertEqual(len(_FakeAutoPipeline.calls), 1)
        self.assertFalse(meta1["cache_hit"])
        self.assertTrue(meta2["cache_hit"])
        self.assertEqual(meta1["offload_rung"], "none")
        self.assertEqual(meta2["offload_rung"], "none")

    def test_key_includes_revision(self):
        self._call()
        self._call(revision=REV)
        self.assertEqual(len(_FakeAutoPipeline.calls), 2)
        self.assertEqual(_FakeAutoPipeline.calls[1]["revision"], REV)

    def test_key_includes_offload_rung(self):
        self._call()
        meta = self._call(offload_rung="model")
        self.assertEqual(len(_FakeAutoPipeline.calls), 2)
        self.assertFalse(meta["cache_hit"])
        self.assertEqual(meta["offload_rung"], "model")
        self.assertEqual(_FakePipe.instances[-1].offload_calls, ["model"])

    def test_from_pretrained_kwargs(self):
        self._call()
        call = _FakeAutoPipeline.calls[0]
        self.assertEqual(call["revision"], PINNED)
        self.assertTrue(call["use_safetensors"])
        self.assertEqual(call["dtype"], {"default": "float32"})
        self.assertNotIn("torch_dtype", call)
        # CPU path: no fp16 variant requested.
        self.assertNotIn("variant", call)

    def test_lru_eviction_under_byte_budget(self):
        files_a = {"unet/diffusion_pytorch_model.safetensors": b"a" * 60}
        files_b = {"unet/diffusion_pytorch_model.safetensors": b"b" * 60}
        _write_snapshot(self.root, MODEL, PINNED, files_a)
        _write_snapshot(self.root, MODEL, REV, files_b)
        with _clean_diffusers_env(
            HF_HOME=str(self.root), LOCAL_DIFFUSERS_CACHE_BYTES="100"
        ):
            with mock.patch.dict(sys.modules, _fake_modules()):
                kwargs = dict(
                    prompt="a hero", negative_prompt="blurry",
                    output_path=self.root / "out.png", width=64, height=64,
                    steps=2, cfg=6.5, seed=7, model_id=MODEL,
                )
                lib.generate_via_diffusers(**kwargs)
                lib.generate_via_diffusers(revision=REV, **kwargs)
        # 60 + 60 > 100: the first entry was evicted for the second.
        self.assertEqual(len(lib.pipeline_cache_info()["keys"]), 1)
        self.assertEqual(lib.pipeline_cache_info()["keys"][0][1], REV)
        # Reloading the evicted key is a miss again.
        self._call()
        self.assertEqual(len(_FakeAutoPipeline.calls), 3)

    def test_oom_on_generate_retries_at_next_rung(self):
        _FakePipe.oom_on_none = True
        try:
            meta = self._call()
        finally:
            _FakePipe.oom_on_none = False
        # First attempt (none) OOMed and was evicted; second (model) ran.
        self.assertEqual(meta["offload_rung"], "model")
        self.assertEqual(len(_FakeAutoPipeline.calls), 2)
        self.assertEqual(_FakePipe.instances[0].offload_calls, [])
        self.assertEqual(_FakePipe.instances[1].offload_calls, ["model"])
        # The failed rung was evicted: no "none" entry remains cached.
        keys = lib.pipeline_cache_info()["keys"]
        self.assertEqual([k[4] for k in keys], ["model"])

    def test_unknown_rung_rejected(self):
        with self.assertRaises(ValueError):
            self._call(offload_rung="turbo")


class ClassifyErrorTests(unittest.TestCase):
    def test_oom_by_class_name(self):
        self.assertEqual(lib.classify_diffusers_error(OutOfMemoryError("boom")), "oom")

    def test_oom_by_message(self):
        self.assertEqual(
            lib.classify_diffusers_error(RuntimeError("CUDA out of memory. Tried to allocate")),
            "oom",
        )

    def test_value_error_is_config(self):
        self.assertEqual(lib.classify_diffusers_error(ValueError("no variant files")), "config")

    def test_missing_file_is_install_incomplete(self):
        self.assertEqual(
            lib.classify_diffusers_error(FileNotFoundError("model.safetensors")), "install_incomplete"
        )
        self.assertEqual(
            lib.classify_diffusers_error(OSError("not found on hub")), "install_incomplete"
        )

    def test_other_errors_unknown(self):
        self.assertEqual(lib.classify_diffusers_error(RuntimeError("weird")), "unknown")


class InstallWrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        lib.clear_pipeline_cache()

    def tearDown(self):
        lib.clear_pipeline_cache()
        self.tmp.cleanup()

    def test_already_installed_skips_download(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"w"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        downloaded = []
        fake_hub = types.ModuleType("huggingface_hub")
        fake_hub.snapshot_download = lambda **kw: downloaded.append(kw) or "nope"
        with _clean_diffusers_env(HF_HOME=str(self.root)):
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = lib.install_diffusers_model(MODEL, PINNED)
        self.assertEqual(result["status"], "already_installed")
        self.assertEqual(downloaded, [])
        self.assertTrue(result["weight_digest"].startswith("sha256:"))

    def test_install_downloads_then_verifies_digest(self):
        snap = _write_snapshot(self.root, MODEL, PINNED, {"unet/diffusion_pytorch_model.safetensors": b"w2"})
        # Snapshot lives outside HF_HOME so the first probe misses.
        fake_hub = types.ModuleType("huggingface_hub")
        fake_hub.snapshot_download = lambda repo_id, revision: str(snap)
        with _clean_diffusers_env(HF_HOME=str(self.root / "empty-hf")):
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = lib.install_diffusers_model(MODEL, PINNED)
        self.assertEqual(result["status"], "installed")
        digest = hashlib.sha256()
        digest.update(b"unet/diffusion_pytorch_model.safetensors\0" + hashlib.sha256(b"w2").hexdigest().encode() + b"\n")
        self.assertEqual(result["weight_digest"], f"sha256:{digest.hexdigest()}")


if __name__ == "__main__":
    unittest.main()
