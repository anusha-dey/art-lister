#!/bin/bash
# Double-click to start Art Lister on a Mac (also works with `bash "Start Art Lister.command"` on Linux).
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "First-time setup: installing the helper that runs Art Lister..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv run --python 3.12 -m art_lister
