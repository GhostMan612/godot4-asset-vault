# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir spec for the forge services (W3).

Builds two executables from one spec, sharing one ``dist/forge-services/``
(one-directory) bundle:

- ``audio_studio_mcp_server`` — ``tools/audio_studio_mcp_server.py``
  (MCP stdio + HTTP JSON-RPC server)
- ``vault_rest_api`` — ``studio_service/vault_rest_api.py`` (REST API)

Build (on Windows, once D9 is decided — shipping is gated on D9, this
spec is not):

    pyinstaller --noconfirm forge-services.spec

``--noconfirm`` is a command-line flag (there is no spec-file equivalent);
``--onedir`` is this file's ``COLLECT`` step and console mode is
``console=True`` on both ``EXE`` entries.

Frozen-build notes (the two W3 blockers, fixed in code alongside this spec):

- ``pack_cues`` no longer re-invokes
  ``[sys.executable, ROOT/"tools/pack_audio_assets.py"]`` — it calls
  ``pack_audio_assets.main(argv)`` in-process. The packer module is
  therefore bundled as a hidden import below (``pack_audio_assets``),
  resolved via ``pathex`` pointing at ``tools/`` — the frozen server
  imports it instead of loading the source file, which does not exist
  in the bundle.
- ``ROOT`` is ``__file__``-relative, so under ``--onedir`` it resolves
  inside the bundle dir. Default forge outputs must not land there:
  set ``VAULT_OUTPUT_DIR`` (e.g. ``%LOCALAPPDATA%\\GodotAssetVault``)
  or ``VAULT_ROOT`` before launching either exe — see
  ``studio_service/path_sandbox.py`` (``resolve_vault_root`` /
  ``resolve_default_output_dir``) and ``docs/FORGE_MCP.md``.

``tools/`` is not a package (no ``__init__.py``), so the top-level
``from audio_studio_tools import ...`` in the MCP server entry point
resolves via ``pathex`` pointing at ``tools/``.

Runtime-read repo files (audited in the W3 PR — see the PR body):

- ``packs.json`` — the pack catalog (read by the build-time catalog
  tool; bundled so a frozen service can serve/verify it the same way).
- ``pyproject.toml`` — read at runtime by
  ``forge_pipeline._vault_version`` (falls back to ``"unknown"`` when
  missing, but bundle it so ``forge_status`` reports the real version).
- ``THIRD_PARTY_LICENSES.md`` — read and updated by
  ``pack_audio_assets.update_license_section`` on every pack.
- ``audio/cue_sheet.json`` — the packer's default cue sheet, used only
  when ``--cue-sheet`` is omitted.

All four are collected once (on the first ``Analysis``); the shared
``COLLECT`` puts them at the bundle root (``audio/cue_sheet.json``
under ``audio/``, matching ``ROOT / "audio" / "cue_sheet.json"``).

Hidden imports: ``numpy`` / ``Pillow`` (the vault's only third-party
dependencies) plus ``pack_audio_assets`` (loaded by name from
``audio_studio_tools`` — see above). PyInstaller normally detects
``numpy``/``Pillow`` on its own; they are listed explicitly so a
detection miss fails loudly here instead of at runtime on Windows.

No CI/workflow change rides with this spec: the Windows build job
belongs to the release workflow once D9 is decided. The frozen smoke
test runs on Windows (Glenn's laptop or a future windows-latest job)
and cannot run on this Linux VM — see ``docs/FORGE_MCP.md``.
"""

from pathlib import Path

# PyInstaller defines SPECPATH (the directory holding this spec file)
# when it executes the spec. All paths below derive from it, so the
# build works from any working directory.
SPEC_ROOT = Path(SPECPATH)

block_cipher = None

# Runtime-read repo files (see the module docstring for the audit).
DATAS = [
    (str(SPEC_ROOT / "packs.json"), "."),
    (str(SPEC_ROOT / "pyproject.toml"), "."),
    (str(SPEC_ROOT / "THIRD_PARTY_LICENSES.md"), "."),
    (str(SPEC_ROOT / "audio" / "cue_sheet.json"), "audio"),
]

PATHEX = [str(SPEC_ROOT), str(SPEC_ROOT / "tools")]

HIDDEN_IMPORTS = [
    "numpy",
    "PIL",
    "pack_audio_assets",
]

a_mcp = Analysis(
    [str(SPEC_ROOT / "tools" / "audio_studio_mcp_server.py")],
    pathex=PATHEX,
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz_mcp = PYZ(a_mcp.pure, a_mcp.zipped_data, cipher=block_cipher)
exe_mcp = EXE(
    pyz_mcp,
    a_mcp.scripts,
    [],
    exclude_binaries=True,
    name="audio_studio_mcp_server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

a_rest = Analysis(
    [str(SPEC_ROOT / "studio_service" / "vault_rest_api.py")],
    pathex=PATHEX,
    binaries=[],
    datas=[],
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz_rest = PYZ(a_rest.pure, a_rest.zipped_data, cipher=block_cipher)
exe_rest = EXE(
    pyz_rest,
    a_rest.scripts,
    [],
    exclude_binaries=True,
    name="vault_rest_api",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe_mcp,
    a_mcp.binaries,
    a_mcp.datas,
    exe_rest,
    a_rest.binaries,
    a_rest.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="forge-services",
)
