#!/usr/bin/env bash
# Safe helper for looking at the stack: sudo ./dc.sh ps | logs backend | exec postgres psql ...
# Starting or updating must go through ./start.sh (it loads the secrets).
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  up|create|restart|run)
    echo "Use: sudo ./start.sh  (it loads secrets first)" >&2; exit 1 ;;
esac
exec docker compose --env-file image-tags.env "$@"
