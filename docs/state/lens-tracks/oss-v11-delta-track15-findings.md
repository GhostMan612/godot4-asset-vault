# OSS Licensing / Compliance / SBOM v1.1 — Track 15 delta findings

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–14. **Date:** 5 Dec 2026. **Scope:** OSS Licensing / Compliance / SBOM masterbook **v1.1** delta — the v1.1 section of `~/workspace/research_notes/oss-licensing-compliance-sbom-master-handbook-notes.md` (462 lines total; v1.1 section lines 17–110; v1.1 PDF 1,494,330 bytes, 12 pp A4, Title "…Masterbook (v1.1 Patched)", Author "Sovereign Engineering Masterbook Series", Subject dropped). Diff method (per the notes): full-text extraction of both PDFs (`pdftotext -layout`) and line diff — exactly **4 change sites, all in Packs 6 and 9**; everything else text-identical. This track does NOT re-audit the v1 findings (Track 11: s-M1, s-M2, s-m1–s-m7; S1–S6; W2f/W1a; D14–D17 — read in full at report lines 1633–1778). The book lives in this repo as draft PR #56 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Track 15 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings, no new S-plans, no new vault decisions. One amendment (S6). The v1.1 delta changes one plan's starting shape and the status of four book corrections; it adds no vault work.

**Numbering note:** the book's new decisions are D11/D12 in the BOOK's numbering. In the consolidated report, D11 (SHA pinning + Dependabot) and D12 (test-runner policy) are already taken. This track maps both book decisions below and concludes **neither becomes a vault decision** (book D11 is already inside S6's scope under the report's D11; book D12 is Tagger-side). No "D20 (Track 15, first)" label is created, so the parent has nothing to renumber for this track.

---

## Delta summary — the 4 change sites, mapped

| Site | Book label | What changed in v1.1 | Track 11 mapping | Vault disposition |
|---|---|---|---|---|
| 1 — Pack 6 ecosystem table, C++/DAW/Audio row | C1 FIXED | "JUCE/Tracktion AGPLv3 vs. Commercial" → "GPLv3 vs. Commercial" | Not filed by Track 11 (TCS-side; Track 11 noted book D7 as cross-repo) | N/A — zero JUCE/Tracktion hits, zero AGPL strings in the vault |
| 2 — Pack 6 "Dual-Licensed C++ Frameworks" callout | C1 FIXED | "GPLv3 (not AGPLv3—no SaaS network-use trigger)"; consequence now stated. Wording loss: "and license keys" dropped from the tracking sentence | Same as Site 1 | N/A — same as Site 1; license-key tracking is TCS-side (book D7) |
| 3 — Pack 9 CI workflow | C2 PARTIALLY FIXED | Fragment answered (`on: [pull_request, push]`, complete step list, header "(Complete, SHA-Pinned Fail-Closed CI Gate)"); SHAs still `@<40-char-commit-sha>` placeholders | Track 11's C2 (same: gate fragment + mutable pins) | S6 amendment (below) — template now usable as a starting shape; real SHAs + `permissions:` + `name:` still owed |
| 4 — Pack 9 policy tiers + exit-code comment | C5 PARTIALLY FIXED | Carve-out named in two places ("exempt own GPL-3.0 on GPLv3-by-design repos"; "allowlist own GPL-3.0 in policy") but not designed; NOT carried into Pack 10 | Track 11's C5 (same: hard-block tier vs Tagger) | No change — zero GPL deps in the vault; Tagger lens still owes the mechanism (book D4/D12) |

---

## Correction mapping — C1 / C2 / C3 / C5 (book labels; Track 11 adopted the same numbering for its vault-relevant corrections)

**Book C1 — FIXED (Sites 1–2).** The AGPLv3 mislabel for JUCE/Tracktion Engine is gone from both Pack 6 sites, and the book now states why it matters (no AGPL network-use trigger). Vault verification: `grep -rni "juce|tracktion"` across `tools/` + `studio_service/` + `docs/` + `*.md` + `THIRD_PARTY_LICENSES.md` returns zero hits; `grep -rni "agpl"` across `*.py`/`*.md`/`*.yml` (excluding `.git`) returns zero hits. The vault has no JUCE/Tracktion code and no AGPL strings anywhere — there is nothing in the vault to correct. The one wording loss ("and license keys" dropped from the tracking sentence) is TCS-side: the notes say the TCS lens should keep license-key tracking anyway (book D7); the vault has no license keys to track. **No vault change.**

**Book C2 — PARTIALLY FIXED (Site 3).** The fragment charge is substantially answered: the workflow now has `on: [pull_request, push]` (note: push included, so the gate runs on push to main too, not PR-only), a complete step list, and all three actions pinned as `@<40-char-commit-sha>` placeholders with inline warnings (`# pin exact commit SHA (never @v4)`, `# CycloneDX 1.7 JSON (never @v0)`, `# never @master!`). The SHA charge is only half-answered: a placeholder is not a pin. Still missing: a `name:` line, a `permissions:` block, and step names (step `name:` labels were dropped — steps are now bare `- uses:` lines). No JDK/Android setup was added — correctly, since a pure SBOM/license gate needs none. **Vault change: S6 amendment only (below).** Track 11's C2 stands as "partially fixed", not "fixed".

**Book C5 — PARTIALLY FIXED (Site 4).** The GPL carve-out for a GPL-first repo is now named in Pack 9 in two places — a real improvement over v1, which never considered a GPL-first repo. But it is a parenthetical, not a worked policy: no allowlist snippet, no `.license-waivers.json` entry shape, no statement of how the exemption is expressed in Trivy config. And it is **not carried into Pack 10**: the decoder row ("Block GPL/research deps on pull requests — Fail-closed Trivy SBOM license scan") and Golden Rule 9 ("block GPL-*, AGPL-*, CC-BY-NC*, and NOASSERTION before code merges to main") still read as unconditional. The Tagger lens still has to design the carve-out mechanism (book D4/D12) and reconcile it with the Pack 10 reading. **No vault change:** the vault is MIT/CC0 with zero GPL deps (Track 11 verified: no GPL/AGPL/CC-BY-NC strings in code/docs), so S6 adopts the tier as-is with no carve-out. Track 11's C5 stands as "partially fixed (vault N/A)".

**Book C3 — STILL WRONG.** `severity: "HIGH,CRITICAL"` is retained verbatim next to `scanners: "license"`. The suspect combination survives the revision untouched; the book still never explains the interaction. Track 11's C3 stands unchanged: S6 drops the severity line, and the Trivy behavior verification is still open as part of S6's work (the book's D11 also names it). **No vault change.**

**Still wrong / untouched (for the record, all verified in the notes' v1.1 section):**
- **C17 — STILL WRONG (wording).** Pack 8's Free + Pro Flavors row is unchanged — "never include GPL/CC-BY-NC code in Free if Pro links the same core" still reads as if the flavor boundary contains copyleft. Vault: N/A — the vault has no Free/Pro flavor boundary (the only "free tier" hit repo-wide is vendored third-party prose, `vendor/cc0_topdown/dungeon/README.md:71`, "one free tier from the selodev catalog" — not a vault edition boundary; dual editions are HuntingDog's, not the vault's).
- **C18 — STILL UNSOURCED.** "CISA 2026 elements" framing in Pack 7 is unchanged. Track 11's C18 stands: do not cite "CISA 2026" as a dated standard.
- **C6 / C19 — UNTOUCHED.** Pack 2's clean-room text is unchanged; the Atlas #16 caution (a hand-coded reimplementation is NOT automatically clean-room; the question is the copied schema files) still needs attaching by the lens. Cross-repo (Atlas); Pack 2 is N/A for the vault (Track 11).
- **C7–C16, C20 — stand as filed.** All repo-fact corrections are untouched by the revision; no v1.1 change bears on them.

---

## Book decisions D11/D12 — vault disposition (no new vault decisions)

The book's new decisions are defined in the notes (lines 433–434):

- **Book D11 (v1.1) — "Pack 9 gate is now a usable template, not a fragment — but the lens must resolve real 40-char SHAs for actions/checkout, anchore/sbom-action, and aquasecurity/trivy-action before it lands anywhere, and add `permissions:` + `name:`. Do NOT paste the book's `<40-char-commit-sha>` placeholders. Also verify the C3 severity question (still open) as part of the same work."** → **No new vault decision.** The work it names is already inside S6's scope: S6 is a "SHA-pinned rewrite" that says "rewrite with full 40-char SHA pins per D11" — and the report's D11 IS the vault's SHA-pinning policy decision (adopt 40-char SHA pinning + Dependabot). Resolving the specific SHAs is S6's implementation, not a new choice for Glenn — the policy choice was already made. What v1.1 changes is the starting shape (see the S6 amendment below). The C3 severity verification is likewise already in S6's scope (Track 11's C3).
- **Book D12 (v1.1) — "Tagger GPL carve-out policy shape: the book now names the exemption but gives no mechanism — the lens must specify it (own GPL-3.0 allowlisted by PURL / repo scope in `.license-waivers.json`, or a Trivy policy exception) and reconcile it with Pack 10's unconditional decoder row and Golden Rule 9."** → **Cross-repo (Tagger), no vault decision.** The vault has zero GPL deps; there is no carve-out to design here. The Tagger lens owns the mechanism (book D4/D12).

---

## Amendment to an existing plan (no new findings)

**Amendment to S6 (Pack 9 license/SBOM gate) — v1.1 template is now usable as a starting shape; scope and gating unchanged.** v1.1's Pack 9 gate is no longer a fragment: it has `on: [pull_request, push]`, a complete step list, and all three actions as `@<40-char-commit-sha>` placeholders with "never @v0 / never @master" warnings. S6's rewrite now starts from that structure instead of rebuilding from the v1 fragment. What v1.1 does NOT change:
- (a) The placeholders are not pins — S6 still must resolve real 40-char SHAs for `anchore/sbom-action` and `aquasecurity/trivy-action`. The checkout SHA is already resolved in-repo: the forge-check draft already pins checkout `11d5960a326750d5838078e36cf38b85af677262` (Track 11's C2), so only the two scanner actions are new resolutions.
- (b) Still missing `name:`, a `permissions:` block, and step names — S6 adds them (v1.1 dropped the step `name:` labels; S6 puts them back).
- (c) The trigger adds nothing — the forge-check v2 draft already triggers on `pull_request` + `push` + `workflow_dispatch` (`~/workspace/your_files/godot4-asset-vault-forge-check-workflow.yml:68-71`), which covers v1.1's `on: [pull_request, push]` as a subset.
- (d) The `severity: "HIGH,CRITICAL"` line is still wrong (C3) — S6 still drops it and still owes the Trivy behavior verification.
- S6's gating is unchanged (needs S1 + S5 + D15); its position in the build order is unchanged; it still produces a draft file under `~/workspace/your_files/` for Glenn's browser (token-blocked). No new finding; the gap is the template's starting shape, S6 owns it.

---

## Handbook corrections — status after v1.1 (vault-relevant)

- **C2 — PARTIALLY FIXED** (was: fragment + mutable pins). Fragment answered; SHA placeholders remain. S6 amendment above.
- **C3 — STILL WRONG.** `severity: "HIGH,CRITICAL"` + `scanners: "license"` retained verbatim. S6 drops the severity line (unchanged).
- **C5 — PARTIALLY FIXED, vault N/A.** Carve-out named, not designed; Pack 10 still unconditional. Tagger-side work remains (book D4/D12).
- **C1 — FIXED, vault N/A.** AGPLv3 → GPLv3 for JUCE/Tracktion. Zero vault surface (verified above).
- **C17 — STILL WRONG (wording), vault N/A.** Pack 8 Free/Pro row unchanged. No vault flavor boundary.
- **C18 — STILL UNSOURCED.** "CISA 2026 elements" unchanged. Do not cite as a standard.
- **C6 / C19 — UNTOUCHED.** Pack 2 clean-room / Atlas #16. Cross-repo (Atlas).
- **C7–C16, C20 — stand as filed.** No v1.1 change bears on them.

---

## N/A / out of scope (stated explicitly)

- **Pack 6 JUCE/Tracktion correction (C1):** no JUCE/Tracktion code, no AGPL strings in the vault (verified above). TCS-side only.
- **Pack 9 trigger (`on: [pull_request, push]`):** already covered by the forge-check draft's existing trigger (`:68-71`). Nothing to add.
- **Pack 9 GPL carve-out (C5/D12):** zero GPL deps in the vault; S6 adopts the Hard Block tier as-is. Tagger-side only.
- **Pack 8 Free/Pro flavors (C17):** no flavor boundary in the vault. HuntingDog-side if anywhere.
- **Pack 2 clean-room (C6/C19):** N/A for the vault (Track 11). Atlas-side.
- **Book decisions D1–D10 (the book's numbering):** stand as filed in Track 11's N/A section — cross-repo, NOT vault decisions. The book's D3 maps to vault S6 + D15; the book's D10 maps to vault S1 + W2f. (Numbering warning honored: no vault decision is called "D3" or "D10" — the report's D3 is the unknown-SFX-kind call and its D10 is pip → uv.)

---

## Cross-PR flag: unchanged for #56

Verified live via `gh` (5 Dec 2026): PR **#56** (draft, open, head `docs/handbooks-oss-licensing-compliance-sbom-10pack-2026-12-04`) head SHA is `418a2a31037ea7d6c2c4e553021e474edde0d41e` — the v1.1 update in place, matching the handoff's `418a2a3`. This is an **update, not a new PR**, so the cross-PR flag does NOT change for #56. (The flag overall moves only via #58/#59 — Tracks 13/14's territory, not this track's.)

---

## Verdict contribution, header-count updates, build-order position

**Track 15 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings, no new S-plans, no new vault decisions. One amendment (S6). The delta is a book-side correction status update plus one plan-shape amendment.

**Proposed header-count updates (for the parent to apply at fold time, on top of Track 13/14's numbers — do NOT take Track 13/14's counts from this file):** **no change.** This track adds 0 to every count: verdict, plans, and decisions are exactly whatever they were after Tracks 13/14 land. If the report reads 0 BLOCKER / 15 MAJOR / 47 MINOR, 64 plans, 19 decisions when this track folds in, it reads the same afterwards.

**Proposed build-order position:** **no change.** S6 stays in its Track 11 position (after S1 + S5 + D15, steps in the forge-check draft). No new plan is sequenced.

---

## Track note

- OSS v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 1 amendment (S6: v1.1 template now usable as a starting shape; real SHAs for the two scanner actions + `permissions:` + `name:` still owed; trigger already covered by the draft) + 0 new decisions (book D11 → S6 scope under the report's D11; book D12 → Tagger-side) + correction statuses updated (C1 fixed N/A, C2 partial, C5 partial N/A, C3 still wrong, C17 still wrong N/A, C18 still unsourced, C6/C19 untouched). Head verified `aacdbe07e022e420740ccb327fcbd3191377cadd`, tree clean before and after all reads; nothing was run that writes into the repo tree. (The only writes were this findings file, outside the repo.)
