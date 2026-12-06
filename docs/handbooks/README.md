# Testing / QA Master Complete 10-Pack Masterbook (Dec 2026)

Reference set handed over by Glenn, 4 Dec 2026. Keep in repo so any agent working the vault can read the same source.

- `testing_qa_complete_masterbook_v1_2.pdf` — Testing / QA Master Complete 10-Pack Masterbook **(v1.2 Patched: Full QA-M14/QA-M15, 6 Dec 2026)**, 21 pp. Replaces the v1.1 file (removed from the branch).

Fit here: Pack 4 (adoption — zero PBT/mutation tooling anywhere; highest ROI: vault pack/unpack round-trip), Pack 8 (k6 + tracemalloc soak — zero hits today; Godot orphan-node soak), Pack 9 (flake triage + SHA CI). 227 tests OK, verifier PASS, MCP self-test PASSED; reconciliation COMPLETE.

Corrections: internal contradiction resolved in favor of Pack 9 (Pack 3 §4 CI starter is tag-pinned @v4 while Pack 9 §2 template is SHA-pinned — both Pack 9 pins VERIFIED real: checkout v4.2.2, upload-artifact v4.6.2 19 Mar 2025; first CI template in any handbook SHA-pinned as printed). Decoder is a strict superset — no regression. Pack 8's p95<150 ms is a template number, not a measured baseline; its k6 example port 8000 is a placeholder — the Perf notes' 8787 production-port warning still stands.

Working notes (tuned to this repo): `~/workspace/research_notes/qa-master-handbook-notes.md` (627 → 1,611 lines; v1.1 section added, 1,611 → 1,863 lines) on Phoenix's side.

## v1.1 (5 Dec 2026) — Patched (QA-M14 & QA-M15)

A full revised book at the same 21-page count (v1 was already 21 pp). The
whole diff is 43 lines with **one content change site**; everything else is
byte-identical including the decoder, index, and both CI templates.
"v1.1"/"Patched" appear nowhere in the body text — the revision is
identifiable only via metadata or the filename, so the PR is retitled.

- **QA-M14 callout, Pack 9 p.1 — NEW, gap FIXED.** Assert
  `ActivityScenario.recreate()` + `StateRestorationTester` survive rotation,
  dark-mode flips, process death via `SavedStateHandle`/`rememberSaveable`,
  zero duplicate collectors. All four APIs are real. Caveats: a callout, not
  a section — no example test body, no CI placement; sits on Pack 9 rather
  than Pack 3; the decoder gains no row for it.
- **QA-M15 callout, Pack 9 p.1 — NEW, gap FIXED.** Versioned table/JSON:
  `device_model`, `android_api`, `git_sha`, `cold_start_ms`, `peak_rss_mb`,
  pass/fail evidence. Caveats: no storage location, no example JSON, **no
  timestamp and no test/suite name** in the field list.
- **REGRESSIONS — dropped from the book, carried as workspace rules:**
  the "Quarantine Policy (Zero Broken Windows)" 24-hour SLA ("fix flakes
  within 24 hours or quarantine") appears nowhere in v1.1, and the
  "Test-Data Builders Over Giant Fixtures" (`make_user(role="admin")`)
  pattern was dropped entirely.
- **Still wrong, unchanged:** Pack 3 §4 YAML starter still pins
  `actions/checkout@v4` / `actions/upload-artifact@v4` (internal
  contradiction with Pack 9 §2 stands, resolved in favor of Pack 9 as
  before); `--cov-fail-under=80` still printed as a hard gate (ratchet rule
  stands).

**Delta track, not a full re-audit** — verify the QA-M14 shape against the
still-open rotation gap and the QA-M15 format against the still-open
device-result gap, and record the two dropped callouts as regressions to
carry as workspace rules.

## v1.2 (6 Dec 2026) — Patched (Full QA-M14/QA-M15)

A full revised book at the same 21-page count (v1 and v1.1 were already
21 pp). Exactly **ONE content change site**; everything else byte-identical.

- **C2 FIXED — the Pack 9 p.1 QA-M15 callout is revised.** The field list
  now names a concrete storage location (`docs/qa/device_results.json`) and
  adds the two missing fields: `timestamp_utc` and `suite_name`. A full JSON
  object is now printed as an example. The QA-M15 gap is now closed in-book
  in full, not thinly.
- **C4 PARTIALLY RESTORED** — the 24-hour quarantine SLA is back, but for
  flakes only ("fix within 24 hours or quarantine") — the broken-windows
  framing is not restored. Still carried as a workspace rule for the
  broader policy.
- **C5 STILL DROPPED** — "Test-Data Builders Over Giant Fixtures" remains
  absent entirely; still carried as standing practice.
- **C6/C7 STILL WRONG, unchanged** — Pack 3 §4 YAML starter still pins
  `actions/checkout@v4` / `actions/upload-artifact@v4`; `--cov-fail-under=80`
  still printed as a hard gate (ratchet rule stands).
- **C10 (new)** — the v1.2 title overstates: "Full QA-M14/QA-M15" implies
  full sections, but QA-M14 is still only a callout (no example test body,
  no CI placement, no decoder row) and the QA-M15 example is a single
  object, not a schema. Do not quote the title as the scope.

Decisions D15–D17 (new): D15 adopt the v1.2 `docs/qa/device_results.json`
format (with `timestamp_utc` + `suite_name`) as the vault's device-result
recording shape; D16 keep the 24-hour flake SLA as a workspace rule
(broader broken-windows policy unchanged); D17 delta track, not a full
re-audit.

**Delta track, not a full re-audit** — verify the revised QA-M15 callout
against the still-open device-result gap and confirm the C4 partial
restoration covers only flakes.
