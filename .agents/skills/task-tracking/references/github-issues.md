# Backend: github-issues (worked example — adapt to your tracker)

- Item = GitHub Issue (create via the repo's `gh` CLI or integration
  tools — whichever the environment provides).
- Pipeline stage = labels or a Projects board column — pick ONE source
  of truth at setup (config records which).
- Priority = labels; category = a separate label set or issue type —
  don't mix the two axes on one label scheme.
- Acceptance criteria = task list in the issue body (`- [ ]`), checked
  off as verified.
- Milestones = release grouping when the repo uses them.
- Cross-repo pairs: one issue per repo, first line links the sibling.
