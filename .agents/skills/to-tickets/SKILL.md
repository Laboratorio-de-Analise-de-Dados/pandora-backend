---
name: to-tickets
description: Turn spec(s) into local task files (.scratch/tasks-*.md) plus items in the tracking backend — tasks reviewed by the user before anything is created externally.
argument-hint: "<spec ID(s)>"
---

# To-Tickets — spec becomes local tasks + tracking items

Two outputs per spec:

1. **Local tasks** — `.scratch/tasks-<slug>.md` in the target repo: the
   implementation plan the executing agent follows (TDD, ordering,
   files). Local, gitignored — the implementer reads this instead of
   calling the tracking backend.
2. **Tracking item(s)** — pipeline status only: column/list = status,
   checklist = the spec's acceptance criteria. Execution detail does
   NOT go to the tracker; it lives in `.scratch/` and the spec.

The tracking backend comes from `trello` in
`.agents/config.yml` — see the `task-tracking` skill for each backend's
conventions (columns, labels, covers). Private metadata (board IDs,
internal URLs) comes from `../pandora-docs/tracking/pandora-board.yml` when set —
never inline IDs into a public repo's docs.

## Step 1 — Break the spec into tasks (per spec)

Read the spec and derive the implementation plan:

- Order by dependency (model → service → view → contract; types →
  utils → hook → component).
- Each task: verb + target file + what changes + associated test
  (TDD: the test comes before the code in the same task — for a
  refactor, the first task is the characterization test that pins the
  current behavior, and only then the refactor task).
- Tasks map to the spec's "Files to touch" — if the breakdown reveals
  an unlisted file, the spec is incomplete: go back and update it.
- Mark blocking vs. parallelizable (useful for cross-repo pairs).
- Cross with `.scratch/context-<slug>.md` if it exists — grilling
  decisions that affect ordering/edge cases become "Execution notes".

Format of `.scratch/tasks-<slug>.md`:

```markdown
# <SPEC-ID> — <title>
Spec: <path> · Tracker item: <url> (fill in later)

## Tasks

- [ ] T1. <test> in <test file> — acceptance criterion <n>
- [ ] T2. <implementation> in <file> — makes T1 pass
- [ ] T3. ...

## Execution notes

- grilling decisions/options affecting order or edge cases
```

- If the repo doesn't gitignore `.scratch/`, add the entry — it goes
  into the human's commit (the tasks file itself never commits).

## Step 2 — Optional HTML plan

For plans with many tasks, crossed dependencies or a cross-repo pair,
generate `.scratch/previews/tasks-<slug>.html`: visualization of the
plan — tasks per repo, order/dependencies, what blocks what.
Self-contained, inline CSS — conversation artifact, never committed.
Skip when the plan is small/linear.

## Step 3 — Task review gate

Show the tasks file (and HTML, if generated) to the user and wait for
**explicit OK** before creating any external item — approval is never
implicit. Adjustments go into the `.md`; if the breakdown changed what
was specified, the spec is updated together.

## Step 4 — Create tracking items (after explicit OK)

Per the `task-tracking` skill's conventions for `trello`:

- One item per repo — **never a mixed item**: a full-stack feature gets
  one item per repo with cross-references.
- Title: `<SPEC-ID> — <title>`.
- Minimal description — status only: spec link, feature/pair line,
  pointer to the local tasks file, blocker/dependency if any.
- Checklist "Acceptance Criteria": the spec's criteria (short text) —
  the executor checks them off as verified.
- Urgency label per the backend's scheme. If the spec didn't record
  priority, ask — don't guess.
- New items always enter the backlog column/list — never mid-pipeline.
- Check for duplicates by prefix/slug before creating.

## Step 5 — Close the pair and report

- Sibling items point at each other in the feature line.
- Go back to `.scratch/tasks-*.md` and fill the item URL.
- Report: URL of each item, list/column, priority, and the tasks file.

## Hard rules

- Order: tasks reviewed → item created. An item without reviewed tasks
  is the exception, not the rule.
- An item with no spec only for trivial work — a fuzzy idea goes to the
  discovery/refinement column.
- `.scratch/` never commits.
