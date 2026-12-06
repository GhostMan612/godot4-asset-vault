# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Deterministic audio cue packer for the Godot 4 asset vault.

Reads a cue sheet, processes source WAVs into normalized Godot-ready clips,
and emits an AudioBusLayout, a GDScript cue registry, and a JSON manifest.

AI/agents decide *what* cues should exist; this module deterministically
produces them. Same sheet + same sources always yield the same bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import wave
from pathlib import Path

import numpy as np

# W3: _CODE_ROOT is the checkout/bundle dir (sys.path + code lookups);
# ROOT additionally honours VAULT_ROOT, so default outputs can live
# outside the bundle dir under a frozen build. The packer is called
# in-process by pack_cues, so its ROOT must agree with the caller's.
_CODE_ROOT = Path(__file__).resolve().parent.parent
if str(_CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CODE_ROOT))

from studio_service.path_sandbox import resolve_vault_root

ROOT = resolve_vault_root(_CODE_ROOT)

# Path sandbox + GDScript escaping (M37). studio_service.path_sandbox is
# stdlib-only, so this standalone tool can import it once ROOT is on sys.path.
from studio_service.image_utils import db_to_linear, linear_to_db, write_wav_mono
from studio_service.loudness import apply_k_weighted_lufs_norm, integrated_loudness
from studio_service.path_sandbox import (
    MAX_INPUT_WAV_BYTES,  # noqa: F401  (re-exported: the R19 ingest cap)
    MAX_INPUT_WAV_SECONDS,  # noqa: F401  (re-exported: the R19 ingest cap)
    atomic_write_text,
    check_wav_input_duration,
    check_wav_input_size,
    escape_gdscript_string,
    join_under,
    sandboxed_path,
    sanitize_cue_id,
)

DEFAULT_CUE_SHEET = ROOT / "audio" / "cue_sheet.json"
LICENSES_MD_PATH = ROOT / "THIRD_PARTY_LICENSES.md"
AUDIO_SECTION_START = "<!-- AUDIO_START -->"
AUDIO_SECTION_END = "<!-- AUDIO_END -->"

# R25 (m14): the game SFX/VO loudness anchor from the TCS handbook
# (§7.3): -16 LUFS. Per-cue LUFS values in the manifest are documented
# against this target, so a cue at -16 LUFS reads as on-target rather
# than as an unanchored number. The anchor is documentation only — the
# packer does not normalize to it unless a cue opts in via
# target_lufs_db.
GAME_SFX_VO_TARGET_LUFS = -16.0


def _lufs_for_json(value: float) -> float | None:
    """Round a LUFS measurement for the manifest record.

    ``integrated_loudness`` returns ``-inf`` for digital silence (no
    block passes the absolute gate); JSON has no -Infinity, so silence
    is recorded as null rather than inventing a finite value.
    """
    if value == float("-inf") or value != value:
        return None
    return round(float(value), 2)


def load_wav(path: Path) -> tuple[np.ndarray, int, int]:
    # R19 (m16): same caps as tools/audio_studio_tools.py:_read_wav —
    # size before wave.open, duration from the header before readframes,
    # so an over-cap file is refused before any NumPy allocation.
    check_wav_input_size(path)
    with wave.open(str(path), "rb") as wf:
        if wf.getsampwidth() != 2:
            raise ValueError(f"Only 16-bit PCM WAV supported: {path}")
        rate = wf.getframerate()
        channels = wf.getnchannels()
        check_wav_input_duration(wf.getnframes(), rate, path)
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels)
    return pcm, rate, channels


def process_cue(audio: np.ndarray, rate: int, target_peak_db: float, fade_ms: int, loop: bool) -> np.ndarray:
    out = np.array(audio, dtype=np.float32, copy=True)
    # m30: fade BEFORE normalizing. The old order normalized to the
    # target peak and then faded, so attack-transient cues whose peak
    # sits in the faded region landed below target (click -3.63 vs
    # -3.0, error -4.54). Fading first means the normalize step sees
    # the final shape and the peak target is actually met.
    if not loop and fade_ms > 0:
        frames = int(rate * fade_ms / 1000.0)
        frames = min(frames, max(1, len(out) // 2))
        ramp = np.linspace(0.0, 1.0, frames, dtype=np.float32)
        if out.ndim == 1:
            out[:frames] *= ramp
            out[-frames:] *= ramp[::-1]
        else:
            out[:frames, :] *= ramp[:, None]
            out[-frames:, :] *= ramp[::-1, None]

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.0:
        out *= db_to_linear(target_peak_db) / peak
    return np.clip(out, -1.0, 1.0)


def write_bus_layout(path: Path, buses: list[dict]) -> None:
    # M14: Godot's bus 0 is always Master — a layout that starts at bus/1
    # leaves the project with no Master bus at all, and every send to
    # &"Master" points at a bus that does not exist in the layout. The
    # writer therefore guarantees bus/0 is Master: if the caller list does
    # not start with Master, one is prepended (volume 0 dB, send Master —
    # Godot's own serializer writes bus/0/send = &"Master"); a Master
    # anywhere but index 0 is a config error and fails loud.
    buses = list(buses)
    if buses and buses[0].get("name") == "Master":
        pass
    elif any(b.get("name") == "Master" for b in buses):
        raise ValueError("write_bus_layout: Master bus must be first (bus/0)")
    else:
        buses.insert(0, {"name": "Master", "send": "Master", "volume_db": 0.0})
    lines = ['[gd_resource type="AudioBusLayout" format=3]', "", "[resource]"]
    for idx, bus in enumerate(buses):
        # Bus names/sends are interpolated into a GDScript resource: escape
        # them so a quote/backslash/newline cannot break out (M37).
        name = escape_gdscript_string(bus["name"])
        send = escape_gdscript_string(bus.get("send", "Master"))
        lines += [
            f'bus/{idx}/name = &"{name}"',
            f"bus/{idx}/solo = {str(bool(bus.get('solo', False))).lower()}",
            f"bus/{idx}/mute = {str(bool(bus.get('mute', False))).lower()}",
            f"bus/{idx}/bypass_fx = {str(bool(bus.get('bypass_fx', False))).lower()}",
            f"bus/{idx}/volume_db = {float(bus.get('volume_db', 0.0))}",
            f'bus/{idx}/send = &"{send}"',
        ]
    # R21 (m15 slice 2): the layout is a text deliverable — write it
    # atomically so an interrupted pack leaves the previous layout intact.
    atomic_write_text(path, "\n".join(lines) + "\n")


def write_cue_registry(path: Path, pack: str, out_rel: str, cues: list[dict]) -> None:
    # Every value interpolated below is escaped (M37): cue ids are already
    # sanitized by the packer, but bus/role/pack come straight from the sheet
    # and a quote, backslash or newline in any of them would otherwise break
    # out of the GDScript string literal. Duration is coerced to float so a
    # string cannot inject GDScript source either.
    safe_pack = escape_gdscript_string(pack)
    safe_out_rel = escape_gdscript_string(out_rel)
    entries = []
    for cue in cues:
        cue_id = escape_gdscript_string(cue["id"])
        entries.append(
            f'\t"{cue_id}": {{\n'
            f'\t\t"path": "res://{safe_out_rel}/{cue_id}.wav",\n'
            f'\t\t"bus": "{escape_gdscript_string(cue["bus"])}",\n'
            f'\t\t"role": "{escape_gdscript_string(cue["role"])}",\n'
            f'\t\t"duration": {float(cue["duration"])},\n'
            f"\t}},"
        )
    body = "\n".join(entries)
    source = (
        "# Generated by tools/pack_audio_assets.py - do not edit.\n"
        f"# Pack: {str(pack).replace(chr(10), ' ').replace(chr(13), ' ')}\n\n"
        "extends Node\n\n"
        f'const PACK := "{safe_pack}"\n'
        "const CUES := {\n"
        f"{body}\n"
        "}\n\n"
        "static func has_cue(id: StringName) -> bool:\n"
        "\treturn CUES.has(String(id))\n\n"
        "static func stream_for(id: StringName) -> AudioStream:\n"
        "\tvar key := String(id)\n"
        "\tif not CUES.has(key):\n"
        "\t\treturn null\n"
        '\tvar path := String(CUES[key]["path"])\n'
        "\tif not ResourceLoader.exists(path):\n"
        "\t\treturn null\n"
        "\treturn load(path) as AudioStream\n"
    )
    # R21 (m15 slice 2): the registry is a text deliverable — write it
    # atomically so an interrupted pack leaves the previous registry intact.
    atomic_write_text(path, source)


def update_license_section(records: list[dict]) -> None:
    if not records:
        return
    lines = [
        AUDIO_SECTION_START,
        "## Audio Cues",
        "",
        "| Cue | Role | License | Source | Bus |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for rec in records:
        lines.append(
            f'| `{rec["id"]}` | {rec["role"]} | {rec["license"]} | '
            f'{rec["source_url"] or rec["source"]} | {rec["bus"]} |'
        )
    lines.append(AUDIO_SECTION_END)
    block = "\n".join(lines) + "\n"

    existing = LICENSES_MD_PATH.read_text(encoding="utf-8") if LICENSES_MD_PATH.exists() else "# Third-Party Licenses\n\n"
    if AUDIO_SECTION_START in existing and AUDIO_SECTION_END in existing:
        import re

        existing = re.sub(
            rf"{re.escape(AUDIO_SECTION_START)}.*?{re.escape(AUDIO_SECTION_END)}\n?",
            block,
            existing,
            flags=re.DOTALL,
        )
    else:
        existing = existing.rstrip() + "\n\n" + block
    # R21 (m15 slice 2): the license file is a text deliverable — write
    # it atomically so an interrupted pack leaves the previous file intact.
    atomic_write_text(LICENSES_MD_PATH, existing)


def main(argv: list[str] | None = None) -> int:
    """Pack a cue sheet. ``argv`` is the argument list (W3: the in-process
    pack_cues call passes one); ``None`` parses ``sys.argv`` as before,
    so the CLI is unchanged."""
    parser = argparse.ArgumentParser(description="Pack audio cues into Godot-ready WAVs and resources.")
    parser.add_argument("--cue-sheet", type=Path, default=DEFAULT_CUE_SHEET)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if not args.cue_sheet.exists():
        print(f"MISSING: {args.cue_sheet}", file=sys.stderr)
        return 1

    sheet = json.loads(args.cue_sheet.read_text(encoding="utf-8"))
    pack = sheet["pack"]
    # Sheet-controlled directories are confined under the vault root (M37):
    # an absolute source_dir/output_dir or a ".." escape raises ValueError.
    source_dir = sandboxed_path(sheet["source_dir"], ROOT)
    out_rel = sheet["output_dir"]
    out_dir = sandboxed_path(out_rel, ROOT)
    buses = sheet.get("buses", [])
    cues = sheet.get("cues", [])

    if args.dry_run:
        for cue in cues:
            src = join_under(source_dir, cue["source"])
            print(f'{"OK" if src.exists() else "MISSING"}: {cue["id"]} <- {src}')
        print(f"DRY RUN: {len(cues)} cues, {len(buses)} buses")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    for cue in cues:
        # The sanitizer one layer up (_sanitize_cues) is not a defence for
        # this packer: validate here. An id with "/" or ".." would otherwise
        # escape out_dir, and a source with "../" would escape source_dir.
        cue_id = sanitize_cue_id(cue["id"])
        src = join_under(source_dir, cue["source"])
        if not src.exists():
            print(f"MISSING: {src}", file=sys.stderr)
            return 1
        audio, rate, channels = load_wav(src)
        # R25 (m14): record BS.1770-4 integrated loudness per cue,
        # before and after processing, from the shared loudness module
        # — no reimplementation. Silence measures -inf and is recorded
        # as null by _lufs_for_json.
        lufs_before = integrated_loudness(audio, rate)
        processed = process_cue(
            audio,
            rate,
            float(cue.get("target_peak_db", -1.5)),
            int(cue.get("fade_ms", 3)),
            bool(cue.get("loop", False)),
        )
        target_lufs = cue.get("target_lufs_db")
        if target_lufs is not None:
            # Opt-in LUFS targeting: the peak target stays the default
            # unless the cue opts in. The shared normalizer caps at a
            # -1 dBFS peak ceiling and leaves digital silence unchanged.
            processed = apply_k_weighted_lufs_norm(processed, rate, float(target_lufs))
        lufs_after = integrated_loudness(processed, rate)
        target = join_under(out_dir, f"{cue_id}.wav")
        write_wav_mono(target, processed, rate)

        digest = hashlib.sha256(target.read_bytes()).hexdigest()[:16]
        record = {
            "id": cue_id,
            "source": f'{sheet["source_dir"]}/{cue["source"]}',
            "target": f'{out_rel}/{cue_id}.wav',
            "role": cue["role"],
            "bus": cue["bus"],
            "loop": bool(cue.get("loop", False)),
            "sample_rate": rate,
            "channels": channels,
            "duration": round(len(processed) / rate, 4),
            "peak_db": round(linear_to_db(float(np.max(np.abs(processed)))), 2),
            "rms_db": round(linear_to_db(float(np.sqrt(np.mean(np.square(processed))))), 2),
            # R25 (m14): LUFS per packed cue, measured before/after
            # processing; null for digital silence.
            "lufs_before": _lufs_for_json(lufs_before),
            "lufs_after": _lufs_for_json(lufs_after),
            "sha256_16": digest,
            # A cue with no license field in the cue sheet has an UNKNOWN
            # license. It must never be given a license label by default:
            # the old default invented a public-domain label here (M4) and
            # no license is recorded for these cues anywhere in the repo.
            "license": cue.get("license") or "UNKNOWN",
            "source_url": cue.get("source_url") or "",
        }
        # R25 (m14): record the opted-in LUFS target on the cue so the
        # manifest shows why this cue was loudness-normalized; cues
        # without the opt-in carry no such key.
        if target_lufs is not None:
            record["target_lufs_db"] = float(target_lufs)
        if record["license"] == "UNKNOWN":
            print(
                f'WARNING: cue {cue_id} has no license field in the cue sheet; '
                "recorded as UNKNOWN (no default license is applied)",
                file=sys.stderr,
            )
        records.append(record)
        print(f'PACKED: {cue["id"]} -> {record["target"]} ({record["duration"]}s, {record["peak_db"]} dBFS)')

    write_bus_layout(out_dir / "audio_bus_layout.tres", buses)
    write_cue_registry(out_dir / "audio_cue_registry.gd", pack, out_rel, records)

    manifest = {
        "pack": pack,
        "cue_sheet": str(args.cue_sheet.relative_to(ROOT)),
        "cue_sheet_sha256": hashlib.sha256(args.cue_sheet.read_bytes()).hexdigest()[:16],
        "buses": buses,
        "cues": records,
    }
    manifest_path = out_dir / "audio_manifest.json"
    # R21 (m15 slice 2): the manifest is the pack's JSON deliverable —
    # write it atomically so an interrupted pack leaves the previous
    # manifest intact.
    atomic_write_text(manifest_path, json.dumps(manifest, indent=2) + "\n")
    update_license_section(records)
    print(f"UPDATED: {manifest_path} ({len(records)} cues)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
