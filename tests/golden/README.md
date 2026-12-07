# Golden values (`tests/golden/`) — Q4

Expected values live here as data, not as literals in test files. A
deliberate behaviour change is a one-command regenerate plus a diff a
reviewer can read:

```sh
python3 tools/regen_goldens.py            # regenerate everything
python3 tools/regen_goldens.py --check    # verify the checked-in files match current code (exit 1 if stale)
python3 tools/regen_goldens.py --golden shared_image_helpers   # one set only
python3 tools/regen_goldens.py --golden asset_budgets           # one set only
```

## What lives here

| File | Owner | Regenerated? |
| --- | --- | --- |
| `shared_image_helpers.json` | `tests/test_shared_image_helpers.py` | Yes — re-captured from current production code on every run. |
| `asset_budgets/` | PF1 (asset-budget linter, gated on D23 — not built here) | Yes — binary fixtures are generated from `asset_budgets/manifest.json`; edit the manifest, then regenerate. Never hand-edit the binaries. |
| `forge_plan_cases.jsonl` | R23 golden tool-selection eval | **No** — a hand-written eval set, not re-capturable from code. The regenerate script deliberately leaves it alone. |
| `mcp_tools_list.json` | B3 tools/list schema snapshot | Yes — re-captured from current server code (`tools/regen_goldens.py --golden mcp_tools_list`). |
| `mcp_transcripts.jsonl` | B3 golden transcript replay | Yes — the six self-test calls replayed through `handle_message`, recorded with the forge-config env vars scrubbed (same regen command). |

## Notes

- The theme normal map carries an intentional, documented drift: the
  old `build_theme_packs` algorithm (RGB avg, strength 1.6) was
  replaced by the canonical L-channel strength-2 form. The note lives
  in `shared_image_helpers.json` under `notes.theme_normal_map`,
  attached to the golden it covers — not in a comment somewhere else.
- The WAV goldens are the seeded-TPDF-dithered outputs (T1, Dec 2026);
  see `notes.wav` in the same file for the pre-dither values.
- `tests/test_golden_files.py` guards this layout: the JSON schema,
  the drift note, the absence of any `vault-wt` worktree reference,
  the budget fixtures matching their manifest, and a
  `regen_goldens.py --check` run on every suite run.
- The old worktree file (`~/workspace/vault-wt/p43-goldens.json`) is
  gone as a reference: these files are the source of truth, and they
  reproduce from a clean checkout with no worktree present.
