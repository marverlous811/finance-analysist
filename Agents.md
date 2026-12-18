# Finanace analysis

This project supports financial analysis for investment decisions.

## Folder structure

```text
docs/                 Project documentation
scripts/              Scripts
deploys/              Scripts for deploying the project
src/                  Source code, split into packages
├── document-worker/  MCP server that downloads documents and uploads them to Drive
└── main.py           Entrypoint that runs the project
```

## Tech stack

- language: Python 3.12+

## Rule

There are golden rules for whole project. If any instructions conflict with the golden rules, the golden rules will be the final decision.

- All document will using vietnamese. This applies to new documentation going forward (e.g. under `./docs`); existing tooling/framework docs (this file, and all file in folder `rules`) stay in English
- Coding rule must following the guidelines specified in `rules/CODING.md`
- Review rule must following the guidelines specified in `rules/REVIEW.md`
- Document rule must following the guidelines specified in `rules/DOC.md`
- Report rule must following the guidelines specified in `rules/REPORT.md`
- Only use a git worktree when reviewing code from other PRs; during normal work, work directly in the root folder
- Clean up everything after each working session (e.g. after tests, benchmarks, or code reviews, remove worktrees and temporary files)
