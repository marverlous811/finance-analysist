#!/bin/sh
# Format or lint the Python, shell and Markdown files of the project.
#
# Usage: scripts/quality.sh format|lint
#   format  rewrite files in place
#   lint    report problems only, never modify files; exit 1 if any are found
#
# Requires uv and Node.js >= 22. The tools are pinned here and fetched on
# demand by uvx/npx, so nothing has to be installed globally.

set -eu

RUFF="ruff@0.17.8"
SHFMT="shfmt-py==4.3.0"
SHELLCHECK="shellcheck-py==0.12.0.1"
MARKDOWNLINT="markdownlint-cli2@0.25.0"

# Folders with code; Markdown is matched in the whole repository instead.
PYTHON_DIRS="src scripts deploys tests"
SHELL_DIRS="scripts deploys"

log() {
  echo "[quality.sh] $*"
}

# Run a command on every shell script; does nothing when there are none.
# shellcheck disable=SC2329 # invoked indirectly, through step
on_shell_files() {
  # shellcheck disable=SC2086 # SHELL_DIRS is a list, splitting is intended
  find $SHELL_DIRS -type f -name '*.sh' -exec "$@" {} +
}

# Run one step and remember its failure, so that every step gets reported.
status=0
step() {
  name=$1
  shift
  log "$name"
  "$@" || {
    log "$name failed"
    status=1
  }
}

# shellcheck disable=SC2086 # PYTHON_DIRS is a list, splitting is intended
format() {
  # Ruff's formatter does not sort imports, the "I" lint rule does.
  step "sort Python imports" uvx "$RUFF" check --select I --fix $PYTHON_DIRS
  step "format Python" uvx "$RUFF" format $PYTHON_DIRS
  step "format shell" on_shell_files uvx --from "$SHFMT" shfmt -i 2 -w
  step "format Markdown" npx --yes "$MARKDOWNLINT" --fix "**/*.md"
}

# shellcheck disable=SC2086 # PYTHON_DIRS is a list, splitting is intended
lint() {
  step "lint Python" uvx "$RUFF" check $PYTHON_DIRS
  step "check Python format" uvx "$RUFF" format --check $PYTHON_DIRS
  step "lint shell" on_shell_files uvx --from "$SHELLCHECK" shellcheck
  step "check shell format" on_shell_files uvx --from "$SHFMT" shfmt -i 2 -d
  step "lint Markdown" npx --yes "$MARKDOWNLINT" "**/*.md"
}

# Paths above are relative to the repository root.
cd "$(dirname "$0")/.."

case "${1:-}" in
format) format ;;
lint) lint ;;
*)
  log "usage: scripts/quality.sh format|lint" >&2
  exit 2
  ;;
esac

exit "$status"
