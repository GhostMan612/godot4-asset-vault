# Godot Version Floors

Record of every version-gated claim in the profiling book
(godot-profiling v1.1) that touches this vault, with the floor at which the
advice applies and the source for the floor. PF4 (audit plan pf-m3).

## The vault's own contract

| Claim | Floor | Source |
| --- | --- | --- |
| Vault asset contract | **Godot 4.0+** | `project.godot:7` (`config/features=PackedStringArray("4.0")`); `README.md:15`; `tools/verify_assets.py` |
| Renderer | `gl_compatibility` (OpenGL ES 3.0) | `project.godot:11-12` (`renderer/rendering_method="gl_compatibility"`, same for mobile) |

The vault forges assets for a 4.0 contract under `gl_compatibility`. Any
book advice gated on a newer engine version is inert for vault-forged
assets unless the contract is bumped. This file records the floors so the
linter (PF1) and any future contract bump know exactly which advice
applies at which floor.

## Version-gated advice from the profiling book

| Advice | Floor | Applies to the vault as configured? | Source |
| --- | --- | --- | --- |
| Ubershaders / pipeline precompilation | **4.4+**, Forward+ / Mobile only | No — inert under `gl_compatibility` | Profiling book v1.1 Site 2 (floor now correct in-book; recorded here, not corrected) |
| QOA as the default WAV mode | **4.4+** | No — vault WAVs are 16-bit PCM per the verifier's mono rule; QOA is a 4.4+ default, not a 4.0 feature | Profiling book, Pack 3 |
| Jolt Physics built in | **4.4** built-in; **4.6** default for new 3D projects; **3D-only** | No — the vault has no physics bodies and no sim tick | Profiling book, Pack 7; see the opt-in note below |
| 16 KB export templates (Android 15+ / Google Play 16 KB ELF pages) | **4.5** (NDK r28b) | No — the vault has no `export_presets.cfg` and ships no export templates; recorded because the book and WO-001 both quoted the wrong floor | Profiling book Pack 9 matrix; TacPlanShooter's own `export_presets.cfg` (audit C-PF5) |
| Shader Baker | **4.5**, Forward+ / Mobile only | No — inert under `gl_compatibility` | Profiling book, Pack 9 |

## Jolt opt-in (PF4 is the carrier of this correction)

The profiling book (Pack 7) still says "Godot 4.4+ ships built-in Jolt
Physics for 3D" with no mention of the version at which Jolt becomes the
default, and no mention of the opt-in (audit C-PF4; book D12). The full
record is:

- Jolt is built in from **4.4**.
- Jolt becomes the **default only for new 3D projects from 4.6**, and only
  via the project manager.
- Jolt is **3D-only**.
- Opting in explicitly is the project setting:

  ```
  physics/3d/physics_engine = "Jolt Physics"
  ```

PF4 is the named carrier of this correction in the vault (book D12). The
book itself still lacks it as of profiling v1.1.

## Amendment note — WO-001 G8 correction (filed for Glenn's call, NOT applied)

WO-001 (spec branch `docs/wo-001-onboard-forge`, file
`docs/blueprints/WO-001-onboard-forge.md`) states the 16 KB template floor
as **"template ≥ 4.4"** in four places:

- §3 G8, lines 111–113: "Godot 4.4+ export templates + `zipalign -P 16`"
- §4 Phase B, line 141: "template ≥ 4.4 check + `zipalign -P 16` step"
- §5 Files, line 180: "`studio_service/android_apk_bundle.py` — template ≥ 4.4 check + `zipalign -P 16`"
- §7 acceptance, lines 212–213: "the package maker refuses templates < 4.4"

The correct floor is **4.5** (NDK r28b), per the profiling book's Pack 9
matrix and TacPlanShooter's own `export_presets.cfg` (audit C-PF5).

This correction is filed here as an amendment note for Glenn's call. It
was **not** silently applied: the `docs/wo-001-onboard-forge` branch was
read read-only (`git show`, no checkout) and was not edited by this PR.
Applying the correction to the spec branch is Glenn's decision.
