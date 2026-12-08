# Testing / QA v1.1 delta — Track 16 findings

**Baseline:** main `aacdbe0` (`chore(nits-sweep): fix or document the P45 minors`), same head as Tracks 1–15. **Date:** 5 Dec 2026. **Scope:** the v1.1 revision of the Testing & QA masterbook, as recorded in the notes' v1.1 changelog (`~/workspace/research_notes/qa-master-handbook-notes.md:29-140`, 1,863 lines total — was 1,611 at v1, +252 lines) and its inline v1.1 amendments. **This is a DELTA TRACK, not a re-audit:** the v1.1 diff is 43 lines total with exactly ONE content change site (two callouts on Pack 9 p.1) plus one typographic re-flow; everything else is byte-identical. Track 8's v1 findings (q1 MAJOR, q2–q5), Q1–Q8 plans, R2/R13/R16/R23 amendments, and decision D12 were NOT re-audited. The book lives in this repo as draft PR #53 — out of scope, untouched; its head commit is verified below. No file was modified, no branch checked out, no PR opened, no merge. Repo verified clean at `aacdbe0` before and after all reads.

**Numbering note:** the book's decisions D11–D14 below are the NOTES' own numbering (first numbered decisions recorded for this set, continuing the batch numbering), NOT the report's — the report's D11 is SHA pinning + Dependabot and D12 is the test-runner policy. This track records NO new vault decisions (see "Book decisions — vault disposition"). Nothing in this file needs a D20+ label.

**Track 16 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** The delta changes nothing that is a vault defect. It yields two amendments to existing plans (R2, Q8), two verified-unchanged items (C6, C7), and one book-limitation note (decoder has no QA-M14/QA-M15 rows). A no-new-findings delta is the correct result for a 43-line patch diff.

---

## Delta disposition (all nine change sites, verified)

### C1 — QA-M14 Rotation & Config-Change Resilience (NEW) → N/A for the vault

v1.1 adds the Pack 9 p.1 bottom-left callout (notes `:52-66`): assert `ActivityScenario.recreate()` and Compose `StateRestorationTester` survive screen rotation, dark-mode flips, and process death via `SavedStateHandle` / `rememberSaveable`, with zero duplicate collectors. The notes' own re-verification is LexiForge-scoped (zero hits at LexiForge main `20a91db`; the book's D12 adopts the shape for the LexiForge QA-M14 leg, explicitly Android-native — "the shape is Android-native; Flutter rotation needs a `pumpAndSettle` + `didChangeDependencies` equivalent, which is NOT in this book").

Vault disposition: **N/A — no surface.** The vault has no Android app, no Compose UI, no `ActivityScenario`, no `StateRestorationTester` — the entire API surface the callout names is absent. The vault is Python CLI/MCP/REST + Godot assets with no UI at all; there is no screen to rotate and no `rememberSaveable` state to restore. The closest conceptual echo — config-change resilience — has no vault analogue either: the vault reads config once at import (`studio_service/foundry_config.py`) and has no runtime config-change handling to test. The Godot side has no test harness at all (Track 8's N/A: visual regression belongs to the S2 headless-load legs, not to a Python test), and the book gives no Godot rotation shape. Do NOT file a rotation plan for the vault; do NOT extend the book's D12 to the vault. LexiForge QA-M14 remains open in code and is LexiForge's leg, not this repo's.

### C2 — QA-M15 Physical-Device Result Format (NEW) → amendment to R2 (no new finding)

v1.1 adds the Pack 9 p.1 bottom-right callout (notes `:67-80`, inline amendment `:627-629`): record every hardware smoke run in a versioned table/JSON with six fields — `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`, and pass/fail evidence. The notes flag two gaps in the format itself: **no timestamp and no test/suite name** ("a result without a time field is unauditable across runs", see the notes' D11), and no storage location, no example JSON, no cadence beyond "every hardware smoke run". The notes' D11 recommends adopting the six fields extended with a timestamp and a test/suite name, stored as versioned JSON in-repo, one file per smoke run.

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/` + `.github/`): **zero `cold_start_ms` / `device_model` / `peak_rss` hits anywhere** — no device-results log exists in the vault, same as LexiForge. The vault home for this format is **R2's benchmark harness**, which already records numbers but specifies no results format: R2's scope (report `:166`) commits baselines and runs a CI job with `--benchmark-save` + `--benchmark-compare-fail`, and Track 8's R2 amendment (report `:972`) adds `tracemalloc` peak-RSS + top-10 allocation reporting and records the already-measured `verify_assets.py` baselines (6.21 s cold / 1.74 s warm) as the harness's first baseline numbers. What neither specifies is the recorded-results format — QA-M15 supplies it. See the R2 amendment below. This is an amendment, not a finding: no vault defect is named, and no new Q-plan is warranted (the format rides the harness that already exists as a plan).

### C3 — Pack 9 p.1 flake table: typographic re-flow only → no change

The 5-row flake table (Shared State / Wall Clock-TZ / Fixed TCP Ports / Blind `sleep()` / Live Network) is byte-identical in content in v1.1; only column widths shifted (notes `:81-83`). No vault impact. Track 8's q4 (fixed port 18787, decoder row 6) is untouched by this change.

### C4 — 24-hour quarantine SLA DROPPED → workspace rule carried, NO vault change

v1's Pack 9 p.1 callout ("Fix flakes within 24 hours or quarantine with a tracked issue — never let red builds become normal") appears nowhere in v1.1 (notes `:84-96`, `:1641-1647`). "Quarantine" survives only in Pack 3 §3.2's flaky-test rule ("quarantine with an issue link and SLA") — with **no number attached**. The notes record this as a regression in the book, not a fix, and carry the rule as a standing workspace rule (notes' D13, `:1851-1855`: "Keep the 24-hour quarantine SLA as a standing workspace rule… the book's silence does not repeal it, but do not cite the book for the number anymore").

Vault check (verified by grep over `tools/` + `studio_service/` + `tests/` + `docs/`): **zero `24 hour` / `24-hour` / `24h` hits anywhere in the vault.** Track 8's Q8 runbook (report `:955-968`) says "quarantine it (skip + issue + owner + re-run count), never silently retry it in CI" — **no number attached**. So the dropped SLA changes nothing in the vault: no Q-plan text cites the book for the number, and the v1 notes' Pack 9 §9.1 Glenn line the changelog flags as weakened (PR-B "past that window", notes `:91`) is a LexiForge line, not a vault line — no such phrase exists in Track 8's section. The one delta action is the Q8 amendment below: record the 24h SLA in the runbook as a workspace rule, explicitly NOT citing the book. The rule is carried forward; the citation is corrected.

### C5 — Test-data builders DROPPED → standing practice, NO vault change

v1's `make_user(role="admin")` factory-function callout is gone entirely from v1.1 — no replacement anywhere (notes `:97-101`, `:1648-1653`). The notes record the pattern as sound and already in use (Tagger golden fixtures, hub factories) and carry it as standing practice (notes' D14, `:1856-1859`).

Vault check (verified by grep over `tests/`): **zero `def make_` / `factory` / `Fixture` hits** — the vault has no giant fixtures and no builders today. Q4's golden-files work moves inline goldens to `tests/golden/*.json` (golden-file, not builder pattern); the regenerate script re-captures goldens from current code, which needs no fixture factory. No Q-plan change. Carried as standing practice; if a future test grows a giant fixture, the builder shape is the pattern to use — that is a practice note, not a plan.

### C6 — Pack 3 §4 YAML starter still tag-pinned `@v4` → VERIFIED UNCHANGED, no vault change

`actions/checkout@v4` and `actions/upload-artifact@v4` are byte-identical in v1.1 (notes `:102-108`, `:728-730`, `:1578-1579`). The internal contradiction with Pack 9 §2's SHA-pinned template stands, resolved in favor of Pack 9 as before; the v1.1 patch did not touch it. Track 8's C-Q1/C-Q3 already recorded this resolution, and the vault's forge-check v2 draft already uses verified SHAs. No re-verification needed, no change.

### C7 — `--cov-fail-under=80` still printed as a hard gate in three places → VERIFIED UNCHANGED, no vault change

Pack 3 §3.3 gate table, Pack 3 §4 starter, and Pack 9 §2 template all still print 80; Pack 9 §9.3's 75–85% meaningful-branch nuance also survives unchanged (notes `:109-113`, `:1589-1592`). Q7's ratchet rule (measure first, set the floor at measured coverage, raise per PR — never impose 80 day one) stands exactly as written; the book still presents 80 as a drop-in gate in the templates. No change. D12's gating of Q7 is unaffected.

### C8 — Everything else UNCHANGED

Pack 9 §2 SHA-pinned template (both pins still as verified in Track 8's C-Q1), Pack 9 §3 coverage sanity check, the Pack 10 20-row decoder (no QA-M14/QA-M15 rows added — see the decoder note below), the four-pillar architecture, the Pack 10 index (still "21 Pages Total"), Packs 1–8 entire, the Top 8 Golden Rules and Templates A–C (still not reprinted, still retained in notes §10.5/§10.6).

### C9 — No other v1 correction is touched

TQ-M1 (mutation lens), TQ-M12 (golden set / Recall@K), TQ-M13 (tool-call accuracy eval), TQ-M15 (coverage measurement) are all Pack 4 / Pack 7 / Pack 9 content that v1.1 reproduces verbatim — the book neither fixes nor breaks them (notes `:121-123`). The v1 notes' standing corrections (SHA-pin resolution, 80% ratchet, Paparazzi 1.3.5 via the Graphics notes, k6 port warning, p95 template number) all still stand as written.

---

## Amendments to existing plans (no new findings)

**Amendment to R2 (benchmark harness) — QA-M15 results format.** R2's harness records each run in a versioned JSON results file with the QA-M15 field shape, adapted for the vault: host/machine identifier (the `device_model` analogue — the machine the harness ran on: this VM, Glenn's laptop, Moto G for the S2 device legs), `git_sha` (repo head at run time), `cold_start_ms` (the harness's cold timing — R2 already measures cold/warm), `peak_rss_mb` (`tracemalloc` peak from Track 8's R2 amendment), and pass/fail evidence (benchmark pass/fail + `--benchmark-compare` result) — **plus a timestamp and a suite/test name**, the two fields the book's format omits (per the notes' D11 recommendation; a result without a time field is unauditable across runs). Storage: versioned JSON in-repo, one file per run (the notes' D11 recommended shape). `android_api` is dropped — no Android in the vault harness; do not carry a null field for it. R2's existing acceptance (harness runs locally and in CI; k6 against a test port only) gains one line: a completed harness run writes the results JSON in this format, and a second run with the same `git_sha` + suite name is comparable field-by-field. Rides with R2 (P0, do-first — already at the front of the queue); no new plan, no new decision, no build-order change.

**Amendment to Q8 (flake-triage runbook) — record the 24h SLA as a workspace rule.** Q8's `docs/testing.md` runbook gains one line: "Quarantine SLA: fix within 24 hours or quarantine with a tracked issue — 24h is a standing workspace rule (notes D13), NOT book content: v1.1 dropped the number (C4), so the runbook cites the workspace rule, not the book." The runbook's existing scope (skip + issue + owner + re-run count, never silently retry in CI) is unchanged; only the SLA number and its citation are added. Rides with Q8 (already in the queue after Q7); no new plan, no new decision, no build-order change.

---

## Handbook corrections / limitations (verified against the notes)

- **C-QA16-1 — The Pack 10 decoder has no QA-M14/QA-M15 rows.** The decoder is still 20 rows, byte-identical to v1 (notes `:1656-1660`). The two new patterns are findable only via the Pack 9 p.1 callouts, not via the triage sheet — an audit matching a rotation or device-result symptom to a decoder row will not find them there. This is a book limitation, not a vault gap: Track 8's C-Q2 (strict superset, 20 rows) still stands; the decoder simply did not grow with the patch.
- **C-QA16-2 — The v1.1 version marker is metadata-only.** "v1.1" / "Patched" appear in the PDF Title (`Testing & QA Master — Complete 10-Pack Masterbook (v1.1 Patched: QA-M14 & QA-M15)`) and nowhere in the body text (notes `:43-50`, `:1653-1655`). A printed copy is indistinguishable from v1. Placement must retitle PR #53 "… (v1.1 Patched)" — see the cross-PR note below.
- **C-QA16-3 — C6/C7 confirmed still wrong, unchanged.** The Pack 3 `@v4` pins and the `--cov-fail-under=80` hard gate are the same two v1 errors, still present in v1.1 (notes `:102-113`). Track 8's resolutions (copy Pack 9's SHA-pinned template, not Pack 3's starter; ratchet, don't impose 80) stand unchanged.

---

## N/A / out of scope (stated explicitly)

- **QA-M14 rotation (C1):** no vault surface — see the disposition above. Android-native APIs, no Android app in the vault, no Godot rotation shape in the book.
- **Packs 1–8 entire, Pack 9 §2/§3, Pack 10:** byte-identical in v1.1 (C8) — NOT re-audited, per the delta brief.
- **Test-data builders (C5):** no vault fixture to convert — zero builder/factory hits in `tests/`; carried as standing practice only.
- **The 24h SLA as a book citation (C4):** the book no longer carries it; the vault never cited it. The Q8 amendment records it as a workspace rule instead.
- **LexiForge QA-M14 / QA-M15 legs:** still open in LexiForge code (zero hits at main `20a91db`, per the notes) — cross-repo, not vault work. The notes' D12 (rotation shape adoption) is LexiForge-scoped.

---

## Book decisions — vault disposition

The notes' v1.1 decisions D11–D14 (notes `:1838-1859`) map to the vault as follows:

- **Notes D11 (adopt the QA-M15 format + storage place) → R2 amendment, not a vault decision.** The format is adopted as specified in the R2 amendment above (six fields adapted, plus timestamp + suite name, versioned JSON in-repo, one file per run). No Glenn decision is needed beyond R2 itself, which is already in the queue and gated on D12 (test-runner) via its `pytest-benchmark` note.
- **Notes D12 (adopt the QA-M14 rotation shape) → LexiForge, not vault.** Explicitly scoped to the LexiForge QA-M14 leg (orb? EditorScreen?) and the Tagger/Recovery Flutter leg. No vault surface; no vault decision.
- **Notes D13 (keep the 24h quarantine SLA as a standing workspace rule) → Q8 amendment, not a vault decision.** The rule is carried forward; the Q8 amendment records it with the correct citation. No Glenn decision needed.
- **Notes D14 (keep test-data builders as standing practice) → standing practice, not a vault decision.** No vault fixture to convert; no plan, no decision.

No new vault decision is recorded by this track. The report's D12 (test-runner + dev-dependency policy) is untouched by the delta — Q1, Q3, Q7, and the shuffle half of Q8 remain gated on it, and v1.1 changes nothing about the dependency question.

---

## Verdict contribution, header-count updates, build-order position

**Track 16 verdict contribution: 0 BLOCKER, 0 MAJOR, 0 MINOR new.** No new findings; two amendments to existing plans (R2, Q8); no new plans; no new decisions.

**Proposed header-count updates (for the parent to apply at fold time, on top of Track 13's numbers — do NOT apply Track 13's counts from this file):** verdict, plans, and decisions **unchanged by this track** — add 0 BLOCKER, 0 MAJOR, 0 MINOR, 0 plans, 0 decisions to whatever Track 13 lands. The R2 and Q8 amendments ride with their host plans, which are already counted.

**Proposed build-order position:** no change — no new plans to sequence. The R2 amendment rides with R2 (P0, do-first, already at the front of the queue); the Q8 amendment rides with Q8 (already in the queue after Q7). Full order otherwise unchanged.

---

## Cross-PR flag: PR #53 verified — NO change for this track

Verified live via `gh` (5 Dec 2026): PR **#53** (draft, open, head `docs/handbooks-testing-qa-10pack-2026-12-04`) has head commit **`f5407f38c56cee0aac01053784d1ca15318c2d87`** — the v1.1 update in place, matching the handoff's `f5407f3`. This is an update to an existing handbook PR, not a new PR: **the cross-PR flag does NOT change for #53.** (PRs #58 and #59 are new handbook PRs — Tracks 13/14 own their flag updates; the parent folds those.) Placement note from the notes (`:1653-1655`, `:1823-1825`): the v1.1 update swaps the PDF in place on the branch and retitles the PR "… (v1.1 Patched)" — the version marker is metadata-only, so without the retitle the revision is invisible.

---

## Track note

- Testing/QA v1.1 delta track: 0 BLOCKER, 0 MAJOR, 0 MINOR new + 2 amendments (R2 results format, Q8 24h SLA as workspace rule) + 0 new plans + 0 new decisions + 3 handbook corrections/limitations (decoder has no QA-M14/QA-M15 rows; version marker metadata-only; C6/C7 still wrong, unchanged). Head verified `aacdbe0`, tree clean before and after all reads; nothing was run that writes into the repo tree. (Note: the v1.1 diff itself is 43 lines with one content change site — a no-new-findings delta is the expected outcome for a patch of this size, and this track does not pad it into findings.)
