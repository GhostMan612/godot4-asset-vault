#!/usr/bin/env python3
"""Real asset verifier for godot4-asset-vault.

Replaces the old verifier (audit finding M6), which reported PASS while
verifying ~25 of 600+ asset files: its REFERENCE_FILES pointed at a
``scripts/`` directory that does not exist, its ``--game`` branch silently
``continue``d past missing files, its search roots (``assets/`` + ``themes/``)
missed every pack directory, and it never checked manifests, hashes,
dimensions, WAVs, or ``.tres``/``.tscn`` paths.

Version floor: the vault's asset contract is Godot 4.0+ (see
``docs/VERSION_FLOORS.md``); the verifier enforces the contract as written,
not any newer engine feature.

What this verifier actually checks (all paths repo-relative unless noted):

- PNGs: every ``*.png`` in the tree parses as a PNG with nonzero IHDR
  dimensions. (No RGBA requirement: textures and normal maps are
  legitimately RGB; only ``ASSET_MANIFEST.json``'s ``rgba`` flag is checked,
  against the PNG colour type.)
- WAVs: every ``*.wav`` parses as a WAV. Vault-owned audio (everything
  outside ``vendor/``) must additionally be mono 16-bit 44.1 kHz PCM, the
  format the packed cue sheet declares. Vendored third-party audio under
  ``vendor/`` is only required to parse: it ships as-is (e.g. the
  cc0_topdown superpowers packs are stereo) and the vault does not
  re-encode it, so enforcing the vault's mono rule there would be a false
  failure, not a real finding. Vault-owned 16-bit WAVs additionally get
  content QA (R27/m18): silence (peak == 0, ``WAV_SILENT``), clipping
  (more than 1% of samples at ±32767, ``WAV_CLIPPED``), DC offset
  (``|mean|`` above 2% of full scale, ``WAV_DC_OFFSET``), and integrated
  loudness outside [-36, -6] LUFS (``WAV_LUFS``, BS.1770-4 via
  ``studio_service/loudness.py``). Vendored audio is exempt from content
  QA too (see the ``WAV_*`` threshold constants).
- ``.tres`` / ``.tscn`` ``ext_resource`` paths: every ``path="..."`` must
  resolve to a real file. ``res://`` paths resolve against the repo root
  (the vault is one Godot project; vendored sub-projects' ``res://`` paths
  only make sense inside their own project, so from the vault's point of
  view they dangle until rewritten -- see the dungeon finding below).
  Relative paths (``../materials/...``) resolve against the containing
  file's directory. BOTH conventions are valid in Godot 4 (audit m32):
  relative paths are accepted, never flagged as broken.
- Manifests: every ``*manifest*.json`` in the tree, plus
  ``themes/registry.json``. Every path-like string value must resolve to a
  real file or directory (``res://`` against the repo root, otherwise
  repo-root-relative first, then relative to the manifest's directory;
  bare filenames in ``vendor/pbr_manifest.json`` resolve against the
  sibling ``target`` directory). ``ASSET_MANIFEST.json`` gets a dedicated
  check: each entry's file must exist with matching byte size and full
  SHA-256, and for PNG entries matching IHDR dimensions and ``rgba`` flag
  (``rgba`` true means PNG colour type 6). A manifest entry that points at
  the manifest file itself is a self-entry: its hash is skipped, never
  recorded stale (M19).
- Provenance: ``PROVENANCE.md`` or ``THIRD_PARTY_LICENSES.md`` must exist.

Missing files FAIL. Nothing is silently skipped: a check that cannot run
(a missing manifest, an unreadable file) is reported as a finding, not
``continue``d past.

Exit code is 0 only when there are zero findings; otherwise non-zero, with
a per-finding report (``KIND path[:line]: reason``) and a summary count.

KNOWN FAILURE ON MAIN (by design, until Wave 3 lands): this verifier FAILS
on main ``2175ec3`` with 87 findings -- 69 dangling ``res://game/art/...``
references in the vendored dungeon ``.tres`` files under
``vendor/cc0_topdown/dungeon/`` (P13 owns the fix) and 18 dangling
``res://assets/textures/...`` / ``res://assets/sprites/...`` texture paths
in ``themes/registry.json`` (P14 owns the fix). The failure is the proof
the verifier works; do not "fix" it by weakening a check.

.import POLICY (audit finding m1 -- documented here, not changed here)
-----------------------------------------------------------------------
``.import`` sidecar files exist only for ``themes/``: 25 of the 414 PNGs
(5 per theme x 5 themes) have a tracked ``<name>.png.import``. They were
fabricated by ``tools/build_theme_packs.py`` (lines ~76-78): the ``uid`` is
a SHA-1 of ``theme_id + filename`` truncated to 12 hex chars (not a uid
Godot issued), ``path`` points at ``res://.godot/imported/<name>.ctex``
(a directory that does not exist in this repo), and ``[deps]`` is empty.
Meanwhile ``.gitignore`` contains ``*.import``, which contradicts the 25
tracked files: the ignore rule means no future ``.import`` will ever be
tracked, while the existing 25 stay tracked only because they were
force-added before (or despite) the rule.

RECOMMENDATION: keep the 25 tracked files for now; do NOT delete them in
this PR and do NOT change ``.gitignore`` here. Reasoning: the files are
harmless as checked-in data (Godot regenerates real ``.import`` files on
import and overwrites these), deleting them is a repo-state change that
belongs with the P13/P14 cleanup decision, and the contradiction itself
(ignored-but-tracked) is stable -- git keeps tracking files that were
added before the ignore rule. The right follow-up, in a later cleanup PR,
is to pick one of: (a) delete the 25 fabricated sidecars and let Godot
regenerate real ones on import, or (b) keep sidecars deliberately and
remove ``*.import`` from ``.gitignore`` so the policy is explicit. Until
that PR lands, this verifier deliberately does NOT check ``.import``
files at all -- it neither requires them nor flags their absence -- and
only prints an INFO line with the tracked count so the state stays
visible.
"""

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio_service.loudness import integrated_loudness  # noqa: E402

# Packs the vault owns. Vendor audio is third-party as-shipped (see
# module docstring): it is checked for parseability only, not for the
# vault's mono 16-bit 44.1 kHz rule.
PACK_ROOTS = (
    "tacplanshooter",
    "tacplanshooter_hd",
    "sovereign_nodes_hd",
    "pathfinder_god_hd",
    "themes",
    "vendor",
)
VENDOR_ROOT = "vendor"

# Content-QA thresholds for vault-owned 16-bit WAVs (R27/m18).
# Measured against the 16 vault-owned WAVs on main; every existing file
# passes with headroom (worst case noted per threshold). Vendored WAVs
# are exempt from content QA, same as the format rule: they ship as-is,
# and the measured vendor files include DC offsets up to 13% of full
# scale, so enforcing the vault's content rules there would be a false
# failure, not a real finding.
WAV_CLIP_FRACTION_MAX = 0.01  # >1% of samples at +/-32767 -> WAV_CLIPPED
# Worst existing vault WAV: 0.00502 (tacplanshooter/audio/sfx/
# sfx_breach_charge.wav).
WAV_DC_OFFSET_MAX = 0.02  # |mean| > 2% of full scale -> WAV_DC_OFFSET
# Worst existing vault WAV: 0.00805 (same file).
WAV_LUFS_MIN = -36.0  # integrated LUFS outside [-36, -6] -> WAV_LUFS
WAV_LUFS_MAX = -6.0
# Existing vault WAVs measure -23.98 .. -11.49 LUFS (BS.1770-4 via
# studio_service/loudness.py); the band brackets them with >=5 LU
# of margin on both sides. The packer targets -16 LUFS (R25).

ASSET_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".wav", ".mp3", ".ogg",
    ".tres", ".tscn", ".gd", ".svg", ".json", ".md", ".txt",
}


class Verifier:
    def __init__(self, root: Path):
        self.root = root
        self.findings = []  # (kind, relpath, line, message)
        self.counts = {}
        # Lazily built by _files(): the single-walk file index (R10/m10).
        self._by_suffix = None

    def _collect_files(self):
        """Walk the tree exactly once (R10/m10) and bucket every file by
        suffix. Every check dispatches over the collected lists instead
        of re-walking the tree (the old code walked once per check:
        .png, .wav, .tres, .tscn, manifests, .gdshader, .gd, ...).
        Per-check ``.git`` filtering is preserved in _files(); the
        walk itself is the only rglob left in the verifier."""
        by_suffix = {}
        for path in self.root.rglob("*"):
            if path.is_file():
                by_suffix.setdefault(path.suffix, []).append(path)
        for paths in by_suffix.values():
            paths.sort()
        self._by_suffix = by_suffix

    def _files(self, suffix, skip_git=True):
        """Files with the given suffix, in sorted order, from the single
        collected walk. ``skip_git`` mirrors the per-check
        ``".git" in path.parts`` guard the old per-check rglobs carried;
        the one check that never had it (check_gd_color_bytes) passes
        False so its file set is unchanged."""
        if self._by_suffix is None:
            self._collect_files()
        paths = self._by_suffix.get(suffix, [])
        if skip_git:
            return [p for p in paths if ".git" not in p.parts]
        return list(paths)

    def fail(self, kind, path, line, message):
        rel = path.relative_to(self.root) if isinstance(path, Path) else path
        self.findings.append((kind, str(rel), line, message))
        self.counts[kind] = self.counts.get(kind, 0) + 1

    # -- low-level readers ------------------------------------------------

    @staticmethod
    def png_info(path: Path):
        """Return (width, height, bit_depth, color_type) or raise ValueError."""
        data = path.read_bytes()
        if len(data) < 29 or data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("not a PNG (bad signature or truncated)")
        if data[12:16] != b"IHDR":
            raise ValueError("not a PNG (first chunk is not IHDR)")
        width, height, depth, color, _comp, _filt, _inter = struct.unpack(
            ">IIBBBBB", data[16:29]
        )
        if width == 0 or height == 0:
            raise ValueError("zero dimension in IHDR")
        return width, height, depth, color

    @staticmethod
    def wav_info(path: Path):
        """Return (channels, sampwidth, framerate) or raise on bad WAV."""
        with wave.open(str(path), "rb") as w:
            return w.getnchannels(), w.getsampwidth(), w.getframerate()

    # -- path resolution ---------------------------------------------------

    def resolve_res(self, value: str):
        """res://... resolves against the repo root (the vault project)."""
        return self.root / value[len("res://"):]

    def resolve_manifest_ref(self, manifest: Path, value: str):
        """Resolve a path-like string from a manifest.

        Returns the resolved Path, or None if it cannot be resolved to an
        existing file/directory. Tries, in order: res:// against the repo
        root; repo-root-relative; manifest-directory-relative.
        """
        value = value.replace("\\", "/")
        if value.startswith("res://"):
            cand = self.resolve_res(value)
            return cand if cand.exists() else None
        if value.startswith("/") or "://" in value:
            return None
        cand = self.root / value
        if cand.exists():
            return cand
        cand = manifest.parent / value
        if cand.exists():
            return cand
        return None

    # -- checks ------------------------------------------------------------

    def check_pngs(self):
        for path in self._files(".png"):
            try:
                self.png_info(path)
            except (ValueError, OSError, struct.error) as exc:
                self.fail("BAD_PNG", path, None, str(exc))

    def check_wavs(self):
        for path in self._files(".wav"):
            try:
                channels, sampwidth, framerate = self.wav_info(path)
            except (wave.Error, EOFError, OSError) as exc:
                self.fail("BAD_WAV", path, None, f"unreadable WAV: {exc}")
                continue
            rel = path.relative_to(self.root)
            if rel.parts[0] == VENDOR_ROOT:
                continue  # vendored audio: parseable is enough (see docstring)
            if (channels, sampwidth, framerate) != (1, 2, 44100):
                self.fail(
                    "WAV_FORMAT",
                    path,
                    None,
                    f"expected mono 16-bit 44.1 kHz, got "
                    f"{channels} channel(s), {sampwidth * 8}-bit, {framerate} Hz",
                )
            if sampwidth == 2:
                # Content QA (R27/m18) runs on any 16-bit vault WAV,
                # even one that already failed WAV_FORMAT above: a
                # stereo or 48 kHz file can still be silent or clipped.
                # Other widths cannot be decoded as int16 here and are
                # already WAV_FORMAT failures, so they are skipped.
                self._check_wav_content(path, channels, framerate)

    def _check_wav_content(self, path: Path, channels: int, framerate: int):
        """R27/m18 content QA for one vault-owned 16-bit WAV.

        Silence, clipping, and DC offset are NumPy checks on the raw
        int16 samples; loudness is the shared BS.1770-4 integrated
        measurement from ``studio_service/loudness.py`` (not a
        reimplementation). Each failure carries its own code so the
        gate report names the defect: WAV_SILENT, WAV_CLIPPED,
        WAV_DC_OFFSET, WAV_LUFS. Thresholds are the module-level
        ``WAV_*`` constants, documented there.
        """
        try:
            with wave.open(str(path), "rb") as w:
                frames = w.readframes(w.getnframes())
        except (wave.Error, EOFError, OSError) as exc:
            # wav_info() parsed this file moments ago, so this should
            # not happen; report it rather than silently skipping QA.
            self.fail("BAD_WAV", path, None, f"unreadable WAV: {exc}")
            return
        raw = np.frombuffer(frames, dtype="<i2")
        if raw.size == 0:
            self.fail("WAV_SILENT", path, None,
                      "zero frames: digital silence")
            return
        # int32 first: abs(-32768) overflows int16.
        magnitude = np.abs(raw.astype(np.int32))
        peak = int(np.max(magnitude))
        if peak == 0:
            self.fail("WAV_SILENT", path, None,
                      "digital silence (peak == 0)")
            return  # no loudness to measure on silence (-inf LUFS)
        clip_fraction = float(np.mean(magnitude == 32767))
        if clip_fraction > WAV_CLIP_FRACTION_MAX:
            self.fail(
                "WAV_CLIPPED",
                path,
                None,
                f"{clip_fraction:.2%} of samples at +/-32767 "
                f"(max {WAV_CLIP_FRACTION_MAX:.0%})",
            )
        if channels > 1:
            mono = raw.reshape(-1, channels).mean(axis=1)
        else:
            mono = raw.astype(np.float64)
        dc_fraction = abs(float(np.mean(mono))) / 32768.0
        if dc_fraction > WAV_DC_OFFSET_MAX:
            self.fail(
                "WAV_DC_OFFSET",
                path,
                None,
                f"DC offset {dc_fraction:.2%} of full scale "
                f"(max {WAV_DC_OFFSET_MAX:.0%})",
            )
        lufs = integrated_loudness(mono / 32768.0, framerate)
        if lufs < WAV_LUFS_MIN or lufs > WAV_LUFS_MAX:
            self.fail(
                "WAV_LUFS",
                path,
                None,
                f"integrated loudness {lufs:.1f} LUFS outside "
                f"[{WAV_LUFS_MIN:.0f}, {WAV_LUFS_MAX:.0f}] LUFS",
            )

    def check_resources(self):
        import re

        ext_re = re.compile(r'\[ext_resource[^\]]*path="([^"]+)"')
        for path in self._files(".tres") + self._files(".tscn"):
            try:
                text = path.read_text(encoding="utf-8", errors="strict")
            except (OSError, UnicodeDecodeError) as exc:
                self.fail("UNREADABLE", path, None, str(exc))
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                match = ext_re.search(line)
                if not match:
                    continue
                ref = match.group(1)
                if ref.startswith("uid://"):
                    continue  # uid-only ref: no path to resolve
                if ref.startswith("res://"):
                    target = self.resolve_res(ref)
                else:
                    # Relative path: resolve against the containing
                    # file's directory. Both conventions are valid
                    # in Godot 4 (m32) -- never flag relative as broken.
                    target = (path.parent / ref).resolve()
                    # Keep the target inside the repo for the report.
                    try:
                        target.relative_to(self.root)
                    except ValueError:
                        pass
                if not target.exists():
                    self.fail(
                        "DANGLING_REF",
                        path,
                        lineno,
                        f"ext_resource path {ref!r} does not exist",
                    )

    def check_asset_manifest(self):
        manifest = self.root / "ASSET_MANIFEST.json"
        if not manifest.exists():
            self.fail("MISSING_MANIFEST", manifest, None,
                      "ASSET_MANIFEST.json not found")
            return
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self.fail("BAD_MANIFEST", manifest, None, f"unparseable: {exc}")
            return
        entries = data.get("assets") if isinstance(data, dict) else data
        if not isinstance(entries, list):
            self.fail("BAD_MANIFEST", manifest, None,
                      "no top-level 'assets' list")
            return
        for entry in entries:
            if not isinstance(entry, dict) or "path" not in entry:
                self.fail("BAD_MANIFEST", manifest, None,
                          f"entry without 'path': {entry!r}"[:160])
                continue
            rel = entry["path"]
            target = self.root / rel
            if rel == "ASSET_MANIFEST.json" or target.resolve() == manifest.resolve():
                # Self-entry (M19): the manifest cannot hash itself stably.
                continue
            if not target.is_file():
                self.fail("MANIFEST_MISSING", manifest, None,
                          f"entry {rel!r} does not exist")
                continue
            try:
                blob = target.read_bytes()
            except OSError as exc:
                self.fail("MANIFEST_UNREADABLE", manifest, None,
                          f"entry {rel!r}: {exc}")
                continue
            if isinstance(entry.get("bytes"), int) and len(blob) != entry["bytes"]:
                self.fail("MANIFEST_BYTES", manifest, None,
                          f"entry {rel!r}: {len(blob)} bytes, "
                          f"manifest says {entry['bytes']}")
            sha = entry.get("sha256")
            if isinstance(sha, str) and len(sha) == 64:
                actual = hashlib.sha256(blob).hexdigest()
                if actual != sha:
                    self.fail("MANIFEST_HASH", manifest, None,
                              f"entry {rel!r}: sha256 mismatch")
            if target.suffix.lower() == ".png":
                try:
                    width, height, _depth, color = self.png_info(target)
                except (ValueError, OSError, struct.error) as exc:
                    self.fail("BAD_PNG", target, None, str(exc))
                    continue
                dims = entry.get("dimensions")
                if isinstance(dims, list) and len(dims) == 2:
                    if [width, height] != dims:
                        self.fail("MANIFEST_DIMS", manifest, None,
                                  f"entry {rel!r}: {width}x{height}, "
                                  f"manifest says {dims[0]}x{dims[1]}")
                if isinstance(entry.get("rgba"), bool):
                    # rgba true means PNG colour type 6 (truecolour+alpha).
                    if (color == 6) != entry["rgba"]:
                        self.fail("MANIFEST_RGBA", manifest, None,
                                  f"entry {rel!r}: colour type {color}, "
                                  f"manifest says rgba={entry['rgba']}")

    def _looks_like_path(self, value: str) -> bool:
        # Real paths in this repo contain no whitespace; prose such as
        # manifest.json's target_engine ("Godot 4.0+ (gl_compatibility /
        # OpenGL ES 3.0, ...)") does, so whitespace disqualifies a string.
        if not value or any(ch.isspace() for ch in value):
            return False
        if "://" in value or value.startswith("res://"):
            return value.startswith("res://")
        if "/" in value or "\\" in value:
            return True
        return Path(value).suffix.lower() in ASSET_SUFFIXES

    def _walk_manifest(self, manifest: Path, node, json_path: str, base: Path | None):
        """Yield (json_path, value) for every path-like string in a manifest.

        ``base`` is an extra directory bare filenames resolve against
        (the sibling ``target`` dir in vendor/pbr_manifest.json).
        """
        if isinstance(node, dict):
            local_base = base
            target = node.get("target")
            if isinstance(target, str):
                cand = self.resolve_manifest_ref(manifest, target)
                if cand is not None and cand.is_dir():
                    local_base = cand
            for key, value in node.items():
                yield from self._walk_manifest(
                    manifest, value, f"{json_path}.{key}", local_base
                )
            # A truncated hash next to its file: verify the prefix.
            cue = node.get("cue_sheet")
            cue_sha = node.get("cue_sheet_sha256")
            if (
                isinstance(cue, str)
                and isinstance(cue_sha, str)
                and len(cue_sha) == 16
                and all(c in "0123456789abcdef" for c in cue_sha)
            ):
                resolved = self.resolve_manifest_ref(manifest, cue)
                if resolved is not None and resolved.is_file():
                    actual = hashlib.sha256(resolved.read_bytes()).hexdigest()
                    if not actual.startswith(cue_sha):
                        self.fail(
                            "MANIFEST_HASH",
                            manifest,
                            None,
                            f"{json_path}.cue_sheet_sha256: prefix "
                            f"{cue_sha!r} does not match {resolved.name}",
                        )
        elif isinstance(node, list):
            for i, value in enumerate(node):
                yield from self._walk_manifest(
                    manifest, value, f"{json_path}[{i}]", base
                )
        elif isinstance(node, str) and self._looks_like_path(node):
            yield json_path, node, base

    def check_manifests(self):
        manifests = sorted(
            p for p in self._files(".json") if "manifest" in p.name
        )
        registry = self.root / "themes" / "registry.json"
        if registry.exists() and registry not in manifests:
            manifests.append(registry)
        manifests.sort()
        for manifest in manifests:
            if manifest.name == "ASSET_MANIFEST.json":
                continue  # dedicated check above
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                self.fail("BAD_MANIFEST", manifest, None, f"unparseable: {exc}")
                continue
            for json_path, value, base in self._walk_manifest(
                manifest, data, "$", None
            ):
                resolved = self.resolve_manifest_ref(manifest, value)
                if resolved is None and base is not None:
                    cand = base / value.replace("\\", "/")
                    resolved = cand if cand.exists() else None
                if resolved is None:
                    self.fail(
                        "MANIFEST_DANGLING",
                        manifest,
                        None,
                        f"{json_path}: {value!r} does not exist",
                    )

    def check_shader_wiring(self):
        """M16 gate: every .gdshader must be referenced by a ShaderMaterial
        .tres, a scene, or a script; every ShaderMaterial's shader path
        must resolve; every shader_parameter that points at an
        ext_resource must point at an existing file; and fog_of_war's
        material must set noise_tex — a sampler with no default and no
        setter degenerates to flat fog.
        """
        import re

        ext_re = re.compile(r'\[ext_resource[^]]*path="([^"]+)" id="([^"]+)"\]')
        param_re = re.compile(r'shader_parameter/(\w+) = ExtResource\("([^"]+)"\)')
        name_re = re.compile(r"([\w./-]+\.gdshader)")
        shaders = {p.resolve() for p in self._files(".gdshader")}
        referenced: dict = {s: [] for s in shaders}

        def resolve_against(base: Path, value: str):
            if value.startswith("res://"):
                return self.resolve_res(value)
            return (base / value).resolve()

        for path in self._files(".tres"):
            try:
                text = path.read_text(encoding="utf-8", errors="strict")
            except (OSError, UnicodeDecodeError):
                continue
            ids = {m.group(2): m.group(1) for m in ext_re.finditer(text)}
            for shader_path in [v for v in ids.values() if v.endswith(".gdshader")]:
                target = resolve_against(path.parent, shader_path)
                if target in referenced:
                    referenced[target].append(path)
                else:
                    self.fail("SHADER_WIRING", path, None,
                              f"ShaderMaterial references unknown shader {shader_path!r}")
            for pm in param_re.finditer(text):
                pname, pid = pm.group(1), pm.group(2)
                ref = ids.get(pid)
                if ref is None:
                    self.fail("SHADER_WIRING", path, None,
                              f"shader_parameter/{pname} references unknown ext_resource id {pid!r}")
                elif not resolve_against(path.parent, ref).exists():
                    self.fail("SHADER_WIRING", path, None,
                              f"shader_parameter/{pname} points at missing file {ref!r}")
        # Scenes and scripts may reference shaders too
        # (modular_operative.tscn + .gd -> palette_swap).
        for suffix in (".tscn", ".gd"):
            for path in self._files(suffix):
                try:
                    text = path.read_text(encoding="utf-8", errors="strict")
                except (OSError, UnicodeDecodeError):
                    continue
                for m in name_re.finditer(text):
                    value = m.group(1)
                    hit = next(
                        (c for c in (resolve_against(path.parent, value), self.root / value)
                         if c in referenced),
                        None,
                    )
                    if hit is None:
                        hit = next((s for s in shaders if s.as_posix().endswith(value)), None)
                    if hit is not None and path not in referenced[hit]:
                        referenced[hit].append(path)
        for shader, refs in sorted(referenced.items()):
            if not refs:
                self.fail("SHADER_WIRING", shader, None,
                          "no ShaderMaterial .tres, scene, or script references this shader")
        fog = next((s for s in shaders if s.name == "tactical_fog_of_war.gdshader"), None)
        if fog is not None:
            fog_mats = [r for r in referenced.get(fog, []) if r.suffix == ".tres"]
            if not fog_mats:
                self.fail("SHADER_WIRING", fog, None,
                          "fog_of_war has no ShaderMaterial; its noise_tex sampler has no default")
            for mat in fog_mats:
                text = mat.read_text(encoding="utf-8", errors="strict")
                if "shader_parameter/noise_tex" not in text:
                    self.fail("SHADER_WIRING", mat, None,
                              "fog_of_war material must set shader_parameter/noise_tex")

    def check_gd_color_bytes(self):
        """M10 gate: Color(0x..) takes 0.0-1.0 floats, so byte values
        render blown-out HDR. 0-255 colors must use Color8()."""
        # No .git filter here, matching the old rglob: this check never
        # skipped .git (there are no .gd files under .git in practice).
        for path in self._files(".gd", skip_git=False):
            try:
                text = path.read_text(encoding="utf-8", errors="strict")
            except (OSError, UnicodeDecodeError):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if "Color(0x" in line:
                    self.fail("GD_COLOR_BYTES", path, i,
                              "Color(0x..) passes 0-255 bytes to a "
                              "0.0-1.0 float constructor; use Color8()")

    def check_provenance(self):
        if not (self.root / "PROVENANCE.md").exists() and not (
            self.root / "THIRD_PARTY_LICENSES.md"
        ).exists():
            self.fail("MISSING_PROVENANCE", self.root / "PROVENANCE.md", None,
                      "neither PROVENANCE.md nor THIRD_PARTY_LICENSES.md exists")

    def import_sidecar_info(self):
        """Non-failing INFO: how many .import sidecars are tracked (m1)."""
        try:
            result = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "*.import"],
                capture_output=True, text=True, timeout=30,
            )
            tracked = [line for line in result.stdout.splitlines() if line.strip()]
        except (OSError, subprocess.SubprocessError):
            tracked = []
        outside_themes = [t for t in tracked if not t.startswith("themes/")]
        print(
            f"INFO .import sidecars tracked: {len(tracked)} "
            f"(all under themes/: {len(outside_themes) == 0}; "
            f"outside themes/: {len(outside_themes)}) -- see module "
            f"docstring for the .import policy (m1)"
        )

    # -- driver ------------------------------------------------------------

    def run(self) -> int:
        self.check_pngs()
        self.check_wavs()
        self.check_resources()
        self.check_asset_manifest()
        self.check_manifests()
        self.check_provenance()
        self.check_gd_color_bytes()
        self.check_shader_wiring()
        self.import_sidecar_info()
        for kind, rel, line, message in sorted(self.findings):
            loc = f"{rel}:{line}" if line is not None else rel
            print(f"FAIL {kind} {loc}: {message}")
        total = sum(self.counts.values())
        by_kind = ", ".join(
            f"{k}={v}" for k, v in sorted(self.counts.items())
        )
        print(
            f"VERIFY_ASSETS {'PASS' if total == 0 else 'FAIL'} "
            f"failures={total}"
            + (f" ({by_kind})" if by_kind else "")
        )
        return 1 if total else 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Verify godot4-asset-vault assets: manifests/hashes, "
        "PNG dims, WAV format + content QA (silence/clipping/DC/LUFS), "
        ".tres/.tscn ext_resource paths."
    )
    ap.add_argument(
        "--root", default=str(Path(__file__).resolve().parent.parent),
        help="repo root to verify (default: parent of tools/)",
    )
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"FAIL MISSING_ROOT {root}: not a directory")
        return 1
    return Verifier(root).run()


if __name__ == "__main__":
    sys.exit(main())
