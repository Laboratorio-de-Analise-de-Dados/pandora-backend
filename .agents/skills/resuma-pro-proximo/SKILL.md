---
name: resuma-pro-proximo
description: Write a session handoff file in .scratch/ so the next agent can continue without this conversation — gathers verified state deterministically, asks the user only what artifacts can't answer, follows the repo's handoff template. Use when a session ends with pending work, context is running high, or the user asks to "deixar contexto pro próximo agente".
argument-hint: "<what the next session should continue>"
---

# Handoff — session context that survives the conversation

A handoff file is how one agent session passes work to the next. It
lives in `.scratch/handoff-<slug>.md` — **local, gitignored, never
committed**. The reader has zero access to this conversation: everything
it needs is in the file or in the artifacts it points to.

Core principle: **point to sources of truth, never copy them.** The
handoff links specs/ADRs/tasks/cards — duplicating their content creates
a second source that drifts.

## Scope — one file per work-thread, where the session runs

- **Location**: `.scratch/` of the repo the session runs in — the next
  session starts from the same place, so that's where it's found. A
  session that drives work in sibling repos still writes its handoff
  here, never in theirs.
- **Granularity**: one file per work-thread being passed forward —
  `handoff-<slug-do-trabalho>.md`. Several handoffs can coexist in the
  same `.scratch/`; there is no "the" handoff file, and files are not
  per-repo.
- **Content**: only the named thread. State of repos this thread
  touched belongs in it; state and pendencies of *other* threads are
  scope bleed — listing them makes the next agent resume work nobody
  asked for. Other threads get their own handoff file or are
  deliberately parked (Step 2 decides which).

## Step 1 — Gather state deterministically (before asking anything)

Collect what's verifiable without asking — for the repos this thread
touched (including siblings the session drove from here):

- `git status --short` + `git log --oneline -5` — committed vs.
  uncommitted, current branch.
- `.scratch/tasks-*.md` — which tasks are checked off vs. open.
- The tracking backend — where items sit in the pipeline (read, don't
  move).
- What verification already ran (tests, gates, sync --check) — report
  results, not intentions.

## Step 2 — Ask only what artifacts can't answer

When context is high, do NOT try to reconstruct intent from the
transcript — ask. Rounds of at most 4 questions (the harness's question
mechanism), only for:

- **What the next session is supposed to do** — continue a specific
  pendency, start a new phase, or just review-and-commit?
- **What stays out** — which open threads are deliberately parked (the
  next agent shouldn't "helpfully" resume them).
- **Decisions made in conversation** that no file records — the file
  must carry them with rationale, or the next agent relitigates them.
- **Corrections the owner gave this session** — rules learned the hard
  way go in explicitly, so the next agent doesn't repeat the mistake.

Never ask what git status, the tasks file or the tracker already answer.

## Step 3 — Write the file(s)

One file per work-thread being handed off (see **Scope** above). The
file lives in the `.scratch/` of **the repo where the session runs and
the next one will start** — including when the thread itself touched
sibling repos (`.scratch/` is always gitignored; add the ignore entry
if missing — that edit goes in the human's commit).

Render `templates/handoff.md` — every section filled with real state,
no placeholders left. Naming: `handoff-<slug-do-trabalho>.md` (kebab) —
the slug names the thread, not the repo.

## Step 4 — Present

List the file(s) written and the 3-5 load-bearing facts the next agent
must not miss. The file is the last message of the session — don't
bury it in a long summary.

## Reader contract (for the agent that picks it up)

1. Read the handoff file first, then the sources it lists — in order.
2. Verify state before trusting it: `git status`, the tracker — the
   file is a snapshot, not gospel.
3. Resume only the thread this handoff names — pointers to other
   threads or repos are context, not tasks. If the work seems to need
   a thread without a handoff, ask before expanding scope.
4. Pending items marked "exige OK explícito" need explicit user
   approval — approval is never implicit.
