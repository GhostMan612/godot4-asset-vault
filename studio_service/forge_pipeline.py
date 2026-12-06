# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""One-call autonomous asset forge pipeline.

A brief goes in; a complete Godot-ready asset pack comes out:

    plan (Ollama) -> sprites -> backgrounds -> splash -> UI -> audio -> Play Store bundle -> ZIP + manifest

Every stage writes into a vault-owned output directory so a consuming repo
never gets its own working tree polluted with generated artifacts.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))

from studio_service.path_sandbox import resolve_vault_root

ROOT = resolve_vault_root(_CODE_ROOT)

from studio_service.android_apk_bundle import (
    generate_android_apk_package,
    synthesize_bgm_loop,
    synthesize_ui_sfx,
)
from dataclasses import asdict

from studio_service.foundry_config import (
    FoundryConfig,
    _environment_paths_warnings,
    _environment_service_urls,
    _probe_http,
)
from studio_service.image_utils import slugify
from studio_service.path_sandbox import clamp_pack_list
from studio_service.image_forge import (
    _backend_available,
    choose_backend,
    forge_backgrounds,
    forge_splash_screens,
    forge_sprite_package,
    forge_ui_kit,
    plan_assets,
    resolve_output,
    sha256_of,
)
from studio_service.tcs_audio_bridge import (
    AUDIO_SOURCES,
    _probe_tcs_daw_ipc,
    _probe_tcs_mcp,
    _probe_tcs_rest,
    tcs_generate_pack,
)

DEFAULT_SFX = ("tap", "swipe", "confirm", "back", "error", "unlock")
DEFAULT_BGM = ("title_theme", "menu_ambient", "gameplay_bgm")

# R11 (m12): entries whose bytes are already compressed gain nothing from
# DEFLATE and only burn zlib CPU — PNGs carry their own zlib stream, the
# Play Store bundle is itself a DEFLATED ZIP, and the synthesized WAVs
# deflate to only ~94% here. Store them instead. Measured 6 Dec 2026 on
# the 31 MB procedural pack (median of 3 ZIP-only reps, same out_dir):
# all-DEFLATED 11.42 s / 32,755,634 B; STORED .png/.wav/.zip 0.97 s /
# 32,935,781 B — wall time -91.5%, size +0.55% (limit <5%).
ZIP_STORED_SUFFIXES = frozenset({".png", ".wav", ".zip"})

# R24 (m4): response-size discipline for forge_full_package. The MCP
# response defaults to a summary; the full artifact array is opt-in via
# include_artifacts and paginated per the Track 12 amendment (Pack 6
# shape): at most this many rows per page, with total_matches and a
# next_offset cursor for the following page.
FORGE_ARTIFACT_PAGE_SIZE = 50
FORGE_SUMMARY_MAX_BYTES = 16 * 1024

# W1: forge outputs carry a standalone SHA256SUMS.txt (standard
# two-column format, verifiable with `sha256sum -c`) plus a VERSION.txt,
# and the manifest records the vault version, the git SHA, and the
# license. W1a (Track 11 amendment): the manifest's top-level license is
# `MIT AND CC0-1.0` (MIT for code/shaders, CC0-1.0 for art/audio, per the
# repo LICENSE header). Every file in a forge pack is generated asset
# content — no vault source code ships in the pack — so the known
# per-file license is CC0-1.0.
FORGE_LICENSE = "MIT AND CC0-1.0"
FORGE_ARTIFACT_LICENSE = "CC0-1.0"


def _vault_version() -> str:
    """Vault version from pyproject.toml (``[project].version``).

    Falls back to ``"unknown"`` when the file is missing or unparsable
    so a forge run never fails on version lookup. The version source is
    pyproject.toml per W1 — note it currently reads 0.1.0 while the
    latest git tag is v0.3.1; reconciling the two is a maintainer call,
    not this plan's.
    """
    try:
        with (ROOT / "pyproject.toml").open("rb") as f:
            return str(tomllib.load(f)["project"]["version"])
    except Exception:
        return "unknown"


def _git_sha() -> str:
    """Full HEAD commit SHA, or ``"unknown"`` when git is unavailable."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_CODE_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
        sha = proc.stdout.strip()
        return sha if proc.returncode == 0 and sha else "unknown"
    except Exception:
        return "unknown"


def _public_config(cfg: FoundryConfig) -> dict:
    """The forge_status config block, with secrets and local paths
    stripped (M21/P32).

    Local-path fields become ``<field>_exists`` booleans; service URLs
    are dropped (liveness lives in the ``services`` block); the API
    key is reported only as whether one is set — never its value.
    """
    raw = asdict(cfg)
    out: dict = {}
    for key, value in raw.items():
        if key in ("tcs_repo_dir",):
            # Guard the empty string: Path("").exists() is True.
            out[f"{key}_exists"] = bool(value) and Path(value).exists()
        elif key in ("ollama_url", "tcs_api_url", "comfyui_url"):
            continue
        elif key == "vault_api_key":
            out["vault_api_key_set"] = bool(value)
        else:
            out[key] = value
    return out


# R12 (M7): the 7 peer probes behind forge_status run concurrently in
# one pool with an overall deadline. Per-probe timeouts are unchanged
# (env probes 2 s, TCS probes 3 s, ComfyUI backend probe 2 s); the
# deadline only caps a probe that hangs past its own timeout (e.g. a
# DNS stall, which urlopen's timeout does not bound). A probe still
# running at the deadline reports offline; its worker is a daemon
# thread and dies on its own per-probe timeout. Sequential worst case
# was ~17-19 s against black-holing peers (audit: 17.17 s); concurrent
# worst case is the slowest per-probe timeout, ~3 s.
FORGE_STATUS_PROBE_DEADLINE_S = 4.0
FORGE_STATUS_PROBE_WORKERS = 7


def _probe_result(future, default):
    """A finished probe's value, or ``default`` when it missed the deadline or raised."""
    if not future.done():
        return default
    try:
        return future.result()
    except Exception:
        return default


def forge_status(cfg: FoundryConfig | None = None) -> dict:
    """Report forge readiness: live services and available backends.

    No local paths are disclosed (M21/P32): the unauthenticated
    status endpoint must not leak install paths or service URLs.

    R12 (M7): the 7 peer probes — 3 environment services, 3 TCS
    surfaces, ComfyUI backend — run concurrently in one pool under
    an overall ~4 s deadline, with each probe's existing per-probe
    timeout kept. Response shape is unchanged from the sequential
    version; ``check_environment``/``probe_tcs`` keep their
    standalone sequential behavior for their other callers.
    """
    c = cfg or FoundryConfig()
    paths, warnings = _environment_paths_warnings(c)
    urls = _environment_service_urls(c)
    # One entry per probe: (result key, callable, offline default).
    # ComfyUI is probed exactly once: the backend-availability result
    # feeds both image_backends["comfyui"] and choose_backend, where
    # the sequential version probed it twice.
    tasks = [
        ("ollama_11450_online", lambda: _probe_http(urls["ollama_11450_online"]), False),
        ("tcs_api_online", lambda: _probe_http(urls["tcs_api_online"]), False),
        ("comfyui_online", lambda: _probe_http(urls["comfyui_online"]), False),
        ("tcs_mcp_online", lambda: _probe_tcs_mcp(c)[0], False),
        ("tcs_daw_ipc_online", lambda: _probe_tcs_daw_ipc(c), False),
        ("tcs_rest_online", lambda: _probe_tcs_rest(c), False),
        ("comfyui_backend", lambda: _backend_available("comfyui", c), False),
    ]
    # No `with` block: exiting it would shutdown(wait=True) and block
    # on a straggler past the deadline, defeating the deadline.
    pool = ThreadPoolExecutor(max_workers=FORGE_STATUS_PROBE_WORKERS)
    try:
        futures = {key: pool.submit(fn) for key, fn, _ in tasks}
        wait(list(futures.values()), timeout=FORGE_STATUS_PROBE_DEADLINE_S)
        results = {key: _probe_result(futures[key], default) for key, _, default in tasks}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    backends = {
        name: (results["comfyui_backend"] if name == "comfyui" else _backend_available(name, c))
        for name in ("comfyui", "api", "diffusers", "procedural")
    }
    return {
        "status": "ok",
        "config": _public_config(c),
        "paths": paths,
        "warnings": warnings,
        "services": {
            "ollama_11450_online": results["ollama_11450_online"],
            "tcs_api_online": results["tcs_api_online"],
            "comfyui_online": results["comfyui_online"],
        },
        "tcs": {
            "daw_ipc_online": results["tcs_daw_ipc_online"],
            "rest_online": results["tcs_rest_online"],
            "mcp_online": results["tcs_mcp_online"],
        },
        "image_backends": backends,
        "image_backend_selected": choose_backend("auto", c, available=backends),
        "audio_sources": list(AUDIO_SOURCES),
    }


def forge_plan(brief: str, app_name: str = "SovereignApp", genre: str = "tactical", cfg: FoundryConfig | None = None) -> dict:
    c = cfg or FoundryConfig()
    plan = plan_assets(brief, app_name, genre, cfg=c)
    # m18/P45: this is a count of planned DELIVERABLES, not files.
    # forge_full builds at most the first 4 sprites, every planned
    # background/splash/UI item, the default SFX + BGM tracks, and —
    # under the forge_full defaults — the forge manifest, the ZIP, and
    # the Play Store package. It never equals manifest["artifact_count"]:
    # that counts files on disk, and one plan item yields many files
    # (a sprite package alone is sheet + normal + spec + frames + .tres
    # + manifest). The old formula omitted the manifest, the ZIP, and
    # the Play Store package, and counted uncapped sprites.
    planned = (
        min(len(plan["sprites"]), 4)
        + len(plan["backgrounds"])
        + len(plan["splash"])
        + len(plan["ui"])
        + len(DEFAULT_SFX)
        + len(DEFAULT_BGM)
        + 3  # forge manifest + ZIP + Play Store package
    )
    return {"status": "ok", "plan": plan, "planned_asset_count": planned}


# M14: an AudioStreamRandomizer has no bus property — the bus lives on the
# AudioStreamPlayer that plays it (the showcase sets player.bus from the
# cue record). The forge therefore records the bus per stream in the
# manifest, and the player side reads it from there.
UI_SFX_KINDS = frozenset(DEFAULT_SFX)
RANDOMIZER_PITCH = 1.12


def _write_audio_randomizer(path: Path, wav_relative: str, pitch: float = RANDOMIZER_PITCH) -> None:
    """Write an AudioStreamRandomizer .tres wrapping one WAV.

    ``wav_relative`` is the WAV path relative to the .tres file (forge
    outputs use relative paths, P22). ``pitch`` is Godot's random_pitch:
    each play varies the pitch by up to ±(pitch - 1), so 1.12 gives a
    ±12% variation that keeps UI blips from sounding machine-identical.
    """
    text = (
        '[gd_resource type="AudioStreamRandomizer" load_steps=2 format=3]\n'
        "\n"
        f'[ext_resource type="AudioStreamWAV" path="{wav_relative}" id="1_wav"]\n'
        "\n"
        "[resource]\n"
        f"random_pitch = {pitch}\n"
        'streams = Array[AudioStream]([ExtResource("1_wav")])\n'
    )
    path.write_text(text, encoding="utf-8")


def forge_audio_pack(
    brief: str,
    output_root: str | Path | None = None,
    sfx_kinds: list[str] | None = None,
    bgm_tracks: list[str] | None = None,
    cfg: FoundryConfig | None = None,
) -> dict:
    """Generate a mastered SFX + BGM pack through TCS with NumPy fallback."""
    c = cfg or FoundryConfig()
    out_dir = resolve_output(output_root, "forge_audio")
    sfx_dir = out_dir / "sfx"
    bgm_dir = out_dir / "bgm"
    res_dir = out_dir / "resources"
    sfx_dir.mkdir(parents=True, exist_ok=True)
    bgm_dir.mkdir(parents=True, exist_ok=True)
    res_dir.mkdir(parents=True, exist_ok=True)

    # Caller-controlled pack lists are clamped to their first 32 entries
    # (m3 / R18, silent clamp like the other path_sandbox clamps): a
    # 500-kind pack forges 32 kinds instead of rendering 500 WAVs.
    sfx_kinds = clamp_pack_list(sfx_kinds or list(DEFAULT_SFX))
    bgm_tracks = clamp_pack_list(bgm_tracks or list(DEFAULT_BGM))

    sfx_records = [
        synthesize_ui_sfx(kind, sfx_dir / f"ui_{kind}.wav", cfg=c)
        for kind in sfx_kinds
    ]
    bgm_records = [
        synthesize_bgm_loop(track, bgm_dir / f"{track}.wav", duration_s=8.0, cfg=c)
        for track in bgm_tracks
    ]
    # M14: one AudioStreamRandomizer per SFX cue, on its named bus. The
    # forge's default SFX are all UI sounds (ui_tap, ui_confirm, ...), so
    # they route to the UI bus; a caller-supplied non-UI kind routes to
    # SFX. BGM loops get no randomizer — random pitch on a loop breaks
    # its timing and tonality — they route to Music as plain streams.
    randomizers = []
    for rec in sfx_records:
        kind = rec["kind"]
        bus = "UI" if kind in UI_SFX_KINDS else "SFX"
        wav_path = Path(rec["path"])
        rand_path = res_dir / f"ui_{kind}_randomizer.tres"
        _write_audio_randomizer(rand_path, os.path.relpath(wav_path, res_dir).replace(os.sep, "/"))
        rec["bus"] = bus
        rec["randomizer"] = str(rand_path)
        randomizers.append(
            {
                "kind": kind,
                "bus": bus,
                "path": str(rand_path),
                "stream": str(wav_path),
                "random_pitch": RANDOMIZER_PITCH,
            }
        )
    for rec in bgm_records:
        rec["bus"] = "Music"
    manifest = {
        "status": "ok",
        "brief": brief,
        "output_dir": str(out_dir),
        "sfx": sfx_records,
        "bgm": bgm_records,
        "randomizers": randomizers,
        "engines": sorted({r["engine"] for r in sfx_records + bgm_records}),
        "tcs_pack": tcs_generate_pack(out_dir / "tcs_export", cfg=c),
    }
    (out_dir / "pack_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["sfx_count"] = len(sfx_records)
    manifest["bgm_count"] = len(bgm_records)
    return manifest


def _collect_artifacts(
    stage: Path,
    self_name: str = "forge_manifest.json",
    exclude: set[str] | frozenset[str] | None = None,
) -> list[dict]:
    # Manifest self-hash rule (M19): a manifest cannot record a hash of
    # itself — writing the entry changes the file being hashed, so the
    # recorded sha256 (and bytes) could never match the file on disk. The
    # manifest's own entry is therefore listed with "self": true and no
    # sha256/bytes; verifiers must skip hash-checking that entry. Every
    # other entry carries a sha256 that verifies against the file on disk.
    # The same rule applies to the sprite pack_manifest.json in image_forge.
    # W1: the same exclusion covers SHA256SUMS.txt (via `exclude`) — a
    # checksums file cannot hash itself, and without the exclusion a
    # re-forge into the same dir would collect the previous run's stale
    # SHA256SUMS.txt, then record a hash the new write immediately
    # invalidates, breaking `sha256sum -c` on the re-forged pack.
    excluded = frozenset(exclude or ())
    artifacts: list[dict] = []
    for fp in sorted(stage.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(stage).as_posix()
        if rel in excluded:
            continue
        if rel == self_name:
            artifacts.append({"path": rel, "self": True})
        else:
            artifacts.append(
                {
                    "path": rel,
                    "bytes": fp.stat().st_size,
                    "sha256": sha256_of(fp),
                    # W1a: forge-generated files are asset content, so
                    # the known per-file license is CC0-1.0. The self
                    # entry carries no license — its exact shape
                    # ({"path", "self"}) is pinned by the M19 tests.
                    "license": FORGE_ARTIFACT_LICENSE,
                }
            )
    return artifacts


def _paginate_artifacts(
    artifacts: list[dict],
    offset: int,
    page_size: int = FORGE_ARTIFACT_PAGE_SIZE,
) -> tuple[list[dict], int, int | None]:
    """Pack 6 pagination shape (R24 amendment): one page of at most
    ``page_size`` rows, the total match count, and a ``next_offset`` cursor
    for the following page (``None`` when this page is the last). A
    negative offset clamps to 0; an offset past the end yields an empty
    page with no next cursor."""
    total = len(artifacts)
    start = max(0, int(offset))
    page = artifacts[start : start + page_size]
    end = start + len(page)
    next_offset = end if end < total else None
    return page, total, next_offset


def _summary_response(manifest: dict, manifest_path: Path) -> dict:
    """R24 default MCP response: every manifest field except the
    (potentially huge) ``artifacts`` array, plus the on-disk path of the
    full manifest. The full manifest — artifacts array included — is
    still written to ``forge_manifest.json`` unchanged; callers that need
    the array read it from disk or opt in with ``include_artifacts``."""
    summary = {k: v for k, v in manifest.items() if k != "artifacts"}
    summary["manifest_path"] = str(manifest_path)
    return summary


def forge_full_package(
    brief: str,
    app_name: str = "SovereignApp",
    package_id: str = "com.sovereign.app",
    genre: str = "tactical",
    output_root: str | Path | None = None,
    backend: str = "auto",
    seed: int | None = None,
    include_play_store: bool = True,
    include_artifacts: bool = False,
    artifact_offset: int = 0,
    cfg: FoundryConfig | None = None,
) -> dict:
    """Brief -> complete asset forge pack (images, audio, Play Store, ZIP).

    R24: the returned dict is a summary by default (counts, ``zip_path``,
    ``zip_sha256``, ``output_dir`` — everything except the ``artifacts``
    array; under 16 KB), while the full manifest is still written to
    ``forge_manifest.json`` on disk unchanged. Pass
    ``include_artifacts=True`` to restore the artifact array, paginated
    at most 50 rows per page with ``total_matches`` and a ``next_offset``
    cursor; ``artifact_offset`` selects the page.

    W1: the output dir also carries ``SHA256SUMS.txt`` (standard
    two-column format, one line per artifact plus a line for the ZIP)
    and ``VERSION.txt`` (pyproject version + HEAD SHA), and the manifest
    records ``version``, ``git_sha``, and ``license`` (W1a).
    """
    c = cfg or FoundryConfig()
    slug = slugify(app_name)
    out_dir = resolve_output(output_root, f"{slug}_forge_pack")
    out_dir.mkdir(parents=True, exist_ok=True)
    final_seed = int(seed) if seed is not None else int.from_bytes(
        hashlib.sha256(brief.encode("utf-8")).digest()[:4], "big"
    )

    plan = plan_assets(brief, app_name, genre, cfg=c)
    palette = plan["palette"]

    sprites = [
        forge_sprite_package(
            brief=f"{brief} | {item.get('prompt', item['name'])}",
            name=item["name"],
            # B4: one output dir per sprite. Sharing out_dir / "sprites"
            # made every sprite write the same pack_manifest.json and the
            # same raw/sprites/resources files, so only the last survived.
            # Plan names are already slugified by plan_assets, so this
            # matches the slug forge_sprite_package derives from `name`.
            output_root=out_dir / "sprites" / slugify(item["name"]),
            backend=backend,
            seed=final_seed + i,
            palette=palette,
            cfg=c,
        )
        for i, item in enumerate(plan["sprites"][:4])
    ]

    backgrounds = forge_backgrounds(
        brief,
        output_root=out_dir / "backgrounds",
        backend=backend,
        seed=final_seed + 100,
        palette=palette,
        cfg=c,
        specs=[
            {"name": item["name"], "prompt": item["prompt"], "width": item["width"], "height": item["height"]}
            for item in plan["backgrounds"]
        ],
    )
    splash = forge_splash_screens(
        brief, output_root=out_dir / "splash", backend=backend, seed=final_seed + 200, palette=palette, cfg=c
    )
    ui = forge_ui_kit(brief, output_root=out_dir / "ui", backend=backend, seed=final_seed + 300, palette=palette, cfg=c)
    audio = forge_audio_pack(brief, output_root=out_dir / "audio", cfg=c)

    play_store = None
    if include_play_store:
        play_store = generate_android_apk_package(
            app_name=app_name,
            package_id=package_id,
            genre=genre,
            brief=brief,
            output_dir=out_dir / "android",
            cfg=c,
            palette=palette,
        )

    manifest = {
        "status": "ok",
        "forge": "godot4-asset-vault",
        "version": _vault_version(),
        "git_sha": _git_sha(),
        "license": FORGE_LICENSE,
        "app_name": app_name,
        "package_id": package_id,
        "genre": genre,
        "brief": brief,
        "seed": final_seed,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "plan_source": plan["source"],
        "palette": palette,
        "sprite_count": len(sprites),
        "sprites": [{"name": s["name"], "image_source": s["image_source"], "file_count": s["file_count"]} for s in sprites],
        "backgrounds": [{"name": b["name"], "source": b["source"]} for b in backgrounds["backgrounds"]],
        "splash": [{"name": s["name"], "source": s["source"]} for s in splash["splash"]],
        "ui_count": len(ui["ui"]),
        "audio_engines": audio["engines"],
        "audio_sfx_count": audio["sfx_count"],
        "audio_bgm_count": audio["bgm_count"],
        "play_store": play_store,
        "output_dir": str(out_dir),
    }
    manifest_path = out_dir / "forge_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # W1: VERSION.txt lands before the ZIP is built, so the bundle
    # carries it and the artifact collector hashes it. Content is the
    # exact SemVer from pyproject.toml plus the full HEAD SHA (Pack 1
    # staging layout). A stale SHA256SUMS.txt from a previous forge into
    # this dir is removed first, so the ZIP never carries the old run's
    # checksums (the fresh file is emitted after the ZIP is built).
    version_txt_path = out_dir / "VERSION.txt"
    version_txt_path.write_text(f"{manifest['version']}\n{manifest['git_sha']}\n", encoding="utf-8")
    (out_dir / "SHA256SUMS.txt").unlink(missing_ok=True)

    zip_path = out_dir.parent / f"{slug}_forge_pack.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(out_dir.rglob("*")):
            if fp.is_file():
                arcname = (Path(slug) / fp.relative_to(out_dir)).as_posix()
                # R11: already-compressed entries are stored, not deflated.
                if fp.suffix.lower() in ZIP_STORED_SUFFIXES:
                    zf.write(fp, arcname, compress_type=zipfile.ZIP_STORED)
                else:
                    zf.write(fp, arcname)

    artifacts = _collect_artifacts(out_dir, exclude={"SHA256SUMS.txt"})
    manifest["artifacts"] = artifacts
    manifest["artifact_count"] = len(artifacts)
    manifest["zip_path"] = str(zip_path)
    manifest["zip_sha256"] = sha256_of(zip_path)
    manifest["zip_size_mb"] = round(zip_path.stat().st_size / (1024 * 1024), 2)
    # W1: paths of the release artifacts W2 publishes alongside the ZIP.
    manifest["sha256sums_path"] = str(out_dir / "SHA256SUMS.txt")
    manifest["version_txt_path"] = str(version_txt_path)
    # R24: the on-disk manifest keeps its full shape (artifacts array
    # included) — only the returned MCP response is slimmed down.
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # W1: standalone checksums in the standard two-column format
    # (`<sha256>  <relative-path>`), one line per artifact from the
    # already-collected list — the manifest's self entry is excluded per
    # the M19 rule (it carries no hash), and SHA256SUMS.txt itself is
    # excluded for the same reason (it cannot hash itself). The ZIP
    # lives in out_dir.parent, so its line carries a `../` prefix and
    # `sha256sum -c SHA256SUMS.txt` run from the output dir verifies
    # every line, ZIP included.
    sha256sums_path = out_dir / "SHA256SUMS.txt"
    sums_lines = [f"{entry['sha256']}  {entry['path']}" for entry in artifacts if "sha256" in entry]
    sums_lines.append(f"{manifest['zip_sha256']}  ../{zip_path.name}")
    sha256sums_path.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")
    if include_artifacts:
        page, total_matches, next_offset = _paginate_artifacts(artifacts, artifact_offset)
        response = dict(manifest)
        response["artifacts"] = page
        response["artifact_offset"] = max(0, int(artifact_offset))
        response["artifact_page_size"] = FORGE_ARTIFACT_PAGE_SIZE
        response["total_matches"] = total_matches
        response["next_offset"] = next_offset
        return response
    return _summary_response(manifest, manifest_path)


def run_self_test() -> dict:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="forge_pipeline_selftest_", dir=ROOT) as tmp:
        cfg = FoundryConfig()
        status = forge_status(cfg)
        assert status["status"] == "ok" and status["image_backends"]["procedural"]
        plan = forge_plan("self test tactical game", "SelfTest", "tactical", cfg=cfg)
        assert plan["planned_asset_count"] >= 10
        audio = forge_audio_pack("self test", output_root=tmp, sfx_kinds=["tap"], bgm_tracks=["title_theme"], cfg=cfg)
        assert audio["sfx_count"] == 1 and audio["bgm_count"] == 1
        res = forge_full_package(
            "self test gothic tactical game",
            app_name="SelfTestForge",
            package_id="com.sovereign.selftestforge",
            genre="gothic tactical",
            output_root=tmp,
            backend="procedural",
            seed=11,
            cfg=cfg,
        )
        assert res["status"] == "ok"
        # B3: the bundle maker produces listing assets only — no AAB, no
        # zipalign, no manifest, no signing — so the flag must be False
        # with a reasons list naming each missing item (P44 owns the real
        # Android export). Assert the checklist shape, not a True flag.
        compliance = res["play_store"]["play_store_compliance"]
        assert res["play_store"]["play_store_compliant"] is False
        assert compliance["play_store_compliant"] is False
        assert compliance["reasons"], "expected non-empty noncompliance reasons"
        for needle in ("AAB", "zipalign", "AndroidManifest", "signing"):
            assert any(needle in r for r in compliance["reasons"]), f"reason missing: {needle}"
        assert {c["item"] for c in compliance["checks"]} == {
            "aab_present",
            "zipalign_16kb_verified",
            "android_manifest_present",
            "signing_configured",
            "store_listing_assets_valid",
            "tablet_screenshots_current_guidance",
        }
        assert res["artifact_count"] >= 30
        assert Path(res["zip_path"]).is_file()
        # W1: release artifacts ride along on every forge run.
        assert res["license"] == "MIT AND CC0-1.0"
        assert (Path(res["output_dir"]) / "SHA256SUMS.txt").is_file()
        assert (Path(res["output_dir"]) / "VERSION.txt").is_file()
    return {
        "status": "ok",
        "self_test": "passed",
        "stages": ["plan", "sprites", "backgrounds", "splash", "ui", "audio", "play_store", "zip", "manifest"],
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Autonomous Godot asset forge pipeline.")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--brief", default="")
    parser.add_argument("--app", default="SovereignApp")
    parser.add_argument("--package-id", default="com.sovereign.app")
    parser.add_argument("--genre", default="tactical")
    parser.add_argument("--backend", default="auto")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
        return 0
    if args.status:
        print(json.dumps(forge_status(), indent=2))
        return 0
    if not args.brief:
        parser.error("Provide --brief, --status or --self-test")
        return 2
    result = forge_full_package(
        args.brief,
        app_name=args.app,
        package_id=args.package_id,
        genre=args.genre,
        output_root=args.output,
        backend=args.backend,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
