# Agent factory runbook

How to run this repo with several agents in Orca. The idea: agents write, deterministic checks
judge, humans review evidence and merge.

## The checks every agent runs into

| When | What runs | Defined in |
|---|---|---|
| After each Python edit | `ruff check --fix` on that file | `.claude/hooks/ruff_edited.py` |
| When an agent tries to stop | `ruff check .`, `pytest -x -q` (blocks once) | `.claude/hooks/stop_checks.py` |
| PR and push to `main` | ruff, mypy, lint-imports, full pytest | `.github/workflows/ci.yml` |

The hooks are Claude Code only. Other agents (Codex, …) are caught by CI.

## Fan out Spec Kit `[P]` tasks

1. Produce `tasks.md` (`/speckit-specify`, `/speckit-plan`, `/speckit-tasks`). Commit and push
   it: new worktrees only see commits.
2. Group `[P]` tasks so that **no two workers own the same file**. Tasks without `[P]`, and
   anything touching migrations or shared config, stay sequential or go to one worker.
3. Write one spec file per worker, outside the repo:

   ```text
   Tasks T0xx–T0yy in specs/NNN-feature/tasks.md.
   Read CLAUDE.md, .specify/memory/constitution.md and the feature's spec and plan first.
   Owns: <files>. Do not edit anything else; ask the coordinator.
   Commit on your branch (Conventional Commits). Do not push or merge.
   Done = uv run pytest green, plus evidence: <commands and screenshots to report>.
   ```

4. From the coordinator agent's session, start one supervised worker per group:

   ```bash
   orca orchestration worker-start --spec-file /tmp/worker-1.md --task-title "Worker 1" \
     --agent claude --worktree new-child --name NNN-worker-1 --base-branch NNN-feature \
     --setup run --json
   ```

5. Wait for results, answer questions, and read evidence:

   ```bash
   orca orchestration check --wait --types "worker_done,escalation,decision_gate" --timeout-ms 600000
   orca orchestration reply --id <message_id> --body '<answer>'
   orca orchestration worker-read --dispatch <dispatch_id>
   ```

6. Integrate one branch at a time and run all the checks after each merge. Then open the PR.

For unsupervised work (you will look at it yourself, nothing reports back):

```bash
orca worktree create --repo name:wholesale-catalog --name fix-thing --agent claude \
  --base-branch main --prompt "<task, including how to prove it is done>"
```

## Correction loop: `/guardrail`

Every time you correct an agent, or a review finds a mistake that could recur:

```text
/guardrail an agent computed a link price in a view instead of calling final_price
```

It picks the strongest layer (API change, lint rule, architecture test, prose only as a last
resort), proves the check fails, cleans existing occurrences and commits. It never adds to
`CLAUDE.md`. If the same correction shows up twice without a check, run it before anything else.

## Automations

Both are created **disabled**. Run these from the repo's Orca worktree, test by hand (below),
then enable.

### Nightly UI fuzz

Needs the `verify-ui` skill (`.claude/skills/verify-ui/`).

```bash
orca automations create --name "Nightly UI fuzz" --disabled \
  --trigger daily --time 03:00 --timezone America/Argentina/Buenos_Aires \
  --provider claude --repo name:wholesale-catalog \
  --workspace-mode new-per-run --base-branch main --setup run \
  --prompt 'Run /verify-ui against seed data only. Then fuzz the public client page: unknown, expired and deactivated link codes, paused and deleted products, very long names, extreme prices and discounts, no images, narrow and wide screens, JavaScript disabled, and non-GET methods. For each real bug, write a failing test that reproduces it and report the steps, screenshots and headers. Do not change production code, push or merge. If nothing fails, say exactly what was checked.'
```

### Weekly garden

```bash
orca automations create --name "Weekly garden" --disabled \
  --trigger weekly --day 1 --time 08:00 --timezone America/Argentina/Buenos_Aires \
  --provider claude --repo name:wholesale-catalog \
  --workspace-mode new-per-run --base-branch main --setup run \
  --prompt 'Garden this repo. Run ruff, mypy, lint-imports and pytest. Run scripts/revert_rate.sh 30 and review the reverts, review comments and fix commits of the last week for mistakes that could recur. Pick at most one and turn it into a check with /guardrail. Also report dead code, stale docs (including docs/feature-map.md) and prose rules that a check already enforces, without editing CLAUDE.md. Keep the diff small, commit on this branch, and do not push or merge.'
```

### Test, then enable

```bash
orca automations list                     # copy the full automation UUID
orca automations run <id>                 # run now, without waiting for the schedule
orca automations runs --id <id>           # follow progress and history
```

Read the run's workspace: did it produce evidence, stay inside its limits and leave `main`
untouched? Fix the prompt with `orca automations edit <id> --prompt '...'` and run again. When
two runs in a row are useful, enable it with `orca automations edit <id> --enabled`.

## Metric: revert rate

```bash
git fetch && scripts/revert_rate.sh          # last 30 days on origin/main
scripts/revert_rate.sh 90                    # another window
```

Revert commits divided by merged PRs. Track it weekly. If it rises, slow the fan-out and add
guardrails before adding workers. Auto-merge stays off until CI has been green on `main` for a
while and this number stays near zero.
