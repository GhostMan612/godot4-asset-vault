# Golden files (`tests/golden/`)

Expected values for the test suite live here as data, not as literals
in test files (Q4). A deliberate behaviour change is a one-command
regenerate plus a diff a reviewer can read:

```sh
python3 tools/regen_goldens.py            # regenerate everything
python3 tools/regen_goldens.py --check    # verify the checked-in files match current code (exit 1 if stale)
```

`tools/regen_goldens.py` re-captures `shared_image_helpers.json`
from the current production code and regenerates the PF1
asset-budget fixtures from `asset_budgets/manifest.json`. It leaves
the R23 golden eval set (`forge_plan_cases.jsonl`) alone — that is a
hand-written eval, not re-capturable from code.

The in-directory guide is `tests/golden/README.md`; the layout is
guarded by `tests/test_golden_files.py`, which runs the `--check`
form on every suite run. The theme-normal-map drift note lives in
`shared_image_helpers.json` under `notes.theme_normal_map`, attached
to the golden it covers.
