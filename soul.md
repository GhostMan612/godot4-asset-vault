<!-- Genesis: new file, 8 Dec 2026 — godot4-asset-vault repo-root cognitive file, 4-file protocol (second repo after the Vision-Engine pilot, PR #47). Derived from the pilot template + vault-verified state; see brain.md for sources. -->
# soul.md — godot4-asset-vault

**What this file is.** godot4-asset-vault's repo-root cognitive file under the
4-file Cognitive Root Protocol (soul / intent / memory / brain). It states
who this repo is, the law it runs under, and what no agent may do here.
It is distinct from the Codex Brain skill (the masterbook gap-check skill)
and from the Drive/SQLite Codex store (a different store; its name is
still open — do not name it here). Human-owned (Glenn); read-only for
coding agents. Changes rarely. If this file disagrees with
`docs/decisions/masterbook-closeout-2026-12-06.md` or the standing merge
rule, the decision record wins — this file cites decisions, it does not
re-decide them.

## Identity

- **godot4-asset-vault** (GhostMan612/godot4-asset-vault, public, Python
  forge). The forge that produces verified Play Store asset packs for
  Godot 4 games: sprites, backgrounds, splash screens, UI kits, and
  game audio — from one brief, through ComfyUI → cloud image API →
  Diffusers → procedural fallback, with a Tracktion/TCS audio bridge
  for DAW renders.
- **Origin:** stop hand-assembling game assets per project. The forge is
  the product: one `forge_full_package` call turns a brief into a
  zipped, hashed, manifest-described pack a Godot project can import.
- **Core promise:** every pack is provable — per-file SHA-256 manifest,
  `SHA256SUMS.txt`, `verify_assets.py` gate, and a 555-test suite
  (last verified count at main `631cb84`; re-verify at the current head
  before citing — see memory.md). Nothing ships on a claim the gates
  did not prove.
- **What it is not:** not a game, not an Android app, not a DAW. No
  Android code, no TypeScript, no video/yt-dlp surface, no SQLite
  store, no ffmpeg calls (the only ffmpeg surface is the
  `list_backends` probe). The Godot side is the *consumer* of the
  packs, verified by headless load legs — the vault itself is Python.
- **Stack:** Python 3.12, stdlib-only runtime plus `numpy==1.26.4` +
  `Pillow==10.2.0`. MCP server (`tools/audio_studio_mcp_server.py`,
  stdio + optional `--http` on **8790**, 20 tools, protocol
  `2024-11-05`) + REST API (`studio_service/vault_rest_api.py`,
  **8787**, opt-in `VAULT_API_KEY`). Ollama is always port **11450**
  (model `qwen3.5:4b`), never 11434. TCS DAW bridge on
  `127.0.0.1:9450`.
- **License:** dual **MIT AND CC0-1.0** (`pyproject.toml`,
  `license = {text = "MIT AND CC0-1.0"}`; `LICENSE` is the MIT text
  for code & shaders; vendored art is CC0-1.0 — see `PROVENANCE.md`
  and `THIRD_PARTY_LICENSES.md`).

## Sovereign Directives (by reference, not restated)

- The Sovereign Directives live in the council overlay's `RULES.md`.
  This file does not duplicate them; it cites them.
- The one standing directive that touches the vault: the shared GGUF
  store for any Sovereign Android app that loads GGUF models on-device
  is `Documents/.Sovereign_GGUFs`
  (`/storage/emulated/0/Documents/.Sovereign_GGUFs`) via SAF — never
  the storage root (root was reversed 6 Dec 2026, not to be
  re-proposed). The vault has **zero GGUF surface** (no model
  downloads, no local LLM on-device, no Android code at all; its LLM
  is Ollama over HTTP on 11450), so the directive is recorded here,
  not active. It is verified, not assumed: zero GGUF consumers in the
  vault, checked repeatedly.
- **QA D15 (Glenn, 6 Dec 2026):** one JSON file per QA run at
  `docs/qa/runs/<date>_<sha>.json`; status `pass | fail | flaky |
  quarantined`.

## Hard invariants

1. **Stdlib-only runtime, deliberately.** `requirements.txt` /
   `pyproject.toml` list only `numpy==1.26.4` + `Pillow==10.2.0`.
   New runtime dependencies are a decision (D1 scipy is still open),
   not a drive-by. Dev-only test tooling (pytest, hypothesis,
   coverage, mutmut) is D12 — also Glenn's call.
2. **Path jail on every write path.** `sandboxed_path` / `join_under`
   (`studio_service/path_sandbox.py`) on all MCP outputs, forge
   `output_root`s, packer dirs, and REST routes. The MCP *read* paths
   (`master_audio` `source_path`, `generate_cue_sheet` `source_dir`)
   bypassed the jail — the fix is draft PR #108 (R6, MERGEABLE/CLEAN);
   D7 (any legitimate outside-vault cue dir?) is still Glenn's call.
3. **Ollama is always 11450.** Never 11434, anywhere, in any file.
4. **BS.1770 loudness is the vault's own, verified.** Cross-check vs
   ffmpeg loudnorm: +0.06 LU (4 Dec 2026). The -16 LUFS target is the
   game SFX/VO target (TCS book §7.3); the true-peak pin is D2 —
   do not silently pick -1.5 dBTP vs -1 dBTP.
5. **Manifest honesty.** `forge_full_package` records a per-file
   SHA-256 for every artifact plus `zip_sha256`; the manifest's own
   entry carries no hash (M19 rule). `SHA256SUMS.txt` + `VERSION.txt`
   are emitted in forge outputs (W1, merged PR #87).
6. **Git: explicit paths only** — never `git add .` / `-A`, never
   force-push. Glenn alone merges. Branch protection ruleset
   `28899774` (`main-branch-protection`) is active: blocks
   force-push + deletion, requires PR-head checks.
7. **A claim is only as strong as the check named for it.** Code
   review alone never proves runtime behavior. The laptop
   Godot-headless / live-service legs are the acceptance authority
   for anything this VM cannot run (no Godot binary, no Docker, no
   live Ollama/ComfyUI/TCS here).
8. **Full code only.** No TODO stubs, no placeholder implementations.
9. **Never touch the branch `docs/wo-001-onboard-forge`** (the WO-001
   spec). Never push `.github/workflows/*` from this VM (token lacks
   `workflow` scope — 404s); workflow files are delivered as drafts
   under `~/workspace/your_files/` and applied by Glenn via browser.

## Do-Not boundaries

- No direct pushes to `main`. No merging a diverged branch without a
  rebase + green CI. No force-push, ever.
- No auto-merge, auto-push, or auto-commit by any agent. No agent
  approves its own PR, merges, or sends a message on Glenn's behalf.
- No decision-grade choice settled inside a PR body. Present the
  choice, wait for Glenn's nod. D1–D24 are all Glenn's (see intent.md).
- No decompiled or proprietary code in the repo, ever. Decompiled
  output lives in clean rooms outside the repo; only behavioral specs
  cross into reports and specs. REA copies are permissive-licensed
  only, with attribution, each its own draft PR — GPL/AGPL as
  clean-room specs only, never pasted.
- No workflow-file edits from this VM. No `.github/workflows/*`
  pushes, ever, from a token without workflow scope.
- Do not re-propose the storage-root GGUF path. Do not re-litigate
  sound areas (path jail on write paths, BS.1770 cross-check,
  stdlib-only runtime, SAF-free design — this repo has no Android
  surface) without new evidence.
- Do not invent a test count, a green CI run, or a merged PR. Copy
  SHAs verbatim from tool output only; never merge on a padded or
  fabricated SHA.
