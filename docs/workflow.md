# Simple team workflow

## GitHub

Use this repository as the shared record for code, plans, and decisions:
https://github.com/saugatme/football-report-analyst

1. Make one issue per small outcome, with a clear example of what success looks like.
2. Assign one owner. Keep branches short-lived: `data/page-extraction`,
   `rag/chunking`, or `eval/starter-questions`.
3. Commit understandable increments and open a pull request with an example result.
4. Have one teammate review it, then squash-merge and delete the branch.

```bash
git switch main
git pull --ff-only
git switch -c rag/chunking
# Make and check your change.
git add <specific-files>
git commit -m "Add page-aware report chunks"
git push -u origin rag/chunking
```

Before merging, demonstrate the behavior affected by the change. For extraction,
compare a page with the original PDF; for retrieval, inspect returned evidence.
Add automated tests when there is real behavior worth protecting. Ruff is optional.

Invite teammates in the repository's Settings → Collaborators. Each teammate clones
the repo and runs the same data download command. Do not share a single local checkout
or commit PDFs, local databases, model files, or credentials.

## A productive working session

- Spend 10 minutes agreeing on the next small task and expected output.
- Build one working slice and inspect the actual evidence/results.
- Write a short issue/PR update: what works, what failed, next step.
- Meet briefly twice a week to integrate components and review one example end to end.

## ChatGPT and Codex

Use desktop ChatGPT to understand a concept and reason through an example; use this
workspace to implement and run it. Follow [learning.md](learning.md) to set that up.
Put accepted decisions in the GitHub issue or relevant doc, so teammates can follow
them without reading private chats. At the end of each ChatGPT session, request a
handoff with: concept learned, decision made, next task, and how to check the result.

Keep the project easy to explain: every added dependency or service should solve a
current problem. Finish extraction → retrieval → cited answers before extra agents,
graph databases, or deployment infrastructure.
