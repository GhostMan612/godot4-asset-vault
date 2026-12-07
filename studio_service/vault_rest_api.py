# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

from __future__ import annotations

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import urllib.parse

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build.
_CODE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_CODE_ROOT))

from studio_service.path_sandbox import resolve_vault_root, sandboxed_path

ROOT = resolve_vault_root(_CODE_ROOT)

from studio_service.android_apk_bundle import (
    BUNDLES_DIR,
    generate_android_apk_package,
    generate_background_asset,
    synthesize_bgm_loop,
    synthesize_ui_sfx,
)
from studio_service.forge_pipeline import forge_audio_pack, forge_full_package, forge_status
from studio_service.foundry_config import FoundryConfig
from studio_service.image_utils import slugify
from studio_service.image_forge import forge_backgrounds, forge_splash_screens, forge_sprite_package, forge_ui_kit

# Max JSON request body: forge calls are small; anything bigger is a
# mistake or an abuse attempt (m22). Oversize bodies get 413.
MAX_BODY_BYTES = 1_048_576

# Streaming chunk for _send_file (R9/m8): file downloads are served in
# 64 KiB chunks so a ~30 MB bundle costs ~64 KiB of server memory,
# not the whole file.
SEND_CHUNK_SIZE = 64 * 1024

# A2: static product banner — the stdlib default (BaseHTTP/0.6
# Python/x.y.z) advertises the exact Python patch version on every
# response; version_string() returns this instead (no Python token).
SERVER_BANNER = "godot4-asset-vault-forge"


class RequestBodyTooLarge(ValueError):
    """Raised when Content-Length exceeds MAX_BODY_BYTES."""


def _download_url(out_path: Path) -> str | None:
    """Download URL for a file under BUNDLES_DIR, else None.

    Files written to a caller-supplied output_dir outside the bundles
    dir cannot be served by /api/v1/bundles/<name>, so no URL is
    advertised for them (m20).
    """
    try:
        out_path.resolve().relative_to(BUNDLES_DIR.resolve())
    except ValueError:
        return None
    return f"/api/v1/bundles/{out_path.name}"


class VaultAPIHandler(BaseHTTPRequestHandler):
    # Set by main(): the configured VAULT_API_KEY ("" = no auth).
    api_key: str = ""

    def version_string(self) -> str:
        # A2: suppress the stdlib Server banner — no Python version
        # leaks on any response (the default is
        # "BaseHTTP/0.6 Python/3.12.3").
        return SERVER_BANNER

    def _send_security_headers(self) -> None:
        # A2: X-Content-Type-Options: nosniff on every response —
        # callers must not sniff a JSON/file body as another type.
        self.send_header("X-Content-Type-Options", "nosniff")

    def _require_auth(self) -> bool:
        """Opt-in API key (M21/P32): when a key is configured, /api/v1/*
        requires `X-Vault-API-Key: <key>` or `Authorization: Bearer
        <key>`. /health stays open for liveness probes. Returns True
        when the request may proceed."""
        if not self.api_key:
            return True
        if self.path == "/health" or self.path.startswith("/health?"):
            return True
        header = (self.headers.get("X-Vault-API-Key") or "").strip()
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            auth = auth[7:].strip()
        if hmac.compare_digest(
            header.encode("utf-8"), self.api_key.encode("utf-8")
        ) or hmac.compare_digest(
            auth.encode("utf-8"), self.api_key.encode("utf-8")
        ):
            return True
        self._send_json(401, {"status": "error", "error": "unauthorized"})
        return False

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, file_path: Path, content_type: str) -> None:
        # R9 (m8): stream the file in 64 KiB chunks instead of
        # read_bytes()ing the whole file into memory — a ~30 MB bundle
        # download used to add ~30 MB to the server's peak RSS.
        size = file_path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
        self.send_header("Content-Length", str(size))
        self._send_security_headers()
        self.end_headers()
        with file_path.open("rb") as fh:
            while True:
                chunk = fh.read(SEND_CHUNK_SIZE)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _read_json_body(self) -> dict:
        """Read the request body as a JSON object (M31).

        Malformed JSON, a non-object body, or a garbage Content-Length
        raises ValueError, which do_POST maps to 422 — bad input is a
        client error, never a 500.
        """
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY_BYTES:
            raise RequestBodyTooLarge(
                f"request body is {length} bytes, over the {MAX_BODY_BYTES} byte cap"
            )
        if length <= 0:
            return {}
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("request body must be a JSON object")
        return data

    def do_GET(self) -> None:
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"status": "ok", "service": "godot4-asset-vault-forge"})
            return
        if parsed.path == "/api/v1/forge/status":
            self._send_json(200, forge_status())
            return
        if parsed.path.startswith("/api/v1/bundles/"):
            fname = Path(parsed.path).name
            target = (BUNDLES_DIR / fname).resolve()
            if target.is_relative_to(BUNDLES_DIR.resolve()) and target.is_file():
                ctype = "application/zip" if target.suffix == ".zip" else "application/octet-stream"
                self._send_file(target, ctype)
                return
            self._send_json(404, {"status": "error", "error": "bundle_not_found"})
            return
        self._send_json(404, {"status": "error", "error": "not_found"})

    def do_POST(self) -> None:
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            body = self._read_json_body()
        except RequestBodyTooLarge as exc:
            self._send_json(413, {"status": "error", "error": str(exc)})
            return
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            # Bad input is a client error (M31): 422, never 500.
            self._send_json(422, {"status": "error", "error": f"invalid request body: {exc}"})
            return
        try:
            if parsed.path == "/api/v1/android/apk-bundle":
                result = generate_android_apk_package(
                    app_name=body.get("app_name", "SovereignApp"),
                    package_id=body.get("package_id", "com.sovereign.app"),
                    genre=body.get("genre", "tactical"),
                    brief=body.get("brief", ""),
                    # m20: output_dir is honoured (sandboxed inside
                    # generate_android_apk_package); the download URL
                    # is only advertised when the zip lands under
                    # BUNDLES_DIR.
                    output_dir=body.get("output_dir"),
                )
                url = _download_url(Path(result["zip_path"]))
                if url is not None:
                    result["download_url"] = url
                if qs.get("download", ["false"])[0].lower() == "true":
                    self._send_file(Path(result["zip_path"]), "application/zip")
                    return
                self._send_json(200, result)
                return

            if parsed.path == "/api/v1/assets/background":
                slug = slugify(body.get("name", "custom_bg"))
                out_dir = (
                    sandboxed_path(str(body["output_dir"]), ROOT)
                    if body.get("output_dir")
                    else BUNDLES_DIR
                )
                out_path = out_dir / f"{slug}.png"
                res = generate_background_asset(
                    app_name=body.get("app_name", "SovereignApp"),
                    theme_prompt=body.get("prompt", "dark gothic archive"),
                    width=int(body.get("width", 1080)),
                    height=int(body.get("height", 1920)),
                    output_path=out_path,
                )
                url = _download_url(out_path)
                if url is not None:
                    res["download_url"] = url
                self._send_json(200, res)
                return

            if parsed.path == "/api/v1/assets/sfx":
                kind = body.get("kind", "tap")
                out_dir = (
                    sandboxed_path(str(body["output_dir"]), ROOT)
                    if body.get("output_dir")
                    else BUNDLES_DIR
                )
                out_path = out_dir / f"sfx_{slugify(kind)}.wav"
                res = synthesize_ui_sfx(kind, out_path)
                url = _download_url(out_path)
                if url is not None:
                    res["download_url"] = url
                self._send_json(200, res)
                return

            if parsed.path == "/api/v1/assets/bgm":
                track = body.get("track_type", "title_theme")
                dur = float(body.get("duration_s", 8.0))
                out_dir = (
                    sandboxed_path(str(body["output_dir"]), ROOT)
                    if body.get("output_dir")
                    else BUNDLES_DIR
                )
                out_path = out_dir / f"bgm_{slugify(track)}.wav"
                res = synthesize_bgm_loop(track, out_path, duration_s=dur)
                url = _download_url(out_path)
                if url is not None:
                    res["download_url"] = url
                self._send_json(200, res)
                return

            if parsed.path == "/api/v1/forge/sprite-package":
                self._send_json(200, forge_sprite_package(
                    brief=str(body.get("brief", "")),
                    name=str(body.get("name", "character")),
                    output_root=body.get("output_root"),
                    backend=str(body.get("backend", "auto")),
                    seed=body.get("seed"),
                ))
                return

            if parsed.path == "/api/v1/forge/backgrounds":
                self._send_json(200, forge_backgrounds(
                    brief=str(body.get("brief", "")),
                    output_root=body.get("output_root"),
                    backend=str(body.get("backend", "auto")),
                    seed=body.get("seed"),
                    specs=body.get("specs"),
                ))
                return

            if parsed.path == "/api/v1/forge/splash":
                self._send_json(200, forge_splash_screens(
                    brief=str(body.get("brief", "")),
                    output_root=body.get("output_root"),
                    backend=str(body.get("backend", "auto")),
                    seed=body.get("seed"),
                ))
                return

            if parsed.path == "/api/v1/forge/ui-kit":
                self._send_json(200, forge_ui_kit(
                    brief=str(body.get("brief", "")),
                    output_root=body.get("output_root"),
                    backend=str(body.get("backend", "auto")),
                    seed=body.get("seed"),
                ))
                return

            if parsed.path == "/api/v1/forge/audio-pack":
                self._send_json(200, forge_audio_pack(
                    brief=str(body.get("brief", "")),
                    output_root=body.get("output_root"),
                    sfx_kinds=body.get("sfx_kinds"),
                    bgm_tracks=body.get("bgm_tracks"),
                ))
                return

            if parsed.path == "/api/v1/forge/full-package":
                self._send_json(200, forge_full_package(
                    brief=str(body.get("brief", "")),
                    app_name=str(body.get("app_name", "SovereignApp")),
                    package_id=str(body.get("package_id", "com.sovereign.app")),
                    genre=str(body.get("genre", "tactical")),
                    output_root=body.get("output_root"),
                    backend=str(body.get("backend", "auto")),
                    seed=body.get("seed"),
                    include_play_store=bool(body.get("include_play_store", True)),
                ))
                return

            self._send_json(404, {"status": "error", "error": "not_found"})
        except (ValueError, TypeError) as exc:
            # Bad input anywhere in the handlers — width="abc",
            # duration_s="xx", seed="abc", cols="x" — is a 422 (M31),
            # not a 500. Genuine server failures keep the 500 below.
            self._send_json(422, {"status": "error", "error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"status": "error", "error": str(exc)})


def run_self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="vault_rest_selftest_", dir=ROOT) as tmp:
        res = generate_android_apk_package(
            app_name="SelfTestApp",
            package_id="com.sovereign.selftest",
            genre="gothic tactical",
            brief="Self-test Android Play Store bundle",
            output_dir=Path(tmp),
        )
        # B3: listing assets only — no AAB / zipalign / manifest / signing,
        # so the bundle is NOT Play Store compliant (P44 owns the real export).
        assert res["play_store_compliant"] is False
        assert res["play_store_compliance"]["reasons"], "expected non-empty noncompliance reasons"
        for needle in ("AAB", "zipalign", "AndroidManifest", "signing"):
            assert any(needle in r for r in res["play_store_compliance"]["reasons"]), f"reason missing: {needle}"
        assert res["file_count"] >= 35
        return {"status": "ok", "self_test": "passed", "bundle_files": res["file_count"], "size_mb": res["size_mb"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Godot4 Asset Vault REST Foundry Server.")
    # Host/port default from FoundryConfig (M21): the server used to
    # bind argparse defaults and never consult the config, so
    # VAULT_API_HOST/VAULT_API_PORT were dead knobs. CLI flags still
    # override the config when given.
    cfg = FoundryConfig()
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
        return 0

    host = args.host or cfg.vault_api_host
    port = args.port if args.port is not None else cfg.vault_api_port
    if host not in ("127.0.0.1", "localhost", "::1") and not cfg.vault_api_key:
        # Binding a LAN/wildcard address with no auth exposes an
        # unauthenticated arbitrary-write forge (M21): refuse to do
        # it silently.
        print(
            "WARNING: binding a non-localhost address with no VAULT_API_KEY "
            "set — the forge API will be unauthenticated on the LAN. "
            "Set VAULT_API_KEY or bind 127.0.0.1.",
            file=sys.stderr,
        )
    BUNDLES_DIR.mkdir(parents=True, exist_ok=True)
    VaultAPIHandler.api_key = cfg.vault_api_key
    server = ThreadingHTTPServer((host, port), VaultAPIHandler)
    # Q6: print the port the socket actually bound, not the configured
    # one — with VAULT_API_PORT=0 (ephemeral) the configured port is 0
    # and only server_address carries the assigned port.
    print(f"Vault Foundry REST API listening on http://{host}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
