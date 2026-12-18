# CODING

## Common

- **Design first**: Every time we need think about how design software first, not coding first.
- **Modularity & Single Responsibility**: Make code modular with single responsibility.
- **KISS (Keep It Simple, Stupid)**: Prefer the simplest correct design. Split complex logic into small, obvious pieces only when that improves readability, testability, or correctness. Avoid clever abstractions, hidden control flow, and speculative generality.
- **DRY (Don't Repeat Yourself)**: Do not duplicate business logic, protocols, constants, or validation rules. Extract shared code only when duplication is real and the abstraction stays simpler than the repeated code.
- **YAGNI (You Aren't Gonna Need It)**: Do not build unused features, options, extension points, configuration, generic abstractions, or future-proofing. Implement only what the current goal needs, and leave clear room to extend later when real requirements appear.
- **Complexity Management**: Divide complex logic into simple logic pieces that are easier to test.
- **Comprehensive Testing**: All units must be well-tested.
- **File Length Limits**: Avoid big files, big files must be split into single-responsibility files.
- **Function Length Limits**: Functions must be small, in single screen.
- **Documentation & Comments**: Well commented at the module, function, and block levels.
- All log and message, and other content in code will using English
- log must have the format `[<Structure name>] log content` or `[<filename for the function without struct>] log content`
- **No Silent Drops**: Every failure on the data plane returns an explicit code.

## UI

- **Design first, then code**: To change a UI, update the canvas first, then the code. This includes small changes such as a label, and states the canvas does not show yet (loading, empty, error).
- **No deviation in code**: When the design cannot be built as drawn (missing API data, a technical limit) or looks wrong, stop and get the design changed. Never work around it in code.
- **Sample data is not design**: Names, numbers and IDs on the canvas are examples. Do not copy them into code.
- **Pending design**: The canvas note lists what is designed but not in code yet. Remove an item from the note when its code is merged.
- **ADRs still apply**: The design does not override an `accepted` ADR. When they disagree, fix the design or write a new ADR.

## Utility scripts

- **Makefile Single-Line Commands**: Each Makefile target must be a single-line command. Anything more complex (multiple steps, conditionals, loops, environment detection) must be written as a script in `./scripts`, and the Makefile target only invokes that script. Scripts must run on at least Ubuntu and macOS: use POSIX-compatible shell (or a portable language such as Python), avoid GNU-only or BSD-only flags (e.g. `sed -i`, `readlink -f`, `date -d`), and do not assume a specific shell beyond what the shebang declares.
