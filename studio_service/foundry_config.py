# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
import warnings


def _env_int(env_name: str, default: int) -> int:
    """Parse an int env var without crashing import on garbage (M44).

    A bad value warns and falls back to the default — importing the
    config module must never fail because of a typo in the env.
    """
    raw = os.environ.get(env_name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        warnings.warn(f"{env_name}={raw!r} is not an integer; using default {default}")
        return default


def _env_float(env_name: str, default: float) -> float:
    """Parse a float env var without crashing import on garbage (M44)."""
    raw = os.environ.get(env_name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        warnings.warn(f"{env_name}={raw!r} is not a number; using default {default}")
        return default


def _platform_default(env_name: str, windows: str) -> str:
    """Portable default for a path setting (G2).

    The env var wins when set; otherwise Windows keeps its historical
    default and POSIX gets "" (not configured). A ``C:\\``/``D:\\``
    default on Linux points nowhere and fails silently — the forge
    would report the path missing (or, worse, ``Path("").exists()``
    is True, so an empty path must never be probed directly).
    An empty value means "not configured": check_environment()
    warns about it instead of silently skipping the feature.
    """
    if env_name in os.environ:
        return os.environ[env_name]
    return windows if os.name == "nt" else ""


@dataclass(frozen=True)
class FoundryConfig:
    # NOTE (M44/P42): VENV_HUB_DIR and OLLAMA_MODELS were deleted —
    # nothing in the forge ever loaded a venv or a model from them;
    # they were only existence-checked and dumped. Setting them has
    # no effect. Ollama serves models over HTTP; the forge runs in
    # its own venv.
    ollama_url: str = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:11450")
    ollama_model: str = os.environ.get("LOCAL_LLM_MODEL", "qwen3.5:4b")
    # Ollama runtime options (M29): one place for every forge LLM call.
    # num_ctx 4096 is the 4K context budget (handbook Pack 3 §3.3);
    # num_predict caps a rambling small model; seed makes plans
    # reproducible for a fixed brief. All env-overridable.
    ollama_num_ctx: int = _env_int("OLLAMA_NUM_CTX", 4096)
    ollama_num_predict: int = _env_int("OLLAMA_NUM_PREDICT", 512)
    ollama_seed: int = _env_int("OLLAMA_SEED", 42)
    ollama_temperature: float = _env_float("OLLAMA_TEMPERATURE", 0.25)
    ollama_top_p: float = _env_float("OLLAMA_TOP_P", 0.9)
    ollama_keep_alive: str = os.environ.get("OLLAMA_KEEP_ALIVE", "5m")
    # Max brief characters sent to the LLM in one prompt (M29). A brief
    # longer than this is truncated to the budget instead of overflowing
    # the context window and failing silently into fallback.
    ollama_max_brief_chars: int = _env_int("OLLAMA_MAX_BRIEF_CHARS", 8000)
    tcs_repo_dir: str = _platform_default("TCS_REPO_DIR", r"C:\Toxic Creationz Studio")
    tcs_api_url: str = os.environ.get("TCS_API_URL", "http://127.0.0.1:8000")
    # DAW native IPC address (M44): lives in the config now, not in
    # import-time module globals — _daw_rpc reads these from its cfg.
    tcs_daw_host: str = os.environ.get("TCS_DAW_HOST", "127.0.0.1")
    tcs_daw_port: int = _env_int("TCS_DAW_PORT", 9450)
    comfyui_url: str = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
    image_backend: str = os.environ.get("IMAGE_BACKEND", "auto")
    vault_api_host: str = os.environ.get("VAULT_API_HOST", "127.0.0.1")
    vault_api_port: int = _env_int("VAULT_API_PORT", 8787)
    # Opt-in REST API key (M21/P32): when set, /api/v1/* requires
    # `X-Vault-API-Key: <key>` or `Authorization: Bearer <key>`.
    # Empty (the default) means localhost-only, no auth — the server
    # must never be bound to 0.0.0.0 without a key (main() warns).
    vault_api_key: str = os.environ.get("VAULT_API_KEY", "")


def _probe_http(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _environment_service_urls(c: FoundryConfig) -> dict[str, str]:
    """The three liveness URLs check_environment() probes (R12/M7).

    Extracted so forge_status can submit the same probes to one
    thread pool instead of running them sequentially here.
    """
    return {
        "ollama_11450_online": f"{c.ollama_url.rstrip('/')}/api/tags",
        "tcs_api_online": f"{c.tcs_api_url.rstrip('/')}/health",
        "comfyui_online": f"{c.comfyui_url.rstrip('/')}/system_stats",
    }


def _environment_paths_warnings(c: FoundryConfig) -> tuple[dict, list]:
    """Local path checks + config warnings (R12/M7) — no network.

    Extracted so forge_status can assemble paths/warnings without
    running the service probes (which it now runs concurrently).
    """
    # Guard the empty string: Path("").exists() is True (it is "."),
    # so an unconfigured path must be checked as False, not probed.
    paths = {
        "tcs_repo_exists": bool(c.tcs_repo_dir) and Path(c.tcs_repo_dir).exists(),
    }
    # Warn instead of failing silently (G2): a missing path used to
    # surface only as a False boolean the caller had to notice.
    # Warning strings carry no paths, so forge_status may surface
    # them on the unauthenticated status endpoint (M21/P32).
    warnings = []
    for field, env_name, exists in (
        ("tcs_repo_dir", "TCS_REPO_DIR", paths["tcs_repo_exists"]),
    ):
        if not getattr(c, field):
            warnings.append(f"{field} is not configured ({env_name} unset; no default on this platform)")
        elif not exists:
            warnings.append(f"{field} does not exist (set {env_name} to a real directory)")
    return paths, warnings


def check_environment(cfg: FoundryConfig | None = None) -> dict:
    c = cfg or FoundryConfig()
    paths, warnings = _environment_paths_warnings(c)
    return {
        "config": asdict(c),
        "paths": paths,
        "warnings": warnings,
        "services": {key: _probe_http(url) for key, url in _environment_service_urls(c).items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Asset Foundry local config and live services.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        env = check_environment()
        print(json.dumps(env, indent=2))
        for warning in env["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
        return 0
    print(json.dumps(asdict(FoundryConfig()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
