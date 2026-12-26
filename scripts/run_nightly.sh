#!/usr/bin/env bash
# Serialize host-triggered nightly crawls and preserve the original UTC schedule time.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SCHEDULED_AT="${1:-$(date -u +'%Y-%m-%dT%H:00:00Z')}"
LOCK_FILE="${NIGHTLY_LOCK_FILE:-${XDG_RUNTIME_DIR:-/tmp}/paper-agent-nightly.lock}"

case "$SCHEDULED_AT" in
  *Z|*[+-]??:??) ;;
  *) printf '[nightly-wrapper] timestamp must include a timezone: %s\n' "$SCHEDULED_AT" >&2; exit 2 ;;
esac

if ! date -u -d "$SCHEDULED_AT" >/dev/null 2>&1; then
  printf '[nightly-wrapper] invalid scheduled timestamp: %s\n' "$SCHEDULED_AT" >&2
  exit 2
fi

cd "$ROOT"
mkdir -p "$(dirname -- "$LOCK_FILE")"
printf '[nightly-wrapper] queued scheduled_at=%s root=%s\n' "$SCHEDULED_AT" "$ROOT"

# Blocking flock is intentional: don't silently drop 02:00/03:00/04:00 jobs when a
# previous crawl is still running. The timestamp is passed through, so delayed jobs
# still select projects for their scheduled hour; _projects_for_run() catches up hours
# missed by an earlier run.
exec flock -x "$LOCK_FILE" docker compose run --rm --no-deps \
  -e "CRAWL_SCHEDULED_AT=$SCHEDULED_AT" \
  web python scripts/nightly_crawl.py
