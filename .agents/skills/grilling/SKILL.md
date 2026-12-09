---
name: grilling
description: Interview the user in rounds of questions to close implementation gaps, business rules and architectural decisions — produces a closed context in .scratch/context-<slug>.md that /to-spec turns into spec/ADR.
argument-hint: "<topic, feedback item or request to specify>"
---

# Grilling — close the context, one question at a time

Takes a fuzzy request (user feedback, idea, reported bug) and closes
ALL gaps that block writing a spec: implementation, business rules,
architectural decisions. **Does not write spec or ADR** — that is
`to-spec`. The output is the consolidated context, saved to a file so
the next step doesn't depend on this conversation.

Core principle: **what code answers, you read; what is a product
decision, you ask.** Never ask what a search resolves, and never
assume a decision only the product owner can make.

## Step 1 — Delimit the item

Take ONE slice of the request at a time. If the input brings several
topics, pick one with the user and leave the rest for future rounds.

## Step 2 — Anchor in the code (before any question)

- Locate current behavior: search the relevant modules, read the core
  files of the flow.
- Read related artifacts: existing specs in `../pandora-docs/prd`, ADRs in
  `docs/adr`, and the project's anchor doc if one exists.
- Check the work tracker — an active front in the same file area is a
  conflict to record.
- Produce an anchor sentence: "today X does Y in `file:line`; the
  request wants Z." It anchors the questions.

## Step 3 — Question rounds

Ask the user in rounds of **2 to 4 questions** (never a single
10-item interrogation). Each round uses prior answers + what the code
showed. Typical gaps, in order:

1. **Expected behavior** — what should happen? For a bug: observed vs.
   expected, reproduction, context where it appears.
2. **Business rules** — defaults, edge cases, permissions, behavior on
   error/missing data, backward compatibility with existing data.
3. **Scope** — how far it goes: what's in and explicitly out (offer the
   plausible options the code suggests).
4. **Architectural decisions** — data model, caching, provenance, API
   contract, transport format. A gap here = ADR candidate.
5. **Implementation split** — confirm which repos/modules are touched;
   a full-stack feature becomes one spec per repo, never a mixed one.
6. **Priority and category** — urgency and category, feeding the
   tracking backend later.

Round rules:

- Phrase questions with **concrete options** derived from the code
  ("the default today is X — keep it or change to Y?"), not open-ended.
- Stop when you can draft Problem, Scope and Acceptance criteria
  without guessing. What went unanswered → recorded as "open decision",
  never assumed.
- Every decision made in the conversation enters the consolidated
  context with its rationale — that is what later separates what becomes
  spec (the what) from ADR (the why).

## Step 4 — Consolidate and save the context

Write `.scratch/context-<slug>.md` in this repo (`.scratch/` is local
and gitignored — add the `.gitignore` entry if missing):

```markdown
# Context — <topic> (YYYY-MM-DD)

## Item
- short description + origin (feedback/issue/request)

## Current behavior (anchored in code)
- what happens today, with file:line

## Decisions made
- decision → rationale (what becomes spec vs. what becomes ADR)

## Open decisions
- what went unanswered and needs an owner

## Proposed split
- repos/modules + feature name for cross-repo pairs

## Priority/category
- urgency + category decided
```

Present the summary to the user — the last gate of the grilling.
Approved, the context is ready for `to-spec`.

## Hard rules

- **Grilling never writes spec** — it delivers closed context in
  `.scratch/context-*.md`; spec/ADR is `to-spec`.
- `.scratch/` is always local and gitignored — contexts, previews and
  tasks never go to git.
- Current behavior always with a real, verified path — never from
  memory.
