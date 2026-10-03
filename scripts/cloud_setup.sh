#!/usr/bin/env bash
# SessionStart hook: installs the environment in Claude Code cloud sessions only.
# Local sessions skip it (run `make setup` yourself).
set -euo pipefail
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/..}"
command -v uv >/dev/null 2>&1 || python3 -m pip install --quiet --user uv
export PATH="$HOME/.local/bin:$PATH"
uv sync --all-extras --locked --quiet
echo "FinanceOS cloud setup done: $(uv run python --version)"
