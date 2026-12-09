"""Tests for REA pass 2, Diffusers §2.4 P8: SDXLCFGCutoffCallback.

Source: huggingface/diffusers v0.43.0, Apache-2.0, adapted as a plain
callback_on_step_end callable (the PipelineCallback/ConfigMixin base
was not lifted). torch/diffusers are mocked — neither is installed here.
"""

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
from diffusers_callbacks import SDXLCFGCutoffCallback  # noqa: E402

MODEL = lib.DEFAULT_DIFFUSERS_MODEL
PINNED = lib.DEFAULT_DIFFUSERS_REVISION


class _FakePipe:
    """Records pipeline calls; exposes the fields the callback touches."""

    def __init__(self):
        self.num_timesteps = 10
        self._guidance_scale = 7.5
        self.calls: list = []

    def to(self, device):
        return self

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        from PIL import Image

        class _Img:
            def save(self, path):
                Image.new("RGB", (8, 8), (1, 2, 3)).save(path)

        return types.SimpleNamespace(images=[_Img()])


class _FakeAutoPipeline:
    calls: list = []
    pipe: _FakePipe | None = None

    @classmethod
    def from_pretrained(cls, model_id, **kwargs):
        cls.calls.append({"model_id": model_id, **kwargs})
        cls.pipe = _FakePipe()
        return cls.pipe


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


def _kwargs(num_cond=2):
    return {
        "prompt_embeds": [f"uncond{i}" for i in range(num_cond)] + ["cond"],
        "add_text_embeds": [f"uncond{i}" for i in range(num_cond)] + ["cond"],
        "add_time_ids": [f"uncond{i}" for i in range(num_cond)] + ["cond"],
    }


class CallbackTests(unittest.TestCase):
    def test_noop_before_cutoff(self):
        pipe = _FakePipe()
        cb = SDXLCFGCutoffCallback(cutoff_step_ratio=None, cutoff_step_index=5)
        kwargs = _kwargs()
        out = cb(pipe, 4, 999, kwargs)
        self.assertEqual(pipe._guidance_scale, 7.5)
        self.assertEqual(out["prompt_embeds"], kwargs["prompt_embeds"])

    def test_cutoff_sets_guidance_zero_and_slices_embeds(self):
        pipe = _FakePipe()
        cb = SDXLCFGCutoffCallback(cutoff_step_ratio=None, cutoff_step_index=5)
        out = cb(pipe, 5, 999, _kwargs())
        self.assertEqual(pipe._guidance_scale, 0.0)
        self.assertEqual(out["prompt_embeds"], ["cond"])
        self.assertEqual(out["add_text_embeds"], ["cond"])
        self.assertEqual(out["add_time_ids"], ["cond"])

    def test_cutoff_ratio_form(self):
        pipe = _FakePipe()  # num_timesteps 10, ratio 0.5 -> step 5
        cb = SDXLCFGCutoffCallback(cutoff_step_ratio=0.5)
        out = cb(pipe, 5, 999, _kwargs())
        self.assertEqual(pipe._guidance_scale, 0.0)
        self.assertEqual(out["prompt_embeds"], ["cond"])

    def test_stays_off_after_cutoff(self):
        pipe = _FakePipe()
        cb = SDXLCFGCutoffCallback(cutoff_step_ratio=None, cutoff_step_index=5)
        cb(pipe, 5, 999, _kwargs())
        self.assertEqual(pipe._guidance_scale, 0.0)
        # Later steps do not re-slice (step != cutoff).
        kwargs = _kwargs()
        out = cb(pipe, 6, 999, kwargs)
        self.assertEqual(out["prompt_embeds"], kwargs["prompt_embeds"])

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            SDXLCFGCutoffCallback(cutoff_step_ratio=0.5, cutoff_step_index=5)
        with self.assertRaises(ValueError):
            SDXLCFGCutoffCallback(cutoff_step_ratio=None, cutoff_step_index=None)
        with self.assertRaises(ValueError):
            SDXLCFGCutoffCallback(cutoff_step_ratio=1.5)
        with self.assertRaises(ValueError):
            SDXLCFGCutoffCallback(cutoff_step_ratio="half")


class WiringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _FakeAutoPipeline.calls = []
        _FakeAutoPipeline.pipe = None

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

    def test_no_callback_by_default(self):
        meta = self._call()
        self.assertNotIn("callback_on_step_end", _FakeAutoPipeline.pipe.calls[0])
        self.assertIsNone(meta["cfg_cutoff_step"])

    def test_callback_wired_when_step_given(self):
        meta = self._call(cfg_cutoff_step=5)
        cb = _FakeAutoPipeline.pipe.calls[0].get("callback_on_step_end")
        self.assertIsInstance(cb, SDXLCFGCutoffCallback)
        self.assertEqual(cb.cutoff_step_index, 5)
        self.assertEqual(meta["cfg_cutoff_step"], 5)


if __name__ == "__main__":
    unittest.main()
