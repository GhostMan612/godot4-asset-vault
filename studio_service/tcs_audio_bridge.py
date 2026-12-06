# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Toxic Creationz Studio audio bridge for the Godot 4 asset vault forge.

TCS exposes its AI co-producer in two ways:

1. ``mcp/daw_mcp_server.py`` — a FastMCP server over stdio (needs ``mcp`` +
   ``pydantic`` and the DAW running). Tool names are things like
   ``forge_game_sfx_batch`` and ``generate_bgm_arrangement``.
2. The native DAW's JSON-RPC IPC on ``127.0.0.1:9450`` — newline-delimited
   requests with methods like ``game.forge_sfx_batch`` and
   ``audio.export_seamless_loop``.

This bridge talks to both, using the *real* tool names and argument shapes,
plus the legacy REST endpoint. When nothing is running it returns ``None`` and
the caller uses its deterministic NumPy LUFS fallback.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import socket
import time
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))

from studio_service.path_sandbox import resolve_vault_root

ROOT = resolve_vault_root(_CODE_ROOT)

from studio_service.foundry_config import FoundryConfig
from studio_service.image_utils import slugify

# Max bytes read from a TCS REST render response (m21/P32): an
# unbounded read lets a hostile DAW exhaust memory. 128 MiB is far
# above any real render (10 min of 44.1 kHz mono 16-bit is ~50 MiB).
MAX_TCS_REST_BYTES = 128 * 1024 * 1024

# T2 (Pack 9 §9.1): bridge-boundary gates for DAW-bound params.
# Every current caller is bounded upstream, so this is defense-in-
# depth — but the bridge itself must enforce the gate, so a future
# caller (or a direct MCP/REST exposure of these helpers) inherits
# protection instead of forwarding a wild value to the DAW.
# Durations clamp (the SFX branch's existing shape); LUFS and BPM
# raise, because a wrong loudness target or tempo silently applied
# is worse than a rejected request.
BRIDGE_DURATION_MIN_S = 0.05
BRIDGE_DURATION_MAX_S = 10.0
BRIDGE_TARGET_LUFS_MIN = -70.0
BRIDGE_TARGET_LUFS_MAX = 0.0
BRIDGE_BPM_MIN = 40.0
BRIDGE_BPM_MAX = 240.0

# The audio-source list, in the order the forge tries them (m12/P45):
# direct DAW IPC, MCP over HTTP, MCP over stdio, TCS REST, then the
# local NumPy LUFS synth fallback. This is the single source of truth
# — forge_status reports this constant, and docs/FORGE_MCP.md states
# the same order in prose. (request_tcs_audio tries the three TCS
# transports via one MCP function that does HTTP first, then stdio.)
AUDIO_SOURCES = ("tcs_daw_ipc", "tcs_mcp_http", "tcs_mcp_stdio", "tcs_rest", "numpy_lufs_synth")

# Correct TCS MCP tool names (from mcp/daw_mcp_server.py). This is the
# category registry: request_tcs_audio rejects any category not in
# this map (M24) instead of routing it to an arbitrary first tool.
MCP_TOOL_FOR_CATEGORY = {
    "sfx": "forge_game_sfx_batch",
    "ui": "forge_ui_sound_bank",
    "bgm": "generate_bgm_arrangement",
    "stem": "generate_ai_audio_stem",
    "loop": "export_seamless_game_loop",
    "adaptive": "export_adaptive_bgm_stems",
    "pack": "export_godot_audio_pack",
}

AUDIO_SUFFIXES = (".wav", ".aiff", ".aif", ".flac", ".ogg")
SFX_CATEGORIES = {
    "tap": "ui_click",
    "swipe": "ui_swipe",
    "confirm": "ui_confirm",
    "back": "ui_back",
    "error": "ui_error",
    "unlock": "ui_unlock",
    "gunshot": "gunshot_tactical",
    "footstep": "footstep_tactical",
    "impact": "impact_metal",
    "ambience": "ambience_room",
}


def _json_rpc_http(url: str, method: str, params: dict | None = None, req_id: int = 1, timeout: int = 15) -> dict:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _json_rpc_stdio(cmd: list[str], cwd: str, method: str, params: dict | None = None, timeout: int = 30) -> dict:
    init_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "godot4-asset-vault", "version": "2.0.0"},
            },
        }
    )
    call_req = json.dumps({"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}})
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        input=f"{init_req}\n{call_req}\n",
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    for line in reversed(proc.stdout.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if parsed.get("id") == 2:
            return parsed
    raise RuntimeError("No matching JSON-RPC response from TCS MCP stdio server")


def _daw_rpc(
    method: str,
    params: dict | None = None,
    timeout: int = 30,
    cfg: FoundryConfig | None = None,
) -> dict | None:
    """Call the DAW's native newline-delimited JSON-RPC IPC directly.

    The DAW address comes from ``cfg`` (M44) — the old import-time
    ``DAW_HOST``/``DAW_PORT`` globals are gone, so a caller can
    redirect the DAW by passing a config instead of mutating the
    env before import. With no cfg the default config is used.

    The deadline is wall-clock (M22): ``time.monotonic() + timeout``,
    with each ``recv`` limited to the time remaining — never a chunk
    count. The old code decremented a counter per chunk while each
    recv could block up to ``timeout`` seconds, so a trickling peer
    could hold the call for ~timeout² (≈1600 s at timeout=40) and a
    many-small-chunks response could be truncated after ``timeout``
    chunks. A black-holing peer is now abandoned after ~``timeout``
    seconds, whatever it does.
    """
    c = cfg or FoundryConfig()
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    try:
        with socket.create_connection((c.tcs_daw_host, c.tcs_daw_port), timeout=max(1, min(4, timeout))) as sock:
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            deadline = time.monotonic() + timeout
            buffer = b""
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                sock.settimeout(remaining)
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buffer += chunk
                if b"\n" in buffer:
                    break
        line = buffer.split(b"\n", 1)[0].decode("utf-8")
        response = json.loads(line)
        if "error" in response:
            return None
        result = response.get("result")
        return result if isinstance(result, dict) else None
    except (OSError, TimeoutError, json.JSONDecodeError, ValueError):
        return None


def _seed_from(prompt: str) -> int:
    return int.from_bytes(hashlib.sha256(prompt.encode("utf-8")).digest()[:4], "big") % 1_000_000


def _collect_audio_paths(node, found: list[Path]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key.lower() in ("output_dir", "directory", "dir") and isinstance(value, str):
                p = Path(value)
                if p.is_dir():
                    found.extend(sorted(f for f in p.rglob("*") if f.suffix.lower() in AUDIO_SUFFIXES))
            else:
                _collect_audio_paths(value, found)
    elif isinstance(node, list):
        for item in node:
            _collect_audio_paths(item, found)
    elif isinstance(node, str):
        candidate = Path(node)
        if node.lower().endswith(AUDIO_SUFFIXES) and candidate.is_file():
            found.append(candidate)


def _extract_audio_payload(payload: dict, output_path: Path) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    for key in ("output_path", "file_path", "wav_path", "path"):
        val = payload.get(key)
        if isinstance(val, str) and Path(val).is_file():
            shutil.copy2(Path(val), output_path)
            return True
    for key in ("audio_base64", "wav_base64", "data_base64"):
        val = payload.get(key)
        if isinstance(val, str) and val:
            output_path.write_bytes(base64.b64decode(val))
            return True
    found: list[Path] = []
    _collect_audio_paths(payload, found)
    if found:
        shutil.copy2(found[0], output_path)
        return True
    return False


def _unpack_mcp_result(rpc_response: dict, output_path: Path) -> bool:
    result = rpc_response.get("result")
    if not isinstance(result, dict):
        return False
    if _extract_audio_payload(result, output_path):
        return True
    for item in result.get("content", []):
        if not isinstance(item, dict):
            continue
        if item.get("type") == "audio" and isinstance(item.get("data"), str):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(base64.b64decode(item["data"]))
            return True
        text = item.get("text")
        if isinstance(text, str) and text.strip().startswith("{"):
            try:
                if _extract_audio_payload(json.loads(text), output_path):
                    return True
            except json.JSONDecodeError:
                pass
    return False


def _copy_generated_wav(result: dict, output_path: Path) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    found: list[Path] = []
    _collect_audio_paths(result, found)
    found = [p for p in found if p.resolve() != output_path.resolve()]
    if found:
        shutil.copy2(found[0], output_path)
        return True
    return False


def _clamp_duration_s(duration_s: float) -> float:
    """Clamp a DAW-bound duration to the bridge window (T2).

    The SFX branch's shape: 0.05–10.0 s. A wild value (the M36
    ``duration_s=1e9`` case would allocate a ~350 GB linspace
    downstream) is clamped, never forwarded.
    """
    value = float(duration_s)
    if not math.isfinite(value):
        raise ValueError(f"duration must be finite, got {duration_s!r}")
    return min(BRIDGE_DURATION_MAX_S, max(BRIDGE_DURATION_MIN_S, value))


def _validate_target_lufs(target_lufs: float) -> float:
    """Validate a DAW-bound loudness target (T2): -70..0 LUFS."""
    value = float(target_lufs)
    if not math.isfinite(value) or not (BRIDGE_TARGET_LUFS_MIN <= value <= BRIDGE_TARGET_LUFS_MAX):
        raise ValueError(
            f"target_lufs {target_lufs!r} outside {BRIDGE_TARGET_LUFS_MIN}..{BRIDGE_TARGET_LUFS_MAX} LUFS"
        )
    return value


def _validate_bpm(bpm: float) -> float:
    """Validate a DAW-bound tempo (T2): 40–240 BPM."""
    value = float(bpm)
    if not math.isfinite(value) or not (BRIDGE_BPM_MIN <= value <= BRIDGE_BPM_MAX):
        raise ValueError(f"bpm {bpm!r} outside {BRIDGE_BPM_MIN}..{BRIDGE_BPM_MAX} BPM")
    return value


def _mcp_arguments(tool_name: str, prompt: str, category: str, duration_s: float, output_path: Path, target_lufs: float, kind: str | None = None) -> dict:
    seed = _seed_from(prompt)
    if tool_name == "forge_game_sfx_batch":
        # B6: ``category`` is the audio family ("sfx"/"ui") and is never a key
        # of SFX_CATEGORIES, so keying by it always fell back to "ui_click"
        # and TCS produced six copies of the same click. Key by the actual
        # SFX kind ("tap"/"swipe"/...) when the caller supplies one.
        sfx_kind = kind or category
        return {
            "category": SFX_CATEGORIES.get(sfx_kind, "ui_click"),
            "count": 1,
            "seed": seed,
            "output_path": str(output_path.parent),
            "prefix": slugify(sfx_kind, fallback="audio", max_len=32),
            "duration_sec": _clamp_duration_s(duration_s),
            "peak_db": -1.0,
            "import_first_to_track": -1,
        }
    if tool_name == "generate_bgm_arrangement":
        return {"genre": "cinematic tactical", "key": "Am", "energy": 4, "bars": 8, "seed": seed, "bpm": 120.0}
    if tool_name == "generate_ai_audio_stem":
        return {
            "prompt": prompt,
            "duration_sec": _clamp_duration_s(duration_s),
            "key": "Am",
            "bpm": 120.0,
            "backend": "auto",
            "clip_name": slugify(prompt, fallback="audio", max_len=32),
        }
    if tool_name == "export_seamless_game_loop":
        return {
            "start_beat": 0.0,
            "end_beat": 8.0,
            "output_path": str(output_path),
            "tail_seconds": 2.0,
            "target_lufs": _validate_target_lufs(target_lufs),
        }
    if tool_name == "export_adaptive_bgm_stems":
        return {
            "start_beat": 0.0,
            "end_beat": 8.0,
            "output_path": str(output_path.parent),
            "layers": {"calm": [0], "combat": [1]},
            "target_lufs": _validate_target_lufs(target_lufs),
        }
    if tool_name == "export_godot_audio_pack":
        return {"output_path": str(output_path.parent), "include_manifest": True, "bpm": 120.0}
    if tool_name == "forge_ui_sound_bank":
        return {"seed": seed}
    # Unknown tool names are a bug, not a fallback (M24): silently
    # sending a generic argument shape to a tool that does not expect
    # it produces wrong audio under a right-looking name.
    raise ValueError(f"unknown TCS MCP tool: {tool_name!r}")


def try_tcs_mcp_audio(
    prompt: str,
    category: str,
    duration_s: float,
    output_path: Path,
    target_lufs: float = -16.0,
    cfg: FoundryConfig | None = None,
    kind: str | None = None,
) -> dict | None:
    c = cfg or FoundryConfig()
    mcp_url = os.environ.get("TCS_MCP_URL", f"{c.tcs_api_url.rstrip('/')}/mcp").strip()
    mcp_cmd = os.environ.get("TCS_MCP_CMD", "").strip()
    # The tool is the exact mapped name for the category (or an
    # explicit TCS_MCP_TOOL operator override). There is no discovery
    # fallback: the old _discover_mcp_tool returned the first tool the
    # server happened to list (or a legacy candidate) when the mapped
    # tool was absent, so an unknown category silently became a
    # different tool's audio (M24). Unknown categories return None
    # here; request_tcs_audio rejects them loudly.
    preferred_tool = os.environ.get("TCS_MCP_TOOL", "").strip() or MCP_TOOL_FOR_CATEGORY.get(category)
    if not preferred_tool:
        return None

    if mcp_url:
        try:
            tool_name = preferred_tool
            rpc = _json_rpc_http(
                mcp_url,
                "tools/call",
                {"name": tool_name, "arguments": _mcp_arguments(tool_name, prompt, category, duration_s, output_path, target_lufs, kind=kind)},
                req_id=2,
                timeout=40,
            )
            if _unpack_mcp_result(rpc, output_path):
                return {
                    "engine": f"tcs_mcp_http:{tool_name}",
                    "path": str(output_path),
                    "duration_s": duration_s,
                    "target_lufs": target_lufs,
                }
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
            pass

    if mcp_cmd and Path(c.tcs_repo_dir).exists():
        try:
            tool_name = preferred_tool
            rpc = _json_rpc_stdio(
                mcp_cmd.split(),
                cwd=c.tcs_repo_dir,
                method="tools/call",
                params={"name": tool_name, "arguments": _mcp_arguments(tool_name, prompt, category, duration_s, output_path, target_lufs, kind=kind)},
                timeout=45,
            )
            if _unpack_mcp_result(rpc, output_path):
                return {
                    "engine": f"tcs_mcp_stdio:{tool_name}",
                    "path": str(output_path),
                    "duration_s": duration_s,
                    "target_lufs": target_lufs,
                }
        except Exception:
            pass
    return None


def try_tcs_ipc_audio(
    prompt: str,
    category: str,
    duration_s: float,
    output_path: Path,
    target_lufs: float = -16.0,
    cfg: FoundryConfig | None = None,
    kind: str | None = None,
) -> dict | None:
    """Generate audio through the DAW's native IPC (no FastMCP needed)."""
    seed = _seed_from(prompt)
    result: dict | None = None
    method = ""
    if category in ("sfx", "ui"):
        method = "game.forge_sfx_batch"
        result = _daw_rpc(
            method,
            {
                # B6: key by the SFX kind, not the "sfx" family literal.
                "category": SFX_CATEGORIES.get(kind or category, "ui_click"),
                "count": 1,
                "seed": seed,
                "output_dir": str(output_path.parent),
                "prefix": slugify(prompt, fallback="audio", max_len=32),
                "duration_sec": _clamp_duration_s(duration_s),
                "peak_db": -1.0,
                "import_first_to_track": -1,
            },
            timeout=40,
            cfg=cfg,
        )
    elif category == "bgm":
        # bgm.generate arranges the loop in the DAW session; the
        # export below renders it. The old code discarded the
        # arrangement result, so a failed generate silently exported
        # whatever stale arrangement was in the session (M24): gate
        # on it — no arrangement, no export.
        arranged = _daw_rpc("bgm.generate", {"genre": "cinematic tactical", "key": "Am", "energy": 4, "bars": 8, "seed": seed}, timeout=40, cfg=cfg)
        if arranged is None:
            return None
        method = "audio.export_seamless_loop"
        result = _daw_rpc(
            method,
            {
                "start_beat": 0.0,
                "end_beat": 8.0,
                "output_path": str(output_path),
                "tail_seconds": 2.0,
                "target_lufs": target_lufs,
            },
            timeout=40,
            cfg=cfg,
        )
    else:
        # No IPC method exists for this category (stem/loop/adaptive/
        # pack go over MCP or REST): return None instead of routing
        # it to the SFX batch as ambience, which produced wrong audio
        # under a right-looking name (M24).
        return None
    if result is None:
        return None
    if _copy_generated_wav(result, output_path) or _extract_audio_payload(result, output_path):
        return {
            "engine": f"tcs_daw_ipc:{method}",
            "path": str(output_path),
            "duration_s": duration_s,
            "target_lufs": target_lufs,
        }
    return None


def try_tcs_rest_audio(
    prompt: str,
    category: str,
    duration_s: float,
    output_path: Path,
    target_lufs: float = -16.0,
    cfg: FoundryConfig | None = None,
    kind: str | None = None,
) -> dict | None:
    c = cfg or FoundryConfig()
    endpoint = os.environ.get("TCS_RENDER_ENDPOINT", "/api/v1/audio/generate")
    url = f"{c.tcs_api_url.rstrip('/')}{endpoint}"
    payload = {
        "prompt": prompt,
        "category": category,
        "duration_s": duration_s,
        "format": "wav",
        "target_lufs": target_lufs,
    }
    if kind is not None:
        payload["kind"] = kind
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            ctype = resp.headers.get("Content-Type", "")
            # m21: cap the read — a hostile DAW could otherwise exhaust
            # memory with an unbounded body. 128 MiB is far above any
            # real render (a 10-minute 44.1 kHz mono 16-bit WAV is
            # ~50 MiB); anything longer is rejected, not buffered.
            raw = resp.read(MAX_TCS_REST_BYTES + 1)
            if len(raw) > MAX_TCS_REST_BYTES:
                return None
            if "audio/" in ctype or raw[:4] == b"RIFF":
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(raw)
                return {
                    "engine": "tcs_rest_binary",
                    "path": str(output_path),
                    "duration_s": duration_s,
                    "target_lufs": target_lufs,
                }
            if "application/json" in ctype:
                if _extract_audio_payload(json.loads(raw.decode("utf-8")), output_path):
                    return {
                        "engine": "tcs_rest_json",
                        "path": str(output_path),
                        "duration_s": duration_s,
                        "target_lufs": target_lufs,
                    }
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def request_tcs_audio(
    prompt: str,
    category: str,
    duration_s: float,
    output_path: Path,
    target_lufs: float = -16.0,
    cfg: FoundryConfig | None = None,
    kind: str | None = None,
) -> dict | None:
    """Try the TCS transports in order, threading the SFX ``kind`` through.

    ``category`` is the audio family used for tool and method
    selection; it must be a key of MCP_TOOL_FOR_CATEGORY — an unknown
    category raises ValueError (M24) instead of being silently routed
    to the SFX batch. ``kind`` is the SFX kind ("tap"/"swipe"/...)
    that selects the entry in SFX_CATEGORIES; callers with no kind
    get the documented "ui_click" default.
    """
    if category not in MCP_TOOL_FOR_CATEGORY:
        raise ValueError(
            f"unknown TCS audio category: {category!r}; "
            f"expected one of {sorted(MCP_TOOL_FOR_CATEGORY)}"
        )
    for attempt in (
        lambda: try_tcs_ipc_audio(prompt, category, duration_s, output_path, target_lufs, cfg, kind=kind),
        lambda: try_tcs_mcp_audio(prompt, category, duration_s, output_path, target_lufs, cfg, kind=kind),
        lambda: try_tcs_rest_audio(prompt, category, duration_s, output_path, target_lufs, cfg, kind=kind),
    ):
        result = attempt()
        if result is not None:
            return result
    return None


def tcs_generate_pack(
    output_dir: Path,
    bpm: float = 120.0,
    cfg: FoundryConfig | None = None,
) -> dict | None:
    """Ask TCS to export its Godot audio pack over native IPC."""
    # T2: validate before any socket activity — an out-of-range bpm
    # raises ValueError here, never reaches _daw_rpc.
    bpm = _validate_bpm(bpm)
    result = _daw_rpc("game.export_godot_pack", {"output_dir": str(output_dir), "include_manifest": True, "bpm": bpm}, timeout=40, cfg=cfg)
    if result is None:
        return None
    found: list[Path] = []
    _collect_audio_paths(result, found)
    return {"status": "ok", "engine": "tcs_daw_ipc:game.export_godot_pack", "files": [str(f) for f in found], "result": result}


def _tcs_mcp_url(c: FoundryConfig) -> str:
    return os.environ.get("TCS_MCP_URL", f"{c.tcs_api_url.rstrip('/')}/mcp").strip()


def _probe_tcs_mcp(c: FoundryConfig) -> tuple[bool, list[str]]:
    """MCP tools/list probe (R12/M7): (online, tool names)."""
    try:
        listed = _json_rpc_http(_tcs_mcp_url(c), "tools/list", {}, req_id=1, timeout=3)
        tools = [t.get("name", "") for t in listed.get("result", {}).get("tools", []) if isinstance(t, dict)]
        return True, tools
    except Exception:
        return False, []


def _probe_tcs_daw_ipc(c: FoundryConfig) -> bool:
    """DAW native-IPC probe (R12/M7)."""
    return _daw_rpc("daw.get_state", {}, timeout=3, cfg=c) is not None


def _probe_tcs_rest(c: FoundryConfig) -> bool:
    """TCS REST /health probe (R12/M7)."""
    try:
        with urllib.request.urlopen(f"{c.tcs_api_url.rstrip('/')}/health", timeout=3) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def probe_tcs(cfg: FoundryConfig | None = None) -> dict:
    c = cfg or FoundryConfig()
    mcp_online, mcp_tools = _probe_tcs_mcp(c)
    ipc_online = _probe_tcs_daw_ipc(c)
    rest_online = _probe_tcs_rest(c)
    mcp_url = _tcs_mcp_url(c)

    return {
        # One envelope (M31): the probe itself ran fine, so status is
        # ok even when every TCS surface reports offline — the booleans
        # below carry the liveness, not the status.
        "status": "ok",
        "tcs_repo_dir": c.tcs_repo_dir,
        # Guard the empty string: Path("").exists() is True.
        "tcs_repo_exists": bool(c.tcs_repo_dir) and Path(c.tcs_repo_dir).exists(),
        "tcs_daw_ipc": f"{c.tcs_daw_host}:{c.tcs_daw_port}",
        "tcs_daw_ipc_online": ipc_online,
        "tcs_api_url": c.tcs_api_url,
        "tcs_rest_online": rest_online,
        "tcs_mcp_url": mcp_url,
        "tcs_mcp_online": mcp_online,
        "tcs_mcp_tools": mcp_tools,
        "expected_mcp_tools": list(MCP_TOOL_FOR_CATEGORY.values()),
    }


def run_self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="tcs_bridge_test_") as tmp:
        out_wav = Path(tmp) / "test.wav"
        fake_b64 = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVE").decode("ascii")
        rpc = {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": json.dumps({"wav_base64": fake_b64})}]}}
        assert _unpack_mcp_result(rpc, out_wav) is True
        assert out_wav.read_bytes().startswith(b"RIFF")

        staged = Path(tmp) / "staged.wav"
        staged.write_bytes(b"RIFF\x24\x00\x00\x00WAVE")
        target = Path(tmp) / "copied.wav"
        assert _copy_generated_wav({"files": [str(staged)]}, target) is True
        assert target.read_bytes().startswith(b"RIFF")

        for category, tool in MCP_TOOL_FOR_CATEGORY.items():
            args = _mcp_arguments(tool, "cinematic ambient loop", category, 8.0, Path(tmp) / "out.wav", -16.0)
            assert isinstance(args, dict) and args

        # B6: each SFX kind must reach TCS as a distinct category, not the
        # "ui_click" fallback the "sfx" family literal used to produce.
        ui_kinds = ("tap", "swipe", "confirm", "back", "error", "unlock")
        seen_categories = set()
        for kind in ui_kinds:
            args = _mcp_arguments(
                "forge_game_sfx_batch", f"crisp mobile UI {kind} sound effect",
                "sfx", 0.15, Path(tmp) / "out.wav", -16.0, kind=kind,
            )
            assert args["category"] == SFX_CATEGORIES[kind], (kind, args["category"])
            assert args["prefix"] == kind, (kind, args["prefix"])
            seen_categories.add(args["category"])
        assert len(seen_categories) == len(ui_kinds)
        # Unknown kinds keep the "ui_click" fallback.
        args = _mcp_arguments(
            "forge_game_sfx_batch", "mystery sound", "sfx", 0.15, Path(tmp) / "out.wav", -16.0, kind="mystery",
        )
        assert args["category"] == "ui_click"
    return {
        "status": "ok",
        "self_test": "passed",
        "transports": ["tcs_daw_ipc", "tcs_mcp_http", "tcs_mcp_stdio", "tcs_rest"],
        "env_vars": ["TCS_DAW_HOST", "TCS_DAW_PORT", "TCS_API_URL", "TCS_MCP_URL", "TCS_MCP_CMD", "TCS_MCP_TOOL", "TCS_RENDER_ENDPOINT"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Toxic Creationz Studio MCP + IPC + REST audio bridge.")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
        return 0
    print(json.dumps(probe_tcs(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
