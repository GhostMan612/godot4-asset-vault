# Contributing to godot4-asset-vault

This document records the working rules for this repo: how a change gets
in, what the automation token can and cannot do, and the operating rules
the reconciliation program actually runs under. The rules here were
previously recorded only in workspace memory (`~/AGENTS.md` /
`~/MEMORY.md`); they are written down here so anyone cloning the vault
sees the same procedure.

Sources: every rule below is quoted with its source. The merge loop and
Rules 9–12 come from Glenn's Rules 9–12 as recorded in the audit notes
(§10.4) and the Track 7 Git/CI-CD section of the
`godot4-asset-vault-perf-mcp-lens-audit-2026-12-04.md` audit report
(finding G3). The Pack 5 / Pack 6 operating rules come from the Track 12
amendment to G3 in the same report. The MCP-header rule comes from the
Track 13 (TypeScript MCP) amendment to G3 in the same report.

## The merge loop

Every change lands through the same loop, no exceptions:

1. **Draft first.** Open the PR as a draft (`gh pr create --draft`).
   Draft PRs cannot be merged via the API, so a draft is never
   mergeable by accident.
2. **Mark ready.** Mark the draft ready for review (`gh pr ready`)
   only when the work is complete.
3. **Verify green head + MERGEABLE/CLEAN.** Re-verify after marking
   ready: the PR head must be green and the PR must be
   `MERGEABLE` / `mergeable_state: clean`. Never merge on "no run yet".
   This repo has no PR CI by design — the only workflow
   (`.github/workflows/generate-assets.yml`) has no `pull_request`
   trigger — so "green" here means the full local test suite passes
   (see [Tests](#tests)) and `gh pr checks` reports no failing checks.
4. **Squash-merge.** Merge with `gh pr merge --squash`.
5. **Verify the merge commit on main.** Confirm the merge commit
   landed on `main` (`git fetch origin` + `git rev-parse origin/main`)
   before doing anything else.
6. **Delete the branch as a separate step.** Only after the merge is
   confirmed, delete the branch in its own command. Never chain the
   delete after the merge.

### Rule 11 — never chain a branch delete after a merge

Source: Glenn's Rule 11 (audit notes §10.4; G3 plan).

The LexiForge PR #23 incident is why this is a rule: a failed draft-PR
merge was followed by a chained branch delete, which removed the PR's
head branch and auto-closed the PR. The branch had to be restored from
`pull/23/head` and the PR reopened. So: confirm the merge first, then
delete, as two separate steps. There is no chained merge-plus-delete
command anywhere in this document, by design.

### Rule 10 — mark ready before API merge

Source: Glenn's Rule 10 (audit notes §10.4; G3 plan).

Draft PRs cannot be merged via the API at all. A draft must be marked
ready for review first, and MERGEABLE/CLEAN re-verified after marking
ready, before any merge call.

### Rule 9 — token scope: workflow files are draft-from-here

Source: Glenn's Rule 9 (audit notes §10.4; G3 plan).

This VM's token cannot touch `.github/workflows/*` (verified 30 Nov
2026: tree creation 404s on workflow entries while identical calls
succeed for other paths). Workflow edits are therefore delivered as
draft files for Glenn to apply via browser (or with a workflow-scoped
token) — never fought from this VM. Route around it instead, e.g. by
folding a check into an existing test. This rule also covers
`.github/dependabot.yml`-adjacent scope questions: if a push 404s on a
`.github/` path, deliver a draft and stop, do not retry around the
token.

### Rule 12 — 2,000 minutes/month CI cap

Source: Glenn's Rule 12 (audit notes §10.4; G3 plan).

The 2,000 min/month GitHub Actions cap governs matrix size,
`fail-fast`, and every new workflow leg. Do not add a matrix leg, a
new job, or a new workflow without accounting for its minutes against
the cap. A workflow change that spends minutes without a decision
behind it is out of scope.

## Before opening a PR: the bleed check

Source: G3 finding (Track 7 Git/CI-CD section).

Before opening a PR, run the pre-PR bleed check so a change from
another task does not ride along:

```sh
git diff --name-only origin/main...HEAD
```

Every file listed must belong to this PR's scope. If it does not,
split it out or stop and ask.

## Worktree discipline

Source: G3 finding (Track 7 Git/CI-CD section); Pack 5 "1 Git Job per
Clone" (Track 12 amendment to G3).

- One worktree per task: `git worktree add` a fresh worktree for each
  PR (the reconciliation used `~/workspace/vault-wt/`), and remove it
  after the branch is pruned.
- **1 Git Job per Clone** (Pack 5): one worktree per task, no
  shared-clone parallel builds. Two tasks never build in the same
  clone at the same time; parallel work means parallel worktrees.
- When a regression needs bisecting, use `git bisect run` — it is the
  regression tool for this repo, not ad-hoc reverting.

## Handoffs: disk, not live memory

Source: Pack 6 disk-handoff rule (Track 12 amendment to G3).

Handoffs between agents are self-contained prompts written to disk,
not live-memory handoffs. A handoff must carry everything the next
agent needs — repo, branch, head SHA, plan text, acceptance — so the
work survives a session boundary without the previous agent's memory.

## Never paste MCP book auth headers unverified

Source: Track 13 (TypeScript MCP) amendment to G3 (audit notes D9);
handbook corrections C-B1 and C-TS7.

Every bridge snippet's auth header must be verified against the target
service's code before it is copied. A snippet whose header was not
verified against code is not paste-ready, however plausible it looks.
Copy the shape, never the header.

This is the third printing of the same error class across the MCP
books: set #52 invented `X-Bridge-Token` (C-B1); the TypeScript MCP
book printed `X-API-Key` (C-TS7). Both 401 against the vault. The
vault's real headers, verified in code, are:

- `X-Vault-API-Key: <key>`, or
- `Authorization: Bearer <key>`

Verified in `studio_service/vault_rest_api.py` (`_require_auth`,
lines 94–104 on current main; the audit cited lines 57–72 on an older
head — same check, moved by later edits). Pasted verbatim against the
vault, the books' examples 401.

## Tests

The suite is stdlib `unittest` — no pytest, no new dependencies.
The test-runner decision (D12) belongs to Glenn; do not adopt pytest
in a PR.

Run the full suite before opening a PR (458 tests as of the A2 merge;
the count moves — report the count you ran):

```sh
mkdir -p ~/workspace/vault-load-scratch/tmp
TMPDIR=~/workspace/vault-load-scratch/tmp python3 -m unittest discover -s tests -v
```

`TMPDIR` matters: the shared `/tmp` tmpfs (512 MB) has filled up
during earlier runs and caused `Errno 28` flakes in tests that use
`tempfile`. Point `TMPDIR` at the scratch dir above.

All tests must pass. A docs-only change still runs the suite — verify
nothing broke rather than assuming it.

## What not to do

- Do not push directly to `main`. All changes go through the merge
  loop above.
- Do not edit `.github/workflows/*` from this VM (Rule 9).
- Do not chain a branch delete after a merge (Rule 11).
- Do not merge a PR that is not MERGEABLE/CLEAN, or whose head has
  not been verified green.
- Do not add a dependency or switch test runners without Glenn's
  decision (D12).
- Do not paste an MCP bridge snippet's auth header without verifying
  it against the target service's code first.
