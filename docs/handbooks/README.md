# Open-Source Licensing, Commercial Compliance & SBOM Governance — Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 5 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `oss_licensing_compliance_sbom_complete_masterbook_v1_1.pdf` — Open-Source Licensing, Compliance & SBOM — Complete 10-Pack Masterbook **(v1.1 Patched, 5 Dec 2026)**, 12 pp A4. Replaces the v1 file (removed from the branch).

Fit here — the vault is the MOST compliant repo in the program: `LICENSE` (MIT code & shaders / CC0 1.0 art) + `THIRD_PARTY_LICENSES.md` (CC0 packs, Poly Haven/ambientCG PBR materials with per-material source URLs). Pack 8 is this repo's model, not its fix — the repo to copy the THIRD_PARTY_LICENSES pattern from. Remaining gaps: zero SPDX headers in `tools/` + `studio_service/`, and no SBOM. Corrections: C2 — Pack 9's CI gate as printed violates Glenn's SHA-pin decision (`anchore/sbom-action@v0`, `aquasecurity/trivy-action@master`) and is a fragment (no `on:`, no checkout) — needs a SHA-pinned rewrite before it lands anywhere (workflow edits are token-blocked for this VM; draft-from-here, Glenn applies). C3 — Pack 9's `scanners: "license"` + `severity: "HIGH,CRITICAL"` combination is suspect (license findings carry no severity); verify before copying. C13 — zero license/SBOM CI gates in ANY repo; Pack 9 is greenfield everywhere. Decisions: D3 Pack 9 gate adoption order + SHA re-pinning; D10 SBOM-per-release (CycloneDX 1.7 + SHA256SUMS.txt) — which repos first.

Working notes (tuned to this repo): `~/workspace/research_notes/oss-licensing-compliance-sbom-master-handbook-notes.md` on Phoenix's side.

## v1.1 (5 Dec 2026) — Patched

Exactly 4 change sites, all in Packs 6 and 9; Packs 1–5, 7, 8, 10 are
text-identical (all 22 decoder rows, 4 prompts, 10 Golden Rules unchanged).
No new content beyond the corrections.

- **C1 FIXED** — Pack 6 table and dual-license callout now read GPLv3 (not
  AGPLv3) for JUCE/Tracktion. Minor wording loss: "and license keys" dropped
  from the tracking sentence — keep license-key tracking anyway (D7).
- **C2 PARTIALLY FIXED** — Pack 9's CI workflow now has `on:
  [pull_request, push]` and all three actions as `@<40-char-commit-sha>`
  placeholders with "(never @v4/@v0/@master!)" warnings. A placeholder is not
  a pin — the workflow still can't be copied verbatim; real SHAs must be
  resolved. Still missing: `name:`, `permissions:`, step names.
- **C5 PARTIALLY FIXED** — Pack 9's hard-block tier now reads "Fails PR
  (exempt own GPL-3.0 on GPLv3-by-design repos)" with an allowlist comment —
  but it's a parenthetical, not a worked policy (no allowlist snippet, no
  waiver-entry shape), and Pack 10's decoder row and Golden Rule 9 still read
  as unconditional "block GPL-*".
- **Still wrong:** C3 (`severity: "HIGH,CRITICAL"` retained verbatim next to
  `scanners: "license"`), C17 (Pack 8 Free+Pro muddled wording), C18 ("CISA
  2026" unsourced framing), C6/C19 (Pack 2 clean-room text unchanged — Atlas
  #16 caution still needs attaching). All other v1 findings stand as filed.

New decisions: D11 (lens must resolve real 40-char SHAs + add
`permissions:`/`name:` before the Pack 9 gate lands; never paste the
placeholders), D12 (Tagger carve-out mechanism must be designed and
reconciled with Pack 10's unconditional rows). **Delta track, not a full
re-audit** — the remaining open items (C3 severity, SHA placeholders,
carve-out mechanism) are narrow questions.
