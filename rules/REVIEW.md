# REVIEW

## Review prerequisites

- No conflicts.
- All unit tests pass.
- **Lint Before Review**: After every change, run `make fmt` then `make lint` (Rust: `cargo clippy --workspace --all-targets`; Markdown: `markdownlint-cli2`, config in `.markdownlint-cli2.jsonc`; JavaScript: `oxlint`; Markdown/JS formatting: Prettier, the same formatter VSCode runs on save) and fix every warning and error in the files you touched before reporting the work as done. Report any remaining warnings in untouched files instead of silently ignoring them.
- **Clean tree after lint**: both scripts rewrite files (`clippy --fix`, `markdownlint --fix`, `oxlint --fix`, `cargo fmt`, Prettier). Commit what they change in the same change. The reviewer runs `make fmt` and `make lint` on the reviewed commit; any file they change is a `MED` issue, because the next person to run them inherits an unrelated diff.

## Acceptance gates

The criteria and thresholds live in `docs/gates/` (`UC`, `PERF`, `SEC`, `RES`, `OPS`); see `docs/gates/README.md`.

- **Final review round**: a change enters the final review round only when `make e2e` passes in full and `make check-gates` passes on the reviewed commit. Otherwise the reviewer stops and returns it.
- **Production**: a release goes to production only when every `PERF`, `SEC` and `RES` criterion that applies to its phase is `đạt`. A `sai lệch` or `hoãn` criterion blocks production until it is resolved, or an `accepted` ADR changes its threshold or moves it to a later phase.
- Adding or changing a use case, a threshold, or a test that checks a criterion updates `docs/gates/` in the same change. A change that leaves `docs/gates/` stale is `HIGH`.
- A new criterion has at least one check, `e2e` preferred. A criterion checked without `e2e` states why in its row.

## Reading scope per turn

- First turn: read the entire source code and the current diff, to assess architectural fit and the impact scope of the change.
- Second turn onward: read only the diff against that reviewer's previous turn, to see what has improved.

## Severity levels

There are 4 severity levels: `CRITICAL`, `HIGH`, `MED`, `LOW`.

Only when no `CRITICAL` or `HIGH` issues remain is it allowed to:

- Approve the merge, for someone else's code.
- Create a PR, for your own code.

## Recurring bugs

A bug that occurs for the second time (or more) must come with a regression test case or a script in `./scripts` that reproduces it and verifies it can never happen again. A fix for a recurring bug without this check is a `HIGH` issue.

## Code and documentation consistency

Code and documentation must describe the same system. A change is not done until both agree.

- A change to anything a document describes (public API, task model, error codes and their mapping, metrics, configuration, wire format, protocol behaviour, use-case flows) updates that document in the same change: `docs/architecture.md`, `docs/spec.md`, `docs/techs/`, `docs/specs/`, `docs/operations/`, `docs/plans/`, `docs/gates/`.
- The reviewer checks both directions: the code in the diff against the documents that describe it, and the documents in the diff against the code.
- When code and an `accepted` ADR disagree, the ADR is the intended design: fix the code, or write a new ADR that replaces it (`rules/DOC.md`). Never edit an accepted ADR's decision to match the code.
- When UI code and the design disagree, the design is the intended one: see [UI and design consistency](#ui-and-design-consistency).
- When code and any other document disagree, decide which one is intended, then fix the other. Do not leave both.
- Severity:
  - A mismatch the change introduces, or a document the change leaves stale: `HIGH`.
  - A mismatch that existed before the change and is found during review: `MED`. Fix it in the same change, or list it in the PR description as a known gap.

## UI and design consistency

The Claude Design canvas is the source of truth for every UI (`rules/CODING.md`, section UI). UI code that differs from it is wrong, even when it works.

- A change to a UI links the artboards it implements in the PR description.
- The reviewer opens those artboards and compares them with the running UI: layout, components, states, interactions and wording, at desktop and phone width. Sample data on the canvas is not compared.
- A reviewer who cannot open the canvas asks its owner for access or screenshots. The UI part is not approved without this comparison.
- Never approve a deviation because the code looks better. Return the change until the canvas is updated or the code follows it.
- Severity:
  - A UI change that differs from the design, or that has no design: `HIGH`.
  - A difference that existed before the change: `MED`. Fix it in the same change, or list it in the PR description as a known gap.
  - A difference listed as pending in the canvas note: not an issue, unless the change claims to implement it.

## Turn limit

If the conditions above are still not met after 3 review turns, reject the change and report back so a different approach can be found.
