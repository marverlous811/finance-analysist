# DOC

## Common

- all documentation must not use the file in `draft` folder, which is ignored to refer to in the official documentation

## Location

All project documentation lives in the `docs` folder.

## Diagrams

All diagrams (component, architecture, ERD, sequence flow, ...) must use ASCII format and be split into multiple levels (from high level to nested component) if necessary.

Prefer diagrams to describe flows (process, sequence, state transitions, data flow). Prose only supplements the diagram; it does not replace it.

## Audience

- Spec documents (`spec.md`, `specs/`): written for non-technical readers. Describe the business, the actors and the flows in plain language; avoid jargon, code and implementation detail. If a technical term is unavoidable, link to its definition in `identity/`.
- Technical documents (`architecture.md`, `techs/`, `plans/`, `gates/`, `operations/`, `integrations/`): written for engineers. Focus on implementation: components, interfaces, protocols, data structures, configuration, and how to build, deploy and operate.

## Structure

```text
docs/
├── architecture.md   Summary of the architecture; links to files in techs/
├── spec.md           Summary of the business domain; links to files in specs/
├── techs/            Technical details of the technologies used, for reading and research
├── changelog/        Changelog of changes; archived architecture after breaking changes
├── specs/            Details of each business domain in the system and its flows
├── plans/            Implementation plans per phase: milestones, deferred items
├── gates/            Project acceptance criteria (UC, PERF, SEC, RES, OPS) and the tests that check them
├── operations/       Operations documentation: configuration, running, deployment
├── integrations/     Integration documentation
├── references/       Reference materials
├── identity/         Definitions and statements used across the whole project
└── adr/              Design decisions
```

- `architecture.md` must link to the files in `techs/`.
- `spec.md` must link to the files in `specs/`.
- Every documentation subfolder has a `README.md` as its table of contents.

## Identity

`identity/` holds the definitions (terms, concepts) and statements (principles, invariants) used across the whole project. It is the single source of truth for them.

- Each definition or statement is defined once, in `identity/`; other documents link to it instead of redefining it.
- When a definition changes, update it in `identity/` and record the change in `changelog/`.

## References in technical documents

Every technical document (`architecture.md`, `spec.md`, files in `techs/`, `specs/`, `operations/`, `integrations/`) must reference its basis:

- terms and statements → link to the entry in `identity/`
- design choices → link to the `accepted` ADR in `adr/`

A design choice with no `accepted` ADR behind it must not be presented as decided.

## ADR format

Each ADR file has the following main sections:

- Title: `ADR-0001: <decision name>`
- Status: `pending` | `accepted` | `declined` | `cancelled`
- Context
- What is the problem to decide?
- Proposed options, each with its rationale and evidence
- Decision (required once the status is `accepted`, `declined` or `cancelled`): the conclusion and the reasons that led to it. Each status change adds its own entry with the date; earlier entries are kept, not overwritten.

### ADR status

```text
pending ──► accepted ──► cancelled
   │
   └──────► declined
```

- `pending`: proposed, not yet decided.
- `accepted`: the decision is approved and applies.
- `declined`: the proposal is rejected before ever being accepted.
- `cancelled`: a previously `accepted` decision is revoked during later evolution. If a new ADR replaces it, link both ways.
- `declined` and `cancelled` are final. To revisit, create a new ADR.

## Keeping documents current

After any decision or change, update the summary and detail documents. `architecture.md`, `spec.md`, and the files in `specs/` and `techs/` must always reflect the latest state: remove what was dropped and add what is new.

## Changelog

On a breaking change, the old architecture is not deleted: copy the affected documents into `changelog/<yyyymmdd>-<version>/` (e.g. `changelog/20261207-v0.2.0/`) before updating the current ones. The date is the day of the breaking change; the version is the version being replaced.

- Each changelog folder has a `README.md` stating what broke, why, and linking the ADR that caused it.
- `changelog/README.md` lists every changelog folder, newest first.

To review history, deep dive into `adr/` and `changelog/`.
