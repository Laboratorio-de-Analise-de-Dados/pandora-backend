# Backend conventions — template (fill per repo at setup)

Rendered to `.agents/skills/task-tracking/backend.local.md` in the
target repo — a local extension file sync never overwrites. Answer each
item for the repo's actual backend (GitLab, Trello, GitHub Projects,
local files, …):

- **Item**: what a tracking item is here (issue, card, ticket, local
  file) and how it's created/updated.
- **Pipeline**: the ordered stages and which backend field carries them
  (list, column, status field, label set) — ONE source of truth.
- **Priority axis**: labels/fields used for urgency — never mixed with
  category.
- **Category axis**: where item type lives (cover, label set, type).
- **Acceptance**: where criteria live (card checklist, task list in
  body, `.scratch` file).
- **Pairs/cross-repo**: how a feature split across repos links siblings.
- **Private IDs**: board/list/label IDs → `tracking.private_config`,
  never embedded in public-repo files.
- **Integration**: which tool/integration the environment uses to act
  on the backend (MCP server, CLI, API).
