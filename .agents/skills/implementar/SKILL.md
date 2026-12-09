---
name: implementar
description: Implement a tracked task in this repo — TDD mandatory, repo's quality gates run before delivery, work tracker and tracking backend kept updated.
argument-hint: "<spec/tracker item ID>"
---

# Implement — spec-guided implementation (TDD + gates)

Guided execution from spec. `AGENTS.md` (root + module) is the
operational reference — this skill is the execution checklist on top.

## 1. Context before coding (don't skip)

- **`.scratch/tasks-<slug>.md` first**: the implementation plan lives
  local and gitignored in this repo — read it instead of querying the
  tracking backend. If it doesn't exist, it should have been generated
  by `to-tickets`: ask for the spec and derive it.
- **Spec → ADRs**: the spec in `../pandora-docs/prd` links the ADRs in
  `docs/adr`. Read before touching code — the contract is in
  the spec, the why is in the ADR.
- **Module `AGENTS.md`**: read the one for every module you'll touch
  (per the root's module map).
- **Work tracker**: an active front in the same file area = conflict —
  align or take another. Register your line.
- **Cross-repo pair**: if the spec declares a pair, check the sibling's
  state before closing an API contract.
- **Branch**: start from the base branch per the repo's git conventions
  in `AGENTS.md`. Never commit to the protected/default branch directly,
  and never commit at all — commits belong to the human.
- **Tracker → in-progress** when you take the item (`task-tracking`
  skill).

## 2. TDD — mandatory cycle

1. **Write the failing test first**: a spec acceptance criterion becomes
   a test in the repo's test location/convention. A reported bug → a
   test that reproduces it before the patch.
2. Run it and watch it fail.
3. Implement the minimum to go green; run the test again.
4. Refactor with the test green; run the touched module's suite.
5. Touched permissions, migrations, gates/statistics or an API contract
   → the regression test is part of the delivery, not optional.

## 3. Quality gates — run before calling it done

Run the repo's verification commands from `python manage.py test`, `python manage.py check`, `bash scripts/gates.sh` in
`.agents/config.yml`, plus `scripts/gates.sh` when the gates pack is
installed. A "done" task without green verification is not done.

## 4. Delivery

- Present the diff summary + verification output to the user.
- Update the tracking item per `task-tracking` (checklist items checked,
  progress comment) — external effects need explicit OK each time.
- Leave the work for the human to commit; never `git commit`/`push`.
