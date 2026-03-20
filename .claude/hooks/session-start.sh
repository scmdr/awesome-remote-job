#!/bin/bash
set -euo pipefail

# Only run in remote (Claude Code on the web) environments
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

echo "Installing awesome_bot for link validation..."
gem install awesome_bot --no-document

# Persist gem bin path for the session
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  echo "export PATH=\"$(gem environment gemdir | sed 's|/gems$||')/bin:$PATH\"" >> "$CLAUDE_ENV_FILE"
fi

echo "awesome_bot installed successfully."
