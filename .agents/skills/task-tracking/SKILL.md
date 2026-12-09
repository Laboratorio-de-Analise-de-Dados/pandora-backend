---
name: task-tracking
description: Task-tracking conventions for this repo's configured backend — column/list = pipeline status, labels = priority, checklist = acceptance. Use when reading, creating or moving tracking items, or checking what's pending/delivered/done.
argument-hint: "[status|take <item>|deliver <item>|item <title>]"
---

# Task Tracking — status lives in the tracker, never in docs

Backend for this repo: `trello` in `.agents/config.yml`.
This repo's backend conventions live in `backend.local.md` next to this
file — generated at setup from the template, never overwritten by sync.

Kit references:

- `references/backend-template.md` — the questions setup answers to
  write the repo's `backend.local.md` (works for any tracker).
- `references/local.md`, `github-issues.md`, `trello.md` — worked
  examples, not prescriptions.

## Model (backend-independent)

- **Tracker = source of truth of status**: pipeline stage (list/column),
  priority (label), progress (item checklist), delivery events
  (comment/description line).
- **Docs are never edited to change status** — if a spec's status field
  is stale, the tracker wins.
- **Every item links its docs**: spec URL + pointer to the local tasks
  file. A new feature item = description with spec link + acceptance
  checklist.
- Item descriptions stay minimal — scope/contract detail lives in the
  spec, execution detail in `.scratch/tasks-*.md`.

## Semantics

- An item is **delivered** when its code is merged to the main line /
  release published — not before.
- An item is **done/in production** only after deploy completed and
  verified live.
- Taking a task → move to in-progress; delivered → delivered column;
  verified in prod → done column. Report incrementally: check off
  acceptance criteria as verified, comment at milestones (PR opened,
  blocker found, decision taken, delivered).
- A bug or debt found on the way → new item in the backlog with the
  debt category, referencing the spec/PR.

## Privacy rule

If `../pandora-docs/tracking/pandora-board.yml` is set, IDs/URLs come from that
(private) manifest — never write private board IDs, internal URLs or
secrets into public-repo files, skill bodies or doc descriptions.
