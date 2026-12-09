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
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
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
        calls = []
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap,
                calls,
                dry_run_files=[
                    _dry_run_file("unet/diffusion_pytorch_model.safetensors", 2, False, True)
                ],
            )
        )
        with _clean_diffusers_env(HF_HOME=str(self.root / "empty-hf")):
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = lib.install_diffusers_model(MODEL, PINNED)
        self.assertEqual(result["status"], "installed")
        digest = hashlib.sha256()
        digest.update(b"unet/diffusion_pytorch_model.safetensors\0" + hashlib.sha256(b"w2").hexdigest().encode() + b"\n")
        self.assertEqual(result["weight_digest"], f"sha256:{digest.hexdigest()}")
        # D4 fallback: no HfApi on the fake hub, so the resolved SHA
        # comes from the snapshot folder name (which is the commit SHA).
        self.assertEqual(result["resolved_revision"], PINNED)
        # D6: the pre-flight dry run ran and the gate passed.
        self.assertTrue(result["disk_space_gate"]["checked"])
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0]["dry_run"])


def _hub_module(**attrs):
    mod = types.ModuleType("huggingface_hub")
    for key, val in attrs.items():
        setattr(mod, key, val)
    return mod


def _dry_run_file(filename, file_size, is_cached, will_download, commit_hash=PINNED):
    return types.SimpleNamespace(
        filename=filename,
        file_size=file_size,
        local_path=f"/cache/{filename}",
        is_cached=is_cached,
        will_download=will_download,
        commit_hash=commit_hash,
    )


def _tree_file(path, sha256=None, size=1):
    lfs = types.SimpleNamespace(sha256=sha256) if sha256 else None
    return types.SimpleNamespace(path=path, size=size, blob_id="0" * 40, lfs=lfs, xet_hash=None)


def _download_fake(snap, calls, *, dry_run_files=None, progress=None):
    """Fake ``snapshot_download`` recording kwargs; honours dry_run and tqdm."""

    def snapshot_download(*args, **kwargs):
        calls.append(dict(kwargs))
        if kwargs.get("dry_run"):
            return list(dry_run_files or [])
        tqdm_class = kwargs.get("tqdm_class")
        if tqdm_class is not None and progress is not None:
            bar = tqdm_class(total=progress[0])
            bar.update(progress[1])
            bar.close()
        return str(snap)

    return snapshot_download


class HfHubHTTPError(OSError):
    """Test-local stand-in named exactly like the hub error (D8)."""


class GatedRepoError(OSError):
    """Test-local stand-in named exactly like the hub error (D8)."""


class IncompleteSnapshotError(Exception):
    """Test-local stand-in named exactly like the hub error (D8)."""


class _FakeHfApi:
    def __init__(self, sha):
        self.sha = sha

    def resolve_revision(self, repo_id, revision=None, **kwargs):
        return types.SimpleNamespace(resolved=self.sha)


class InstallDeltaTests(unittest.TestCase):
    """REA pass 3 §2.1 D1–D10 (+ D12) on the install wrapper."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        lib.clear_pipeline_cache()
        lib.reset_install_progress()

    def tearDown(self):
        lib.clear_pipeline_cache()
        lib.reset_install_progress()
        self.tmp.cleanup()

    def _install(self, fake_hub, **kwargs):
        kwargs.setdefault("model_id", MODEL)
        kwargs.setdefault("revision", PINNED)
        with _clean_diffusers_env(HF_HOME=str(self.root)):
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                return lib.install_diffusers_model(**kwargs)

    def test_d1_partial_snapshot_reports_incomplete_not_installed(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"w"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        tree = [
            _tree_file("unet/diffusion_pytorch_model.safetensors"),
            _tree_file("vae/diffusion_pytorch_model.safetensors"),
        ]
        fake_hub = _hub_module(get_cached_repo_tree=lambda model_id, revision=None, **kw: tree)
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["missing_files"], ["vae/diffusion_pytorch_model.safetensors"])
        self.assertEqual(result["completeness"], "complete")  # tree was consulted

    def test_d1_complete_snapshot_still_reports_installed(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"w"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        tree = [_tree_file("unet/diffusion_pytorch_model.safetensors")]
        fake_hub = _hub_module(get_cached_repo_tree=lambda model_id, revision=None, **kw: tree)
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "already_installed")
        self.assertEqual(result["completeness"], "complete")

    def test_d2_corrupt_weight_reports_corrupt(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"w"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        want = hashlib.sha256(b"correct-bytes").hexdigest()
        tree = [_tree_file("unet/diffusion_pytorch_model.safetensors", sha256=want)]
        fake_hub = _hub_module(get_cached_repo_tree=lambda model_id, revision=None, **kw: tree)
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "corrupt")
        self.assertEqual(result["mismatched_files"], ["unet/diffusion_pytorch_model.safetensors"])

    def test_d2_matching_hash_reports_installed_verified(self):
        files = {"unet/diffusion_pytorch_model.safetensors": b"w"}
        _write_snapshot(self.root, MODEL, PINNED, files)
        want = hashlib.sha256(b"w").hexdigest()
        tree = [_tree_file("unet/diffusion_pytorch_model.safetensors", sha256=want)]
        fake_hub = _hub_module(get_cached_repo_tree=lambda model_id, revision=None, **kw: tree)
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "already_installed")
        self.assertEqual(result["integrity"], "verified")

    def test_d3_cpu_and_cuda_patterns_and_d10_etag_timeout(self):
        # Snapshot lives outside HF_HOME so the first probe misses and
        # the download path runs.
        snap = _write_snapshot(
            self.root / "outside", MODEL, PINNED,
            {"unet/diffusion_pytorch_model.safetensors": b"w"},
        )
        calls = []
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap, calls, dry_run_files=[_dry_run_file("x.safetensors", 1, False, True)]
            )
        )
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "installed")
        download_call = calls[1]
        self.assertEqual(
            download_call["allow_patterns"], ["*.json", "*.txt", "*.model", "*.safetensors", "*.bin"]
        )
        self.assertEqual(download_call["ignore_patterns"], ["*.onnx", "*.pt", "*.msgpack", "*.md"])
        # D10: explicit etag timeout on every snapshot_download call.
        self.assertEqual(download_call["etag_timeout"], lib.HF_HUB_ETAG_TIMEOUT_S)
        self.assertEqual(calls[0]["etag_timeout"], lib.HF_HUB_ETAG_TIMEOUT_S)

        calls_cuda = []
        fake_hub_cuda = _hub_module(
            snapshot_download=_download_fake(
                snap, calls_cuda, dry_run_files=[_dry_run_file("x.safetensors", 1, False, True)]
            )
        )
        result_cuda = self._install(fake_hub_cuda, device="cuda")
        self.assertEqual(result_cuda["status"], "installed")
        self.assertEqual(
            calls_cuda[1]["allow_patterns"], ["*.json", "*.txt", "*.model", "*.fp16.safetensors"]
        )
        self.assertEqual(
            calls_cuda[1]["ignore_patterns"], ["*.onnx", "*.bin", "*.pt", "*.msgpack", "*.md"]
        )

    def test_d4_resolved_revision_from_hfapi(self):
        # Snapshot lives outside HF_HOME so the download path runs.
        snap = _write_snapshot(
            self.root / "outside", MODEL, PINNED,
            {"unet/diffusion_pytorch_model.safetensors": b"w"},
        )
        calls = []
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap, calls, dry_run_files=[_dry_run_file("x.safetensors", 1, False, True)]
            ),
            HfApi=lambda: _FakeHfApi("c" * 40),
        )
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "installed")
        self.assertEqual(result["resolved_revision"], "c" * 40)

    def test_d5_dry_run_reports_files_and_bytes_without_downloading(self):
        calls = []
        snap = self.root / "elsewhere"
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap,
                calls,
                dry_run_files=[
                    _dry_run_file("unet/diffusion_pytorch_model.safetensors", 100, False, True),
                    _dry_run_file("config.json", 50, True, False),
                ],
            )
        )
        result = self._install(fake_hub, dry_run=True)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["bytes_to_fetch"], 100)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(result["will_download_count"], 1)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["dry_run"])

    def test_d6_insufficient_disk_space_fails_fast(self):
        calls = []
        snap = self.root / "elsewhere"
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap,
                calls,
                dry_run_files=[
                    _dry_run_file("unet/diffusion_pytorch_model.safetensors", 10**15, False, True)
                ],
            )
        )
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "insufficient_disk_space")
        self.assertEqual(result["bytes_to_fetch"], 10**15)
        self.assertEqual(result["required_free_bytes"], 2 * 10**15)
        # Only the pre-flight dry run ran; no real download started.
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["dry_run"])

    def test_d7_progress_recorded_via_tqdm_class(self):
        # Snapshot lives outside HF_HOME so the download path runs.
        snap = _write_snapshot(
            self.root / "outside", MODEL, PINNED,
            {"unet/diffusion_pytorch_model.safetensors": b"w"},
        )
        calls = []
        fake_hub = _hub_module(
            snapshot_download=_download_fake(
                snap,
                calls,
                dry_run_files=[_dry_run_file("x.safetensors", 1, False, True)],
                progress=(1000, 400),
            )
        )
        result = self._install(fake_hub)
        self.assertEqual(result["status"], "installed")
        progress = lib.install_progress()
        self.assertEqual(progress["bytes_done"], 400)
        self.assertEqual(progress["bytes_total"], 1000)
        self.assertFalse(progress["complete"])
        self.assertEqual(result["install_progress"], progress)

    def test_d8_hub_http_errors_classify_remote_not_install_incomplete(self):
        self.assertEqual(
            lib.classify_diffusers_error(HfHubHTTPError("401 Client Error")),
            "remote",
        )
        self.assertEqual(
            lib.classify_diffusers_error(GatedRepoError("gated repo")),
            "remote",
        )
        self.assertEqual(
            lib.classify_diffusers_error(RuntimeError("repo is gated")),
            "remote",
        )
        # Plain OSError is still a missing-install signal.
        self.assertEqual(
            lib.classify_diffusers_error(OSError("not found on hub")),
            "install_incomplete",
        )

    def test_d8_offline_branch_reports_offline_incomplete(self):
        # Snapshot with no weight files: the probe cannot claim
        # "installed", so the offline branch is reached.
        _write_snapshot(self.root, MODEL, PINNED, {"config.json": b"{}"})
        tree = [_tree_file("unet/diffusion_pytorch_model.safetensors")]
        calls = []

        def _offline_download(*args, **kwargs):
            calls.append(dict(kwargs))
            raise IncompleteSnapshotError("cached snapshot is incomplete")

        fake_hub = _hub_module(
            snapshot_download=_offline_download,
            get_cached_repo_tree=lambda model_id, revision=None, **kw: tree,
        )
        with _clean_diffusers_env(HF_HOME=str(self.root), HF_HUB_OFFLINE="1"):
            with mock.patch.dict(sys.modules, {"huggingface_hub": fake_hub}):
                result = lib.install_diffusers_model(MODEL, PINNED)
        self.assertEqual(result["status"], "offline_incomplete")
        self.assertTrue(calls[0]["local_files_only"])
        self.assertEqual(result["missing_files"], ["unet/diffusion_pytorch_model.safetensors"])

    def test_d9_docstring_corrects_the_resume_claim(self):
        doc = lib.install_diffusers_model.__doc__
        self.assertNotIn("come free", doc)
        self.assertIn("Cross-run HTTP byte", doc)
        self.assertIn("does NOT exist in v2.6.0", doc)
        self.assertIn("file-granularity", doc)

    def test_d12_hub_version_recorded(self):
        self.assertEqual(lib.HF_HUB_VERSION_VERIFIED, "2.6.0")
        self.assertIn("2.6.0", lib.install_diffusers_model.__doc__)


if __name__ == "__main__":
    unittest.main()
