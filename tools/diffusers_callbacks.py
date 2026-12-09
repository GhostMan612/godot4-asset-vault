# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# ---------------------------------------------------------------------------
# SDXL CFG-cutoff callback — adapted from huggingface/diffusers
# (src/diffusers/callbacks.py, SDXLCFGCutoffCallback), Apache-2.0,
# v0.43.0, tag commit 423ab90580b2847998591669b8326f47b6d14d8b.
# See THIRD_PARTY_LICENSES.md. REA pass 2, Diffusers §2.4 P8.
#
# MODIFIED from upstream (2026-12-07): the upstream class subclasses
# diffusers' PipelineCallback (a ConfigMixin with register_to_config) —
# that base drags in the whole diffusers configuration machinery for a
# 25-line function, so it was NOT lifted. This version is a plain
# ``callback_on_step_end`` callable with the same constructor validation
# and the same cutoff behaviour (slice the conditional embeds to [-1:]
# and set ``pipeline._guidance_scale = 0.0`` at the cutoff step). It is
# passed to the pipeline as the ``callback_on_step_end`` kwarg, which
# Diffusers invokes per denoise step and whose returned tensors replace
# the loop's latents/embeds. No NOTICE file exists for diffusers
# (verified 404 on NOTICE / NOTICE.md), so Apache-2.0 §4(d) imposes
# nothing extra.
# ---------------------------------------------------------------------------

from __future__ import annotations

from typing import Any


class SDXLCFGCutoffCallback:
    """Disable CFG after a cutoff step on SDXL pipelines.

    After ``cutoff_step_ratio`` of the run (or at ``cutoff_step_index``),
    this callback sets ``pipeline._guidance_scale = 0.0`` — the standard
    CFG-cutoff quality lever — and drops the unconditional embeddings,
    keeping only the conditional (``[-1:]``) rows. Exactly one of
    ``cutoff_step_ratio`` / ``cutoff_step_index`` must be given.
    """

    tensor_inputs = [
        "prompt_embeds",
        "add_text_embeds",
        "add_time_ids",
    ]

    def __init__(self, cutoff_step_ratio=1.0, cutoff_step_index=None):
        if (cutoff_step_ratio is None and cutoff_step_index is None) or (
            cutoff_step_ratio is not None and cutoff_step_index is not None
        ):
            raise ValueError("Either cutoff_step_ratio or cutoff_step_index should be provided, not both or none.")

        if cutoff_step_ratio is not None and (
            not isinstance(cutoff_step_ratio, float) or not (0.0 <= cutoff_step_ratio <= 1.0)
        ):
            raise ValueError("cutoff_step_ratio must be a float between 0.0 and 1.0.")

        self.cutoff_step_ratio = cutoff_step_ratio
        self.cutoff_step_index = cutoff_step_index

    def __call__(self, pipeline, step_index, timestep, callback_kwargs) -> dict[str, Any]:
        cutoff_step = (
            self.cutoff_step_index
            if self.cutoff_step_index is not None
            else int(pipeline.num_timesteps * self.cutoff_step_ratio)
        )

        if step_index == cutoff_step:
            prompt_embeds = callback_kwargs[self.tensor_inputs[0]]
            prompt_embeds = prompt_embeds[-1:]  # "-1" denotes the embeddings for conditional text tokens.

            add_text_embeds = callback_kwargs[self.tensor_inputs[1]]
            add_text_embeds = add_text_embeds[-1:]  # "-1" denotes the embeddings for conditional pooled text tokens

            add_time_ids = callback_kwargs[self.tensor_inputs[2]]
            add_time_ids = add_time_ids[-1:]  # "-1" denotes the embeddings for conditional added time vector

            pipeline._guidance_scale = 0.0

            callback_kwargs[self.tensor_inputs[0]] = prompt_embeds
            callback_kwargs[self.tensor_inputs[1]] = add_text_embeds
            callback_kwargs[self.tensor_inputs[2]] = add_time_ids

        return callback_kwargs
