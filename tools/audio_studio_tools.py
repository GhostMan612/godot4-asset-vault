# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Framework-agnostic tool surface for the AI-assisted audio studio.

Each tool is a plain callable with a JSON Schema. A custom MCP server can
expose TOOLS directly; the CLI here is for local verification. Deterministic
tools work offline; generative tools degrade gracefully when their backend
is unavailable.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import traceback
import urllib.error
import urllib.request
import warnings
import wave
from pathlib import Path
from typing import Callable

import numpy as np

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))

from studio_service.path_sandbox import resolve_default_output_dir, resolve_vault_root

ROOT = resolve_vault_root(_CODE_ROOT)


def _ollama_base_url() -> str:
    """Local LLM endpoint. Foundry config is canonical; never hardcode 11434."""
    if str(_CODE_ROOT) not in sys.path:
        sys.path.insert(0, str(_CODE_ROOT))
    try:
        from studio_service.foundry_config import FoundryConfig

        value = os.environ.get("LOCAL_LLM_URL") or FoundryConfig().ollama_url
    except Exception:
        value = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:11450")
    value = str(value).strip()
    if "://" not in value:
        value = "http://" + value
    return value.rstrip("/")


OLLAMA_HOST = _ollama_base_url()

# Path sandbox + clamps (M45/M36): every MCP write path goes through these.
# ROOT is on sys.path by the time _ollama_base_url() returns, so this import
# works the same way the lazy studio_service.foundry_config import below does.
from studio_service.image_utils import db_to_linear, linear_to_db, write_wav_mono
from studio_service.llm_json_schemas import CUE_SHEET_SCHEMA
from studio_service.loudness import integrated_loudness
from studio_service.path_sandbox import (
    MAX_INPUT_WAV_BYTES,  # noqa: F401  (re-exported: the R19 ingest cap)
    MAX_INPUT_WAV_SECONDS,  # noqa: F401  (re-exported: the R19 ingest cap)
    atomic_write_text,
    check_wav_input_duration,
    check_wav_input_size,
    clamp_dimension,
    clamp_sfx_duration,
    sandboxed_path,
    sandboxed_read_path,
)


# ---------------------------------------------------------------------------
# Helpers

def _read_wav(path: Path) -> tuple[np.ndarray, int, int]:
    # R19 (m16): refuse over-cap input BEFORE any NumPy allocation.
    # The size check runs on the bare path (before wave.open); the
    # duration check runs on the header's frames/rate (before
    # readframes), so a forged header claiming hours of audio is
    # refused without allocating for it.
    check_wav_input_size(path)
    with wave.open(str(path), "rb") as wf:
        if wf.getsampwidth() != 2:
            raise ValueError("Only 16-bit PCM WAV is supported")
        rate, channels = wf.getframerate(), wf.getnchannels()
        check_wav_input_duration(wf.getnframes(), rate, path)
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    return (data.reshape(-1, channels) if channels > 1 else data), rate, channels


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _unlink_quietly(path: Path) -> None:
    """Best-effort temp-file cleanup; never masks the real outcome."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _sanitize_cues(raw_cues: object, source_dir: Path) -> tuple[list[dict], list[dict]]:
    """Sanitize LLM-proposed cues against the WAVs actually on disk.

    Returns ``(cues, dropped)``: cues whose ``source`` names a real file,
    and the dropped entries (``{"id", "source"}``) for the caller to
    report. M42: an unknown source is DROPPED with a warning, never
    remapped by index — the old ``sources[idx % len(sources)]`` quietly
    rewired an LLM-invented filename to whatever file sat at that index,
    so a cue sheet could point at the wrong sound with no warning.
    """
    allowed_roles = {"sfx", "ui", "vox", "bgm", "ambience"}
    allowed_buses = {"SFX", "VOX", "Music", "Ambience"}
    bus_aliases = {"UI": "SFX", "MUSIC": "Music", "SFX": "SFX", "VOX": "VOX", "AMBIENCE": "Ambience"}
    sources = sorted(p.name for p in source_dir.glob("*.wav"))
    result: list[dict] = []
    dropped: list[dict] = []
    if not isinstance(raw_cues, list):
        return result, dropped
    for idx, item in enumerate(raw_cues):
        if not isinstance(item, dict):
            continue
        source = str(item.get("source", ""))
        cue_id = str(item.get("id", "")).strip() or f"cue_{idx + 1}"
        cue_id = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in cue_id.lower())
        if source not in sources:
            dropped.append({"id": cue_id, "source": source})
            warnings.warn(
                f"dropping cue {cue_id!r}: unknown source {source!r} "
                f"(not in {source_dir}); cue not remapped to another file",
                UserWarning,
                stacklevel=2,
            )
            continue
        role = str(item.get("role", "sfx")).lower()
        if role not in allowed_roles:
            role = "ui" if source.startswith("ui_") else "sfx"
        bus = str(item.get("bus", "SFX")).upper()
        bus = bus_aliases.get(bus, str(item.get("bus", "SFX")))
        if bus not in allowed_buses:
            bus = "SFX"
        try:
            peak = float(item.get("target_peak_db", -1.5))
        except (TypeError, ValueError):
            peak = -1.5
        peak = max(-12.0, min(-1.0, peak))
        try:
            fade = int(item.get("fade_ms", 2))
        except (TypeError, ValueError):
            fade = 2
        fade = max(0, min(20, fade))
        result.append(
            {
                "id": cue_id,
                "source": source,
                "role": role,
                "bus": bus,
                "target_peak_db": peak,
                "fade_ms": fade,
                "loop": bool(item.get("loop", False)),
            }
        )
    return result, dropped


def _cue_brief(brief: str) -> str:
    """Truncate the cue prompt's brief to the LLM prompt budget (M29).
    Uses the shared helper when importable; same 8000-char default."""
    try:
        from studio_service.android_apk_bundle import _truncate_brief
        from studio_service.foundry_config import FoundryConfig

        return _truncate_brief(brief, FoundryConfig())
    except Exception:
        return brief[:8000]


def _ollama_generate(model: str, prompt: str, json_schema: dict | None = None) -> str | None:
    """Ollama /api/generate call with structured JSON + runtime options
    (M28/M29): same seed/num_ctx/num_predict/temperature/top_p as the
    chat path, from the default config. L1: when ``json_schema`` is
    supplied, the full schema object is passed as Ollama ``format``
    (Ollama accepts a schema object there, not just ``"json"``), so
    the schema is enforced at the sampler; without one, the legacy
    ``"json"`` format is kept. The M28 strict parse + ``_sanitize_cues``
    stay as the second gate."""
    try:
        from studio_service.foundry_config import FoundryConfig

        cfg = FoundryConfig()
    except Exception:
        cfg = None
    options = (
        {
            "seed": cfg.ollama_seed,
            "num_ctx": cfg.ollama_num_ctx,
            "num_predict": cfg.ollama_num_predict,
            "temperature": cfg.ollama_temperature,
            "top_p": cfg.ollama_top_p,
            "keep_alive": cfg.ollama_keep_alive,
        }
        if cfg is not None
        else {"seed": 42, "num_ctx": 4096, "num_predict": 512, "temperature": 0.25, "top_p": 0.9}
    )
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "format": json_schema if json_schema is not None else "json",
            "stream": False,
            "options": options,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return str(body.get("response", ""))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Tools

def list_backends(arguments: dict) -> dict:
    available = {name: shutil.which(name) for name in ("ffmpeg", "sox", "piper", "ollama")}
    ollama_live = False
    try:
        with urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=3) as resp:
            ollama_live = resp.status == 200
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass
    return {
        "status": "ok",
        "executables": {k: (v or "not found") for k, v in available.items()},
        "ollama_http": ollama_live,
        "note": "Deterministic DSP tools need no backend; generative tools do.",
    }


def generate_cue_sheet(arguments: dict) -> dict:
    brief = str(arguments["brief"])
    pack = str(arguments.get("pack", "vault"))
    # R6 (M4): the read path goes through the same jail as the write
    # paths — a ".." escape or an absolute outside dir raises
    # ValueError before any glob or LLM prompt sees the filenames.
    source_dir = sandboxed_read_path(
        str(arguments.get("source_dir", "tacplanshooter/audio/sfx")), ROOT
    )
    output_dir = str(arguments.get("output_dir", f"{pack}/audio/packed"))
    use_llm = bool(arguments.get("use_llm", True))
    model = str(arguments.get("model", "qwen3.5:4b"))

    cue_list = None
    dropped: list[dict] = []
    llm_used = False
    if use_llm:
        prompt = (
            "Return ONLY JSON: {\"cues\":[{\"id\":str,\"source\":str,\"role\":"
            "\"sfx\"|\"ui\"|\"vox\"|\"bgm\"|\"ambience\",\"bus\":"
            "\"SFX\"|\"VOX\"|\"Music\"|\"Ambience\",\"target_peak_db\":number,"
            "\"fade_ms\":number,\"loop\":bool}]}. "
            "Use only the listed source filenames. "
            "target_peak_db must be between -6.0 and -1.0. "
            "fade_ms must be an integer between 0 and 10. "
            "Bus must be exactly SFX, VOX, Music or Ambience. "
            f"Brief: {_cue_brief(brief)}. Source files: "
            + ", ".join(p.name for p in sorted(source_dir.glob("*.wav")))
        )
        raw = _ollama_generate(model, prompt, json_schema=CUE_SHEET_SCHEMA)
        if raw:
            try:
                cleaned = raw.strip().removeprefix("```json").removesuffix("```").strip()
                cue_list, dropped = _sanitize_cues(json.loads(cleaned).get("cues"), source_dir)
                llm_used = bool(cue_list)
            except (ValueError, AttributeError):
                cue_list = None
                dropped = []

    if not cue_list:
        cue_list = []
        for wav in sorted(source_dir.glob("*.wav")):
            role = "ui" if wav.name.startswith("ui_") else "sfx"
            cue_list.append(
                {
                    "id": wav.stem,
                    "source": wav.name,
                    "role": role,
                    "bus": "SFX",
                    "target_peak_db": -3.0 if role == "ui" else -1.5,
                    "fade_ms": 2,
                    "loop": False,
                }
            )

    sheet = {
        "pack": pack,
        "source_dir": _display_path(source_dir),
        "output_dir": output_dir,
        "buses": [
            {"name": "Music", "send": "Master", "volume_db": -6.0},
            {"name": "SFX", "send": "Master", "volume_db": -3.0},
            {"name": "VOX", "send": "Master", "volume_db": 0.0},
            {"name": "Ambience", "send": "Master", "volume_db": -9.0},
        ],
        "cues": cue_list,
    }
    # B5: the sheet must actually be written, not just returned. Default
    # location is <output_dir>/cue_sheet.json (the packed output dir), so
    # the sheet lives next to the clips it describes; a caller-supplied
    # cue_sheet_path overrides it. Either way the path goes through the
    # P04 sandbox (M45): absolute paths outside ROOT and ".." escapes
    # raise ValueError, and the directory is created here.
    sheet_path = sandboxed_path(
        str(arguments.get("cue_sheet_path") or f"{output_dir}/cue_sheet.json"),
        ROOT,
    )
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    # R21 (m15 slice 2): the cue sheet is a JSON deliverable — write it
    # atomically so an interrupted generate leaves the previous sheet intact.
    atomic_write_text(sheet_path, json.dumps(sheet, indent=2) + "\n")
    return {
        "status": "ok",
        "llm_used": llm_used,
        "dropped_sources": dropped,
        "cue_sheet": sheet,
        "cue_sheet_path": _display_path(sheet_path),
    }


def synthesize_sfx(arguments: dict) -> dict:
    spec = arguments["spec"]
    kind = str(spec.get("kind", "noise_burst"))
    duration = clamp_sfx_duration(spec.get("duration", 0.25))
    rate = int(spec.get("sample_rate", 44100))
    out_path = sandboxed_path(str(arguments["out_path"]), ROOT)
    rng = np.random.default_rng(int(spec.get("seed", 0)))
    t = np.linspace(0.0, duration, int(rate * duration), endpoint=False)

    if kind == "noise_burst":
        decay = float(spec.get("decay", 18.0))
        audio = rng.uniform(-1.0, 1.0, len(t)) * np.exp(-t * decay)
    elif kind == "sweep":
        f0, f1 = float(spec.get("f0", 900.0)), float(spec.get("f1", 90.0))
        audio = np.sin(2 * np.pi * (f0 + (f1 - f0) * t / duration) * t) * np.exp(-t * 6.0)
    elif kind == "impact":
        audio = rng.uniform(-1.0, 1.0, len(t)) * np.exp(-t * 30.0) + np.sin(2 * np.pi * 90 * t) * np.exp(-t * 12.0)
    elif kind == "hum":
        audio = np.sin(2 * np.pi * float(spec.get("freq", 60.0)) * t) * 0.6
    else:
        raise ValueError(f"Unknown SFX kind: {kind}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_wav_mono(out_path, np.clip(audio, -1.0, 1.0), rate)
    return {"status": "ok", "out_path": _display_path(out_path), "duration": duration, "kind": kind}


def master_audio(arguments: dict) -> dict:
    # R6 (M4): the read path goes through the jail — a ".." escape or
    # an absolute outside path raises ValueError before _read_wav
    # touches any bytes.
    source = sandboxed_read_path(str(arguments["source_path"]), ROOT)
    out_path = sandboxed_path(str(arguments["out_path"]), ROOT)
    target_peak_db = float(arguments.get("target_peak_db", -1.5))
    soft_clip = bool(arguments.get("soft_clip", True))
    fade_ms = int(arguments.get("fade_ms", 3))
    target_lufs = arguments.get("target_lufs_db")

    audio, rate, channels = _read_wav(source)

    def _mono(data: np.ndarray) -> np.ndarray:
        return data if data.ndim == 1 else data.mean(axis=1)

    # m30: fade BEFORE normalizing. The old order normalized to the
    # target peak (or LUFS) and then faded, so attack-transient cues
    # whose peak sits in the faded region landed below target
    # (click -3.63 vs -3.0). Fading first means the normalize step
    # sees the final shape and the peak target is actually met.
    if fade_ms > 0:
        frames = min(int(rate * fade_ms / 1000.0), max(1, len(audio) // 2))
        ramp = np.linspace(0.0, 1.0, frames, dtype=np.float32)
        if audio.ndim == 1:
            audio[:frames] *= ramp
            audio[-frames:] *= ramp[::-1]
        else:
            audio[:frames, :] *= ramp[:, None]
            audio[-frames:, :] *= ramp[::-1, None]

    lufs_before = None
    if target_lufs is not None:
        lufs_before = integrated_loudness(_mono(audio), rate)
        if lufs_before != float("-inf"):
            audio = audio * db_to_linear(float(target_lufs) - lufs_before)

    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    ceiling = db_to_linear(target_peak_db)
    if peak > ceiling:
        audio = audio * (ceiling / peak)
    if soft_clip:
        audio = np.tanh(audio)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_wav_mono(out_path, audio, rate)
    lufs_after = None
    if target_lufs is not None:
        lufs_after = integrated_loudness(_mono(audio), rate)
    final = float(np.max(np.abs(audio)))
    # Silence measures -inf LUFS; report it as null, not JSON Infinity.
    def _report(value: float | None) -> float | None:
        if value is None or value == float("-inf"):
            return None
        return round(value, 2)

    return {
        "status": "ok",
        "out_path": _display_path(out_path),
        "peak_db": round(linear_to_db(final), 2),
        "rms_db": round(linear_to_db(float(np.sqrt(np.mean(np.square(audio))))), 2),
        "lufs_before": _report(lufs_before),
        "target_lufs_db": float(target_lufs) if target_lufs is not None else None,
        "lufs_after": _report(lufs_after),
        "sample_rate": rate,
    }


def tts_synthesize(arguments: dict) -> dict:
    text = str(arguments["text"])
    out_path = sandboxed_path(str(arguments["out_path"]), ROOT)
    voice = str(arguments.get("voice", "en_US-lessac-medium"))
    command_template = os.environ.get("TTS_COMMAND") or (
        "piper --model {voice} --output_file {out}"
    )
    if shutil.which("piper") is None and "TTS_COMMAND" not in os.environ:
        return {
            "status": "backend_unavailable",
            "reason": "piper not on PATH and TTS_COMMAND is not set",
            "text": text,
            "voice": voice,
        }
    # Never build a shell string from MCP arguments: split the operator-owned
    # template into an argv list and substitute placeholders per-token, so
    # voice/out_path/text are data, never shell syntax. If the template has
    # no {text} placeholder (the default piper template), the text is fed on
    # stdin instead. Stdin is always set explicitly — never inherited from
    # the MCP server, whose stdin is the JSON-RPC protocol stream.
    try:
        argv_template = shlex.split(command_template)
    except ValueError as exc:
        return {"status": "error", "stderr": f"invalid TTS_COMMAND: {exc}"[:500]}
    # R20: piper writes to a temp path in the same directory and the
    # file is renamed into place only on exit 0, so a timeout, a
    # non-zero exit, or a kill mid-write leaves no partial WAV at the
    # target path and a previous file there stays intact. A backend
    # that exits 0 without writing a file keeps the old behaviour
    # (status "ok", no file created) — the rename is simply a no-op.
    tmp_path = out_path.with_suffix(".tmp" + out_path.suffix)
    text_in_argv = "{text}" in command_template
    argv = [
        token.replace("{voice}", voice)
        .replace("{out}", str(tmp_path))
        .replace("{text}", text)
        for token in argv_template
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if text_in_argv:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
            )
        else:
            result = subprocess.run(
                argv, capture_output=True, text=True, timeout=120, input=text
            )
    except subprocess.TimeoutExpired:
        _unlink_quietly(tmp_path)
        return {"status": "error", "stderr": "TTS command timed out after 120s"}
    except OSError as exc:
        _unlink_quietly(tmp_path)
        return {"status": "error", "stderr": f"failed to run TTS command: {exc}"[:500]}
    if result.returncode != 0:
        _unlink_quietly(tmp_path)
        return {"status": "error", "stderr": result.stderr[-500:]}
    if tmp_path.exists():
        os.replace(tmp_path, out_path)
    return {"status": "ok", "out_path": _display_path(out_path)}


def pack_cues(arguments: dict) -> dict:
    # B5: pack exactly the sheet the caller names — no default. The old
    # default (audio/cue_sheet.json) was a committed file nothing in the
    # tool chain ever regenerated, so generate -> pack silently packed a
    # stale sheet. Callers pass the cue_sheet_path generate_cue_sheet
    # returned. The path goes through the P04 sandbox (M45), so an
    # absolute path outside ROOT or a ".." escape raises ValueError,
    # which the MCP server wraps in its error envelope.
    cue_sheet_arg = arguments.get("cue_sheet")
    if not cue_sheet_arg or not str(cue_sheet_arg).strip():
        return {
            "status": "error",
            "returncode": 1,
            "stdout": "",
            "stderr": (
                "cue_sheet is required: pass the cue_sheet_path returned "
                "by generate_cue_sheet; there is no default sheet."
            ),
        }
    cue_sheet = sandboxed_path(str(cue_sheet_arg), ROOT)
    argv = ["--cue-sheet", str(cue_sheet)]
    if arguments.get("dry_run"):
        argv.append("--dry-run")
    # W3 (frozen-build blocker 1): pack_cues used to re-invoke
    # ``[sys.executable, ROOT/"tools/pack_audio_assets.py"]`` via
    # subprocess. Under a frozen build ``sys.executable`` is the frozen
    # exe, not a Python interpreter, and the packer source file does not
    # exist in the bundle — the call fails. The packer now runs
    # in-process (``pack_audio_assets.main(argv)``) with its stdout /
    # stderr captured, so the frozen MCP server packs cues with no
    # subprocess spawn at all. The return envelope is unchanged
    # (status / returncode / cue_sheet / tailed stdout / stderr).
    # One behaviour change: the old subprocess call had a 120 s timeout
    # (m22/P45); an in-process call has no timeout to enforce — a hung
    # pack now hangs the MCP call, as it did before m22. The packer
    # itself is bounded work (one WAV render per cue, R18-capped at 32
    # cues per sheet), so no new bound is added here.
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    try:
        packer = _pack_audio_assets_module()
        with (
            contextlib.redirect_stdout(stdout_buf),
            contextlib.redirect_stderr(stderr_buf),
        ):
            returncode = packer.main(argv)
    except Exception:
        # The old subprocess path surfaced a nonzero exit plus the
        # traceback on stderr; the in-process path does the same, with
        # returncode 1 and the traceback as the (tailed) stderr.
        return {
            "status": "error",
            "returncode": 1,
            "cue_sheet": _display_path(cue_sheet),
            "stdout": _tail_with_marker(stdout_buf.getvalue(), PACK_CUES_STDOUT_MAX),
            "stderr": _tail_with_marker(traceback.format_exc(), PACK_CUES_STDERR_MAX),
        }
    return {
        "status": "ok" if returncode == 0 else "error",
        "returncode": returncode,
        "cue_sheet": _display_path(cue_sheet),
        # m16/P45: the old 2000-char tail cut silently — a truncated
        # JSON summary looked like a corrupt one. The cap is now
        # 20000 (a normal pack prints far less) and any truncation is
        # marked, so a consumer can tell cut output from whole output.
        "stdout": _tail_with_marker(stdout_buf.getvalue(), PACK_CUES_STDOUT_MAX),
        "stderr": _tail_with_marker(stderr_buf.getvalue(), PACK_CUES_STDERR_MAX),
    }


def _pack_audio_assets_module():
    """Load ``tools/pack_audio_assets.py`` as a module (W3).

    Import first: under a frozen build the packer is bundled as a
    hidden import (see ``forge-services.spec``), and in source runs it
    is importable whenever ``tools/`` is on ``sys.path``. Fall back to
    loading it from its file location (the pre-W3 subprocess path
    resolved the same file), so source runs without ``tools/`` on
    ``sys.path`` keep working. The module is registered in
    ``sys.modules`` under its own name, so repeated packs do not
    re-execute its module-level code.
    """
    module = sys.modules.get("pack_audio_assets")
    if module is not None:
        return module
    try:
        import pack_audio_assets

        return pack_audio_assets
    except ImportError:
        pass
    module_path = _CODE_ROOT / "tools" / "pack_audio_assets.py"
    if not module_path.exists():
        raise FileNotFoundError(f"Missing audio packer module: {module_path}")
    spec = importlib.util.spec_from_file_location("pack_audio_assets", module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pack_audio_assets"] = module
    spec.loader.exec_module(module)
    return module


# m16/P45: pack_cues output caps. The packer prints its JSON summary
# last, so the tail is kept — but a cut is marked, never silent.
PACK_CUES_STDOUT_MAX = 20000
PACK_CUES_STDERR_MAX = 10000


def _tail_with_marker(text: str, cap: int) -> str:
    """Last ``cap`` chars of ``text``, marked when truncated."""
    if len(text) <= cap:
        return text
    return f"[... output truncated to last {cap} chars ...]\n{text[-cap:]}"


def _foundry_module():
    module_path = _CODE_ROOT / "studio_service" / "android_apk_bundle.py"
    if not module_path.exists():
        raise FileNotFoundError(f"Missing foundry module: {module_path}")
    spec = importlib.util.spec_from_file_location("android_apk_bundle", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _foundry_output(value: str | None) -> Path | None:
    if not value:
        return None
    # Caller-supplied foundry output paths must stay inside the vault (M45);
    # absolute paths outside ROOT and ".." escapes raise ValueError.
    return sandboxed_path(value, ROOT)


def foundry_apk_bundle(arguments: dict) -> dict:
    module = _foundry_module()
    return module.generate_android_apk_package(
        app_name=str(arguments.get("app_name", "SovereignApp")),
        package_id=str(arguments.get("package_id", "com.sovereign.app")),
        genre=str(arguments.get("genre", "tactical")),
        brief=str(arguments.get("brief", "")),
        output_dir=_foundry_output(arguments.get("output_dir")),
    )


def foundry_background(arguments: dict) -> dict:
    module = _foundry_module()
    out = _foundry_output(arguments.get("output_path")) or (
        resolve_default_output_dir(ROOT) / "background.png"
    )
    return module.generate_background_asset(
        app_name=str(arguments.get("app_name", "SovereignApp")),
        theme_prompt=str(arguments.get("prompt", "dark gothic archive")),
        width=int(arguments.get("width", 1080)),
        height=int(arguments.get("height", 1920)),
        output_path=out,
    )


def foundry_sfx(arguments: dict) -> dict:
    module = _foundry_module()
    out = _foundry_output(arguments.get("output_path")) or (
        resolve_default_output_dir(ROOT) / "sfx.wav"
    )
    return module.synthesize_ui_sfx(str(arguments.get("kind", "tap")), out)


def foundry_bgm(arguments: dict) -> dict:
    module = _foundry_module()
    out = _foundry_output(arguments.get("output_path")) or (
        resolve_default_output_dir(ROOT) / "bgm.wav"
    )
    return module.synthesize_bgm_loop(
        str(arguments.get("track_type", "title_theme")),
        out,
        duration_s=float(arguments.get("duration_s", 8.0)),
    )


def generate_sheet_image(arguments: dict) -> dict:
    """Generate an image sheet through the forge backend chain (M43).

    The old tool refused with ``backend_unavailable`` unless
    ``IMAGE_BACKEND`` was ``comfyui``/``diffusers`` — the ``api`` and
    ``procedural`` backends were unreachable through this primitive,
    and with nothing configured an MCP client got a refusal where the
    forge would have succeeded procedurally. It now routes through
    ``studio_service.image_forge.generate_image`` — the same chain the
    forge uses (ComfyUI -> API -> Diffusers -> procedural): the
    explicit ``backend`` argument wins, then the ``IMAGE_BACKEND`` env
    knob, then auto-detect, and any backend failure degrades to the
    procedural renderer with the reason recorded in ``source``.
    """
    output_path = sandboxed_path(str(arguments["output_path"]), ROOT)
    forge = _forge_module("image_forge")
    return forge.generate_image(
        prompt=str(arguments["prompt"]),
        output_path=output_path,
        width=clamp_dimension(arguments.get("width", 1344), 1344),
        height=clamp_dimension(arguments.get("height", 768), 768),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        chroma_key=bool(arguments.get("chroma_key", True)),
        steps=int(arguments.get("steps", 24)),
        cfg_guidance=float(arguments.get("cfg", 6.5)),
    )


# ---------------------------------------------------------------------------
# Autonomous forge tools (repo-agnostic; outputs stay in the vault)
# ---------------------------------------------------------------------------

def _forge_module(module_name: str):
    if str(_CODE_ROOT) not in sys.path:
        sys.path.insert(0, str(_CODE_ROOT))
    import importlib

    return importlib.import_module(f"studio_service.{module_name}")


def _forge_cfg():
    return _forge_module("foundry_config").FoundryConfig()


def forge_status_tool(arguments: dict) -> dict:
    return _forge_module("forge_pipeline").forge_status(_forge_cfg())


def forge_plan_tool(arguments: dict) -> dict:
    pipeline = _forge_module("forge_pipeline")
    return pipeline.forge_plan(
        brief=str(arguments.get("brief", "")),
        app_name=str(arguments.get("app_name", "SovereignApp")),
        genre=str(arguments.get("genre", "tactical")),
        cfg=_forge_cfg(),
    )


def forge_sprite_package_tool(arguments: dict) -> dict:
    return _forge_module("image_forge").forge_sprite_package(
        brief=str(arguments.get("brief", "")),
        name=str(arguments.get("name", "character")),
        output_root=arguments.get("output_root"),
        cols=int(arguments.get("cols", 4)),
        rows=int(arguments.get("rows", 2)),
        cell=int(arguments.get("cell", 256)),
        frame_speed=float(arguments.get("frame_speed", 6.0)),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        cfg=_forge_cfg(),
    )


def forge_background_tool(arguments: dict) -> dict:
    return _forge_module("image_forge").forge_backgrounds(
        brief=str(arguments.get("brief", "")),
        output_root=arguments.get("output_root"),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        specs=arguments.get("specs"),
        cfg=_forge_cfg(),
    )


def forge_splash_tool(arguments: dict) -> dict:
    return _forge_module("image_forge").forge_splash_screens(
        brief=str(arguments.get("brief", "")),
        output_root=arguments.get("output_root"),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        cfg=_forge_cfg(),
    )


def forge_ui_kit_tool(arguments: dict) -> dict:
    return _forge_module("image_forge").forge_ui_kit(
        brief=str(arguments.get("brief", "")),
        output_root=arguments.get("output_root"),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        cfg=_forge_cfg(),
    )


def forge_audio_pack_tool(arguments: dict) -> dict:
    return _forge_module("forge_pipeline").forge_audio_pack(
        brief=str(arguments.get("brief", "")),
        output_root=arguments.get("output_root"),
        sfx_kinds=arguments.get("sfx_kinds"),
        bgm_tracks=arguments.get("bgm_tracks"),
        cfg=_forge_cfg(),
    )


def forge_full_package_tool(arguments: dict) -> dict:
    return _forge_module("forge_pipeline").forge_full_package(
        brief=str(arguments.get("brief", "")),
        app_name=str(arguments.get("app_name", "SovereignApp")),
        package_id=str(arguments.get("package_id", "com.sovereign.app")),
        genre=str(arguments.get("genre", "tactical")),
        output_root=arguments.get("output_root"),
        backend=str(arguments.get("backend", "auto")),
        seed=arguments.get("seed"),
        include_play_store=bool(arguments.get("include_play_store", True)),
        # R24: default response is a summary (<16 KB); opt in to restore
        # the artifact array, paginated (<=50 rows/page, total_matches +
        # next_offset cursor) via artifact_offset.
        include_artifacts=bool(arguments.get("include_artifacts", False)),
        artifact_offset=int(arguments.get("artifact_offset", 0) or 0),
        cfg=_forge_cfg(),
    )


def tcs_probe_tool(arguments: dict) -> dict:
    return _forge_module("tcs_audio_bridge").probe_tcs(_forge_cfg())


TOOLS: dict[str, dict] = {
    "list_backends": {
        "description": "Report which audio backends and executables are available.",
        "input_schema": {"type": "object", "properties": {}},
        "handler": list_backends,
    },
    "generate_cue_sheet": {
        "description": "Generate a cue sheet from a brief via Ollama, with a deterministic offline fallback. Writes the sheet to cue_sheet_path (default <output_dir>/cue_sheet.json) and returns that path.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "pack": {"type": "string"},
                "source_dir": {"type": "string"},
                "output_dir": {"type": "string"},
                "cue_sheet_path": {"type": "string"},
                "use_llm": {"type": "boolean"},
                "model": {"type": "string"},
            },
        },
        "handler": generate_cue_sheet,
    },
    "synthesize_sfx": {
        "description": "Deterministically synthesize a procedural SFX WAV.",
        "input_schema": {
            "type": "object",
            "required": ["spec", "out_path"],
            "properties": {
                "spec": {
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "enum": ["noise_burst", "sweep", "impact", "hum"]},
                        "duration": {"type": "number"},
                        "sample_rate": {"type": "integer"},
                        "seed": {"type": "integer"},
                        "decay": {"type": "number"},
                        "f0": {"type": "number"},
                        "f1": {"type": "number"},
                        "freq": {"type": "number"},
                    },
                },
                "out_path": {"type": "string"},
            },
        },
        "handler": synthesize_sfx,
    },
    "master_audio": {
        "description": "Normalize, soft-limit and fade a WAV deterministically.",
        "input_schema": {
            "type": "object",
            "required": ["source_path", "out_path"],
            "properties": {
                "source_path": {"type": "string"},
                "out_path": {"type": "string"},
                "target_peak_db": {"type": "number"},
                "target_lufs_db": {"type": "number"},
                "soft_clip": {"type": "boolean"},
                "fade_ms": {"type": "integer"},
            },
        },
        "handler": master_audio,
    },
    "tts_synthesize": {
        "description": "Synthesize speech via piper or TTS_COMMAND; reports backend_unavailable otherwise.",
        "input_schema": {
            "type": "object",
            "required": ["text", "out_path"],
            "properties": {
                "text": {"type": "string"},
                "out_path": {"type": "string"},
                "voice": {"type": "string"},
            },
        },
        "handler": tts_synthesize,
    },
    "pack_cues": {
        "description": "Run the deterministic audio packer on a cue sheet generated by generate_cue_sheet. Pass that tool's cue_sheet_path; there is no default sheet.",
        "input_schema": {
            "type": "object",
            "required": ["cue_sheet"],
            "properties": {
                "cue_sheet": {"type": "string"},
                "dry_run": {"type": "boolean"},
            },
        },
        "handler": pack_cues,
    },
    "generate_sheet_image": {
        "description": "Generate an image sheet through the forge backend chain (ComfyUI -> API -> Diffusers -> procedural fallback); succeeds with nothing configured.",
        "input_schema": {
            "type": "object",
            "required": ["prompt", "output_path"],
            "properties": {
                "prompt": {"type": "string"},
                "output_path": {"type": "string"},
                "backend": {"type": "string", "enum": ["auto", "comfyui", "api", "diffusers", "procedural"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "steps": {"type": "integer"},
                "cfg": {"type": "number"},
                "seed": {"type": "integer"},
                "chroma_key": {"type": "boolean"},
            },
        },
        "handler": generate_sheet_image,
    },
    "generate_android_apk_package": {
        "description": "Generate a ZIP of Play Store listing assets (app icon, feature graphic, screenshots) from an app brief. NOT a submittable Play Store package: no AAB, no zipalign, no AndroidManifest, no signing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "package_id": {"type": "string"},
                "genre": {"type": "string"},
                "brief": {"type": "string"},
                "output_dir": {"type": "string"},
            },
        },
        "handler": foundry_apk_bundle,
    },
    "generate_background_asset": {
        "description": "Generate a themed background image via local diffusion or procedural fallback.",
        "input_schema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "prompt": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "output_path": {"type": "string"},
            },
        },
        "handler": foundry_background,
    },
    "synthesize_ui_sfx": {
        "description": "Generate a mastered mobile UI sound effect (tap/swipe/confirm/back/error/unlock).",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string"},
                "output_path": {"type": "string"},
            },
        },
        "handler": foundry_sfx,
    },
    "synthesize_bgm_loop": {
        "description": "Generate a seamless -16 LUFS music loop (title_theme/menu_ambient/gameplay_bgm).",
        "input_schema": {
            "type": "object",
            "properties": {
                "track_type": {"type": "string"},
                "duration_s": {"type": "number"},
                "output_path": {"type": "string"},
            },
        },
        "handler": foundry_bgm,
    },
    "forge_status": {
        "description": "Report forge readiness: config, live Ollama/TCS/ComfyUI services and image backends.",
        "input_schema": {"type": "object", "properties": {}},
        "handler": forge_status_tool,
    },
    "forge_plan": {
        "description": "Turn a brief into an LLM-planned asset manifest (palette, sprites, backgrounds, splash, UI) without generating pixels.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "app_name": {"type": "string"},
                "genre": {"type": "string"},
            },
        },
        "handler": forge_plan_tool,
    },
    "forge_sprite_package": {
        "description": "Generate a 2.5D sprite package: chroma-key sheet, normalized atlas, normal/specular maps and a Godot SpriteFrames resource.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "name": {"type": "string"},
                "output_root": {"type": "string"},
                "cols": {"type": "integer"},
                "rows": {"type": "integer"},
                "cell": {"type": "integer"},
                "frame_speed": {"type": "number"},
                "backend": {"type": "string", "enum": ["auto", "comfyui", "api", "diffusers", "procedural"]},
                "seed": {"type": "integer"},
            },
        },
        "handler": forge_sprite_package_tool,
    },
    "forge_backgrounds": {
        "description": "Generate themed background/feature images at Play-Store and game resolutions.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "output_root": {"type": "string"},
                "backend": {"type": "string"},
                "seed": {"type": "integer"},
                "specs": {"type": "array", "items": {"type": "object"}},
            },
        },
        "handler": forge_background_tool,
    },
    "forge_splash_screens": {
        "description": "Generate splash screens, Android 12 splash mask, launcher icon and social preview.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "output_root": {"type": "string"},
                "backend": {"type": "string"},
                "seed": {"type": "integer"},
            },
        },
        "handler": forge_splash_tool,
    },
    "forge_ui_kit": {
        "description": "Generate a UI kit: 4-state buttons, panels, icons and an AI icon sheet.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "output_root": {"type": "string"},
                "backend": {"type": "string"},
                "seed": {"type": "integer"},
            },
        },
        "handler": forge_ui_kit_tool,
    },
    "forge_audio_pack": {
        "description": "Generate a mastered SFX/BGM pack via Toxic Creationz Studio MCP/IPC with NumPy LUFS fallback.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "output_root": {"type": "string"},
                "sfx_kinds": {"type": "array", "items": {"type": "string"}},
                "bgm_tracks": {"type": "array", "items": {"type": "string"}},
            },
        },
        "handler": forge_audio_pack_tool,
    },
    "forge_full_package": {
        "description": "One-call autonomous forge: brief -> planned sprites, backgrounds, splash, UI, audio, Play Store bundle, ZIP and SHA-256 manifest.",
        "input_schema": {
            "type": "object",
            "required": ["brief"],
            "properties": {
                "brief": {"type": "string"},
                "app_name": {"type": "string"},
                "package_id": {"type": "string"},
                "genre": {"type": "string"},
                "output_root": {"type": "string"},
                "backend": {"type": "string", "enum": ["auto", "comfyui", "api", "diffusers", "procedural"]},
                "seed": {"type": "integer"},
                "include_play_store": {"type": "boolean"},
                "include_artifacts": {
                    "type": "boolean",
                    "description": (
                        "Opt in to the full artifact array. Default false: the response is a "
                        "summary (counts, zip_path, zip_sha256, output_dir, manifest_path) under "
                        "16 KB and the full manifest stays on disk at forge_manifest.json. "
                        "When true, artifacts returns at most 50 rows per page with "
                        "total_matches and a next_offset cursor; use artifact_offset to page."
                    ),
                },
                "artifact_offset": {
                    "type": "integer",
                    "description": (
                        "Cursor offset into the artifact array when include_artifacts is true "
                        "(default 0). The response carries next_offset for the following page, "
                        "or null when the page is the last."
                    ),
                },
            },
        },
        "handler": forge_full_package_tool,
    },
    "tcs_probe": {
        "description": "Probe Toxic Creationz Studio DAW IPC, REST and MCP transports and list expected tools.",
        "input_schema": {"type": "object", "properties": {}},
        "handler": tcs_probe_tool,
    },
}


def call_tool(name: str, arguments: dict | None = None) -> dict:
    if name not in TOOLS:
        raise KeyError(f"Unknown tool: {name}")
    handler: Callable[[dict], dict] = TOOLS[name]["handler"]
    return handler(arguments or {})


def main() -> int:
    parser = argparse.ArgumentParser(description="Studio audio tool surface.")
    parser.add_argument("--list", action="store_true", help="Print tool definitions as JSON.")
    parser.add_argument("--call", metavar="NAME")
    parser.add_argument("--args", default="{}", help="JSON arguments for --call")
    args = parser.parse_args()

    if args.list:
        print(
            json.dumps(
                [{"name": k, "description": v["description"], "inputSchema": v["input_schema"]} for k, v in TOOLS.items()],
                indent=2,
            )
        )
        return 0

    if not args.call:
        parser.error("Provide --list or --call NAME")
        return 2

    try:
        result = call_tool(args.call, json.loads(args.args))
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
