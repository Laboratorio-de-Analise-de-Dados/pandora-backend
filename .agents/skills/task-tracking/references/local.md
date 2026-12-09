# Backend: local-only (worked example — adapt to your tracker)

No external tracker — status lives in local, gitignored artifacts.

- `.scratch/tasks-<slug>.md` per item: checkboxes = tasks AND the
  pipeline state (`## Status:` line — `backlog | in-progress | delivered
  | done`). The executing agent updates it as it works.
- `docs/TRACKER.md` (committed, optional): coordinates **file areas
  between parallel sessions** — who's working where. One line per active
  front: `| front | owner | file area | started |`. Not pipeline status —
  don't duplicate `.scratch` state here.
- Delivered/done items: the `.scratch` file is disposable memory — if
  the team wants history, archive lines into `docs/TRACKER.md` or the
  spec's status field at delivery time.
