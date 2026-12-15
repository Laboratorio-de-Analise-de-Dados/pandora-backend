---
name: to-spec
description: Turn a grilling-closed context into spec/ADR docs — writes the .md files following the repo's docs conventions and hands them to the user to review and commit.
argument-hint: "<.scratch/context-<slug>.md or topic>"
---

# To-Spec — closed context becomes spec/ADR

Input: `.scratch/context-<slug>.md` produced by `grilling` (or a topic
the user points to — in that case, if the context isn't closed, run
`grilling` first; to-spec doesn't interview, it writes).

**Mandatory review gate**: the `.md` files are presented to the user and
**they commit** — the commit is the signature of the review. The file is
the record of the agreement — it must reflect what was agreed, not what
was proposed.

Doc locations come from `.agents/config.yml`: specs → `../pandora-docs/prd`,
ADRs → `docs/adr`, sensitive ADRs (auth, security, infra,
patient/user data, deploy pipeline) → `../pandora-docs/adr/backend` when set.
Spec ID prefixes from ``BE`` — if empty, use a plain
sequential or the repo's own scheme.

## Step 1 — Separate spec, PRD and ADR (ADR-0006)

- What the delivery **does** (implementable contract) → spec doc (one
  per repo touched, in `../pandora-docs/prd`).
- The **product why** (business/user rationale) → PRD (when the repo
  keeps PRDs separate from specs; otherwise recorded in the spec's
  Problem/Context section).
- The **architecture why** (technical trade-offs and constraints) → ADR
  (`docs/adr` or `../pandora-docs/adr/backend` when sensitive).
- A decision recorded in the context (or found as a code comment /
  docstring) that exists only as "rationale" → extracting it to a PRD or
  ADR is part of the delivery; never leave justifications in code.
- Open decisions in the context: if they block the spec, stop and
  resolve with the user; if they're refinement, record as "open" in
  the spec.

## Step 2 — Write the spec(s)

1. Next number per prefix: list `../pandora-docs/prd/<PREFIX>-*.md`, take the
   highest + 1.
2. Create `<PREFIX>-NN-<slug-kebab>.md`:

```markdown
# <PREFIX>-NN — Descriptive title

**Repo:** <repo> · **Type:** feature|fix|refactor · **Base:** main
**Suggested branch:** feat/<slug>
**Status:** not started. Cross-repo pair: <YY-NN>. Model decision: ADR-XXXX

## Problem

Behavior observed today, with file:line from real code.

## Scope

### 1. <part>

- expected behavior, business rules, edge cases

## Files to touch

- real paths (verified with search) + what changes in each

## Acceptance criteria

- verifiable list IN TEXT (never `- [ ]` — checkboxes live only in the
  tracking backend's checklist)

## Out of scope

- what stays out
```

3. Add a line to the specs index (`../pandora-docs/prd` README or index).
4. Cross-repo feature: two crossed specs ("pair: XX-NN" in the header).

## Step 3 — Write ADR(s), if any

- **Sensitive** (auth, security, infra, user-data storage, deploy
  pipeline) → `../pandora-docs/adr/backend`, keeping the numbering of the
  source repo.
- **Domain/convention/UX** → `docs/adr`, in the repo's own ADR
  template (Status, Date, Context, Decision, Alternatives,
  Consequences).
- Next number = highest in the dir + 1 (4 digits). Status `Accepted` if
  the decision is already in force, `Proposed` if under discussion.
- **An accepted ADR is never edited**: a new decision = a new ADR with
  `Supersedes ADR-XXXX` (and the old one gets `Superseded by ADR-YYYY`).

## Step 4 — Optional UI preview

When the spec involves a **visual/interaction decision**, generate a
static HTML preview for review in `.scratch/previews/` — self-contained
(inline CSS), annotated with the decisions. It's a conversation
artifact, not a design mockup; promote it next to the spec only if the
user wants it durable.

## Step 5 — Review and commit (by the user)

1. Present what was created (file + 1-line summary of the decisions)
   and the preview path when there is one.
2. Wait for explicit OK; requested adjustments go into the files.
   "I'll review" is an open pendency — approval is never implicit.
3. **The user commits.** If the repo is trunk-based they commit to
   `main`; if it uses branches, leave it on the branch and say it goes
   via PR.

## Hard rules

- **No checkboxes in spec/ADR** — acceptance criteria as text; done/not-
  done state lives only in the tracking backend.
- Files-to-touch and current behavior always with real paths — verify
  even if the context brought them.
- `.scratch/` never gets committed.
- Next step: `to-tickets` breaks the spec into tasks + tracking items.
