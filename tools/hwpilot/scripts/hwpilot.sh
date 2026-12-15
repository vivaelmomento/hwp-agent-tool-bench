#!/usr/bin/env bash
# Wrapper: run devxoul/hwpilot CLI (TypeScript source) through local tsx under Node.
# - HWPILOT_NO_DAEMON=1 disables the per-file background daemon (127.0.0.1 TCP + delayed flush),
#   so every command loads, edits and writes the file synchronously.
# - --tsconfig is required so tsx resolves the "@/..." path aliases when cwd is not the repo.
REPO="<BENCH>/tools/hwpilot/repo"
export HWPILOT_NO_DAEMON=1
exec "$REPO/node_modules/.bin/tsx" --tsconfig "$REPO/tsconfig.json" "$REPO/src/cli/main.ts" "$@"
