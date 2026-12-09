# Backend: trello (worked example — adapt to your tracker)

- Managed via the environment's Trello integration (e.g. an MCP server
  configured in the harness). Board ID + list/label IDs come from
  `tracking:` in `.agents/config.yml` — or from
  `tracking.private_config` when they must not live in a public repo.
- **List = pipeline stage**, **label = urgency**, **card cover =
  category** — three axes, never mixed. Exact column/label names and
  IDs are per-board config, not this file.
- Card description is minimal — feature/pair line, spec link, tasks
  pointer. Acceptance criteria = card checklist.
- Cards always enter the backlog list; movement is
  discovery → backlog → in-progress → delivered → done.
- If the integration can't set a card cover directly, the documented
  workaround is copying a base card that already carries the cover.
