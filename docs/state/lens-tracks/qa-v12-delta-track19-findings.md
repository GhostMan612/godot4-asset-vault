# Testing / QA v1.2 delta — Track 19 findings

**Baseline:** main `aacdbe0` (`aacdbe07e022e420740ccb327fcbd3191377cadd`), same head as Tracks 1–18. **Date:** 6 Dec 2026. **Scope:** the v1.2 revision of the Testing & QA masterbook, as recorded in the notes' v1.2 changelog (`~/workspace/research_notes/qa-master-handbook-notes.md:267-365`, 2,061 lines total — was 1,863 at v1.1, +198 lines) and the raw extraction diff (`~/workspace/research_notes/qa-v12-diff/v11-v12.diff`, 26 lines total). **This is a DELTA TRACK, not a re-audit:** the v1.2 diff has exactly ONE content change site (the Pack 9 p.1 QA-M15 callout) plus one typographic re-flow; everything else is byte-identical. Track 8's v1 findings (q1 MAJOR, q2–q5), Q1–Q8 plans, R2/R13/R16/R23 amendments, decision D12, and Track 16's v1.1 delta (R2/Q8 amendments) were NOT re-audited — only the v1.2 change sites and their effect on Track 16's amendments. The book lives in this repo as draft PR #53 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Numbering note:** the book's decisions D15–D17 below are the NOTES' own numbering (continuing D11–D14 from v1.1), NOT the report's — the report's D15 is the license-gate tier and D16 is the SDXL-Turbo revenue bound. This track records NO new vault decisions (see "Book decisions — vault disposition"), so nothing here needs a D25 label. Tracks 17/18 run concurrently and may take D25+; the parent renumbers at fold time if they collide.

**Track 19 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** The delta changes nothing that is a vault defect. It yields two amendment UPDATES to Track 16's amendments (R2, Q8 — the v1.2 revision supersedes Track 16's framing on both), two verified-unchanged items (C6, C7), and one new notes correction (C10, title overstates). A no-new-findings delta is the correct result for a 26-line patch diff.

---

## Delta disposition (all ten change sites, verified)

### C1 — QA-M14 Rotation & Config-Change Resilience: UNCHANGED in v1.2 → N/A for the vault, no change

The left callout on Pack 9 p.1 (`ActivityScenario.recreate()` + `StateRestorationTester`, `SavedStateHandle` / `rememberSaveable`, zero duplicate collectors) is byte-identical to v1.1 — it appears in the diff only as context, not as a changed line (notes `:295-302`). All v1.1 caveats stand: a callout, not a section; no example test body; no CI placement; no named screens; sits on Pack 9 rather than Pack 3; the Pack 10 decoder gains NO new row (still 20 rows). Vault disposition is unchanged from Track 16: **N/A — no surface** (no Android app, no Compose UI, no screen to rotate; config read once at import, `studio_service/foundry_config.py`). Do NOT file a rotation plan for the vault. LexiForge QA-M14 remains open in code and is LexiForge's leg, not this repo's.

### C2 — QA-M15 Physical-Device Result Format: FIXED in v1.2 → R2 amendment update (no new finding)

v1.2 revises the Pack 9 p.1 bottom-right callout (notes `:303-318`). The callout now reads "QA-M15: Physical-Device Result Format **(24h Flake SLA)**" and: "Store runs in `docs/qa/device_results.json`: {`timestamp_utc`, `suite_name`, `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`, `status`}. Fix or quarantine flakes within 24 h." Verified verbatim against the raw diff (`v11-v12.diff`, lines 746–761) and the v1.2 extraction (`v12.txt:749-755`).

**Field-by-field against Track 16's R2 amendment** (which adopted the six v1.1 fields, adapted, plus timestamp + suite name):

| v1.2 printed field | Track 16 R2 amendment | Disposition |
|---|---|---|
| `timestamp_utc` | "a timestamp" added, "the book omits" | **Match — framing superseded.** The book now PRINTS the timestamp as `timestamp_utc`. Track 16's parenthetical "the two fields the book's format omits (per the notes' D11 recommendation…)" is now wrong and must be replaced: the fields are printed in-book (v1.2, C2 FIXED). |
| `suite_name` | "a suite/test name" added, "the book omits" | **Match — framing superseded.** Same as above; the name is now pinned as `suite_name`. |
| `device_model` | host/machine identifier (the analogue) | Match in spirit. The book's field is device-specific; the vault adaptation (the machine the harness ran on) stands. |
| `android_api` | dropped — no Android in the vault harness | Deliberate adaptation, no gap. v1.2 keeps the field; the vault does not carry a null field for it. |
| `git_sha` | `git_sha` (repo head at run time) | Match. |
| `cold_start_ms` | `cold_start_ms` (harness's cold timing) | Match. |
| `peak_rss_mb` | `peak_rss_mb` (`tracemalloc` peak) | Match. |
| `status` | "pass/fail evidence" (prose) | **Field name pinned, enum unstated.** v1.2 replaces the prose "pass/fail evidence" with a `status` field; no enum is given in-book (pass/fail/flaky/quarantined is the obvious reading, not stated). The R2 amendment should adopt the `status` field name and the notes' D15 recommended enum `pass \| fail \| flaky \| quarantined`. |
| storage | "versioned JSON in-repo, one file per run" (notes' D11 shape) | **Tension — resolved per repo.** v1.2 names `docs/qa/device_results.json` as a **single accumulating file**, not one file per run — that cuts against D11's recommended shape (a single file grows unboundedly and merges poorly across concurrent device runs). The notes' D15 resolves the shape per repo: adopt the v1.2 field list verbatim, decide the file shape per repo — single file is fine for the LexiForge smoke cadence (one device, few runs), one-file-per-run if the hub/vault ever record device results. The vault KEEPS one-file-per-run (D15's own recommendation for the vault), with the directory convention D15 suggests (`docs/qa/device_results/<timestamp>_<suite>.json`, adapted to the harness's results dir). The amendment must record the tension, not silently keep the old wording. |

Three further v1.1 gaps closed in one stroke: storage location specified (`docs/qa/device_results.json`, in-repo); timestamp added; suite name added. The fourth v1.1 gap (no example JSON) is closed too — the field list IS the example, printed as a JSON object. No cadence beyond "every hardware smoke run" is added, and the callout still sits on Pack 9 with no decoder row.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/` + `.github/`): **zero `cold_start_ms` / `device_model` / `peak_rss` hits anywhere** — no device-results log exists in the vault, same as LexiForge. The vault home for this format remains **R2's benchmark harness**, which already records numbers but specifies no results format. See the R2 amendment update below. This is an amendment update, not a finding: no vault defect is named, and no new Q-plan is warranted.

### C3 — Typographic re-flow only — NO CONTENT CHANGE

The Pack 9 p.1 footer line ("Testing & QA Masterbook • Pack 9 … Page 1 of 2") gains a trailing space when the page was re-typeset around the revised right callout (diff, last hunk). Same class as v1.1's C3 (flake-table column re-flow). No vault impact.

### C4 — 24-hour quarantine SLA: PARTIALLY RESTORED in v1.2 → Q8 amendment update (no new finding)

The standalone "Quarantine Policy (Zero Broken Windows)" callout is **NOT** restored — the strings "Zero Broken Windows" and "Quarantine Policy" appear nowhere in the v1.2 extraction (verified: zero hits in `v12.txt`). But the 24h number **is back in the book** as the last line of the revised QA-M15 callout: "Fix or quarantine flakes within 24 h." (verified: `v12.txt:755`). So the book now states a 24-hour SLA again — but only for flakes, inside the device-result context, not as a standalone red-build policy. The Pack 3 §3.2 flaky-test rule ("quarantine with an issue link and SLA", no number) is unchanged.

Per the notes' D16: cite the book for the 24h **flake** SLA only; keep D13 as the authority for the general rule, and do not claim the book restored the Quarantine Policy — it did not. Track 16's Q8 amendment line ("…24h is a standing workspace rule (notes D13), NOT book content: v1.1 dropped the number (C4), so the runbook cites the workspace rule, not the book") is superseded **for the flake leg only**: the flake leg can now cite the book, while the general red-build rule still cites the workspace rule. See the Q8 amendment update below.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/`): **zero `24 hour` / `24-hour` / `24h` hits anywhere in the vault.** The vault never cited the book for the number, so the partial restoration changes nothing in vault code — only the Q8 runbook citation.

### C5 — Test-Data Builders: STILL DROPPED in v1.2 — regression stands, NO vault change

Zero hits for "Test-Data Builders" / "test-data builders" / `make_user` in the v1.2 extraction (verified). No fixture-factory pattern is named anywhere. The notes' D14 (keep as standing practice) still stands. Vault check stands from Track 16: **zero `def make_` / `factory` / `Fixture` hits in `tests/`** — the vault has no giant fixtures and no builders today. No Q-plan change. Carried as standing practice; if a future test grows a giant fixture, the builder shape is the pattern to use — that is a practice note, not a plan.

### C6 — Pack 3 §4 YAML starter still tag-pinned `@v4` → VERIFIED UNCHANGED, no vault change

`actions/checkout@v4` and `actions/upload-artifact@v4` are byte-identical in v1.2 (verified: 2 hits in `v12.txt`). The internal contradiction with Pack 9 §2's SHA-pinned template stands, resolved in favor of Pack 9 as before. Two patch revisions in a row have now left it untouched (v1.1, v1.2). Track 8's C-Q1/C-Q3 already recorded this resolution, and the vault's forge-check v2 draft already uses verified SHAs. No re-verification needed, no change.

### C7 — `--cov-fail-under=80` still printed as a hard gate in three places → VERIFIED UNCHANGED, no vault change

Pack 3 §3.3 gate table, Pack 3 §4 starter, and Pack 9 §2 template all still print 80; Pack 9 §9.3's 75–85% meaningful-branch nuance also survives unchanged (notes `:336-343`). Verification note: the flag is **line-wrapped in the raw extraction** (`--cov-fail-` at end of line, `under=80` on the next), so a single-string grep for `cov-fail-under=80` returns 0 hits and must NOT be read as "fixed" — `under=80` appears **3 times** in `v12.txt` (lines 342, 361, and the third print site), confirming all three print sites survive. Q7's ratchet rule (measure first, set the floor at measured coverage, raise per PR — never impose 80 day one) stands exactly as written. No change. D12's gating of Q7 is unaffected.

### C8 — Everything else UNCHANGED

Pack 9 §2 SHA-pinned template (both pins still as verified in Track 8's C-Q1), Pack 9 §3 coverage sanity check, the Pack 10 20-row decoder (no QA-M14/QA-M15 rows added — see C-QA19-3 below), the four-pillar architecture, the Pack 10 index (still "21 Pages Total"), Packs 1–8 entire, the Top 8 Golden Rules and Templates A–C (still not reprinted, still retained in notes §10.5/§10.6).

### C9 — No other v1 correction is touched

TQ-M1 (mutation lens), TQ-M12 (golden set / Recall@K), TQ-M13 (tool-call accuracy eval), TQ-M15 (coverage measurement) are all Pack 4 / Pack 7 / Pack 9 content that v1.2 reproduces verbatim — the book neither fixes nor breaks them (notes `:352-356`). The v1 notes' standing corrections (SHA-pin resolution, 80% ratchet, Paparazzi 1.3.5 via the Graphics notes, k6 port warning, p95 template number) all still stand as written.

### C10 — NEW: title overstates the patch scope → notes correction, NO vault change

Title metadata: "Testing & QA Master — Complete 10-Pack Masterbook (v1.2 Patched: Full QA-M14/QA-M15)". "Full QA-M14/QA-M15" implies both callouts were completed, but the diff shows only the QA-M15 callout changed; QA-M14 is byte-identical to v1.1 (diff context only). The "Full" applies to M15 only. Minor, same class as the QA v1.1 metadata note. Vault impact: none — PR #53 is already retitled "… (v1.2 Patched)" (verified via `gh`, see the cross-PR note below), so the revision is visible; the book's Title metadata overstatement does not touch any vault text. Recorded as C-QA19-1 so nobody cites the title as evidence that M14 was revised.

---

## Amendments to existing plans (updates to Track 16's amendments — no new findings)

**Amendment to R2 (benchmark harness) — QA-M15 results format, UPDATED for v1.2.** This REPLACES Track 16's R2 amendment text in the report (the "the book omits" framing is superseded — v1.2 prints both fields in-book). Replacement text:

> R2's harness records each run in a versioned JSON results file with the QA-M15 field shape as printed in the book's v1.2 (C2 FIXED in v1.2): `timestamp_utc`, `suite_name`, host/machine identifier (the `device_model` analogue — the machine the harness ran on: this VM, Glenn's laptop, Moto G for the S2 device legs), `git_sha` (repo head at run time), `cold_start_ms` (the harness's cold timing — R2 already measures cold/warm), `peak_rss_mb` (`tracemalloc` peak from Track 8's R2 amendment), and `status` (the v1.2 field name for what Track 16 called "pass/fail evidence" — benchmark pass/fail + `--benchmark-compare` result; enum per the notes' D15 recommendation: `pass | fail | flaky | quarantined`, the book leaves the enum unstated). Storage: versioned JSON in-repo, one file per run — NOT the book's single accumulating file `docs/qa/device_results.json`: v1.2 prints a single-file shape, which cuts against the notes' D11 one-file-per-run recommendation, and the notes' D15 resolves the shape per repo (one-file-per-run for the vault; directory convention `docs/qa/device_results/<timestamp>_<suite>.json`, adapted to the harness's results dir). `android_api` is dropped — no Android in the vault harness; do not carry a null field for it. R2's existing acceptance (harness runs locally and in CI; k6 against a test port only) gains one line: a completed harness run writes the results JSON in this format, and a second run with the same `git_sha` + suite name is comparable field-by-field. Rides with R2 (P0, do-first — already at the front of the queue); no new plan, no new decision, no build-order change.

**Amendment to Q8 (flake-triage runbook) — record the 24h SLA, book-citable for flakes only, UPDATED for v1.2.** This REPLACES Track 16's Q8 amendment line (which said the number is NOT book content — v1.2's partial restoration supersedes it for the flake leg only). Replacement text:

> Q8's `docs/testing.md` runbook gains one line: "Quarantine SLA: fix within 24 hours or quarantine with a tracked issue — 24h is a standing workspace rule (notes D13) for red builds generally; the book now corroborates the number for flakes only (v1.2 QA-M15 callout: 'Fix or quarantine flakes within 24 h'), NOT as a standalone Quarantine Policy — the v1 Quarantine Policy callout is still gone, so the runbook cites the workspace rule for the general SLA and the book only for the flake leg." The runbook's existing scope (skip + issue + owner + re-run count, never silently retry in CI) is unchanged; only the SLA number and its citation are corrected. Rides with Q8 (already in the queue after Q7); no new plan, no new decision, no build-order change.

---

## Handbook corrections / limitations (verified against the notes and the v1.2 extraction)

- **C-QA19-1 — The v1.2 title overstates the patch scope (C10, NEW).** "Full QA-M14/QA-M15" with only M15 changed; QA-M14 is byte-identical to v1.1. Minor, notes-only. No vault action — PR #53 is already retitled "(v1.2 Patched)".
- **C-QA19-2 — C6/C7 confirmed still wrong, unchanged.** The Pack 3 `@v4` pins and the `--cov-fail-under=80` hard gate are the same two v1 errors, still present in v1.2 (notes `:334-343`; verified in the extraction — 2 `@v4` hits, `under=80` × 3, line-wrapped). Track 8's resolutions (copy Pack 9's SHA-pinned template, not Pack 3's starter; ratchet, don't impose 80) stand unchanged.
- **C-QA19-3 — The Pack 10 decoder still has no QA-M14/QA-M15 rows.** Still 20 rows, byte-identical to v1 (notes `:344-348`; the v1.2 callout adds no decoder row). The two patterns are findable only via the Pack 9 p.1 callouts, not via the triage sheet. Book limitation, not a vault gap: Track 8's C-Q2 (strict superset, 20 rows) still stands.

---

## N/A / out of scope (stated explicitly)

- **QA-M14 rotation (C1):** no vault surface — see the disposition above. Android-native APIs, no Android app in the vault, no Godot rotation shape in the book.
- **Packs 1–8 entire, Pack 9 §2/§3, Pack 10:** byte-identical in v1.2 (C8) — NOT re-audited, per the delta brief.
- **Test-data builders (C5):** no vault fixture to convert — zero builder/factory hits in `tests/`; carried as standing practice only.
- **The 24h SLA as a general book citation (C4):** the book restores the number for flakes only; the general red-build rule still cites the workspace rule (D13). The Q8 amendment update records the split citation.
- **LexiForge QA-M14 / QA-M15 legs:** still open in LexiForge code (zero hits at main `20a91db`, per the notes) — cross-repo, not vault work. The notes' D12 (rotation shape adoption) is LexiForge-scoped.

---

## Book decisions — vault disposition

The notes' v1.2 decisions D15–D17 (notes `:2034-2061`) map to the vault as follows:

- **Notes D15 (adopt the v1.2 QA-M15 format exactly as printed, or keep D11's one-file-per-run shape?) → R2 amendment update, not a vault decision.** The field list is adopted verbatim (adapted: host/machine id for `device_model`, `android_api` dropped, `status` enum per D15's recommendation); the file shape is decided per repo, and D15's own recommendation for the vault is one-file-per-run — adopted in the R2 amendment update above. No Glenn decision is needed beyond R2 itself, which is already in the queue.
- **Notes D16 (can the book now be cited for the 24h number?) → Q8 amendment update, not a vault decision.** Cite the book for the 24h **flake** SLA only; keep D13 as the authority for the general rule, and do not claim the book restored the Quarantine Policy — it did not. Adopted in the Q8 amendment update above.
- **Notes D17 (delta track for the v1.2 lens, not a full re-audit) → this track itself.** One content change site; everything else byte-identical; v1/v1.1 findings stand as filed. Not a vault decision.

No new vault decision is recorded by this track. The report's D12 (test-runner + dev-dependency policy) is untouched by the delta — Q1, Q3, Q7, and the shuffle half of Q8 remain gated on it, and v1.2 changes nothing about the dependency question.

---

## Verdict contribution, header-count updates, build-order position

**Track 19 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings; two amendment updates to existing plans (R2, Q8); no new plans; no new decisions.

**Proposed header-count updates (for the parent to apply at fold time, on top of the current report numbers — 0 BLOCKER / 16 MAJOR / 50 MINOR, 68 plans, 24 decisions after Tracks 1–18): no change** — this track adds 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions. The R2 and Q8 amendment updates ride with their host plans, which are already counted.

**Proposed build-order position:** no change — no new plans to sequence. The R2 amendment update rides with R2 (P0, do-first, already at the front of the queue); the Q8 amendment update rides with Q8 (already in the queue after Q7). Full order otherwise unchanged.

---

## Cross-PR flag: PR #53 verified — NO change for this track

Verified live via `gh` (6 Dec 2026): PR **#53** (draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`) has head commit **`afe49cb6216dd012df5f3539e3391fd835ed2533`** — the v1.2 update in place, matching the placement's `afe49cb`. Title already "… (v1.2 Patched)". This is an update to an existing handbook PR, not a new PR: **the cross-PR flag does NOT change for #53** (stays TWELVE, #48→#59). Placement note from the notes (`:329-332`, `:2047-2050`): the v1.2 update swaps the PDF in place on the branch and retitles the PR — the version marker is metadata-only, so without the retitle the revision is invisible; the retitle has already happened.

---

## Track note

- Testing/QA v1.2 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 2 amendment updates (R2 results format now cites the printed v1.2 shape with `status` field + one-file-per-run kept per D15; Q8 24h SLA now split-cited: book for flakes only, workspace rule for the general rule) + 0 new plans + 0 new decisions + 3 handbook corrections/limitations (title overstates the patch scope; C6/C7 still wrong, unchanged; decoder still has no QA-M14/QA-M15 rows). Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: the v1.2 diff itself is 26 lines with one content change site — a no-new-findings delta is the expected outcome for a patch of this size, and this track does not pad it into findings.)
