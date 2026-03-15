#!/usr/bin/env bash
set -euo pipefail

INSTALL_ONLY="${1:-}"

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [[ "${INSTALL_ONLY}" == "--install-only" ]]; then
  exit 0
fi

uv sync --extra dev
