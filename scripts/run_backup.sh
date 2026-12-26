#!/usr/bin/env bash
# Run the SQLite online backup only when its separate backup disk is mounted.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_MOUNT="${BACKUP_MOUNT:-/mnt/paper-agent-backups}"
BACKUP_HOST_DIR="${BACKUP_HOST_DIR:-${BACKUP_MOUNT%/}/paper-agent}"
LOCK_FILE="${BACKUP_LOCK_FILE:-${XDG_RUNTIME_DIR:-/tmp}/paper-agent-backup.lock}"

if ! mountpoint -q "$BACKUP_MOUNT"; then
  printf '[backup-wrapper] refusing to write: backup disk is not mounted at %s\n' "$BACKUP_MOUNT" >&2
  exit 1
fi

MOUNT_REAL="$(realpath -e -- "$BACKUP_MOUNT")"
BACKUP_DIR_REAL="$(realpath -m -- "$BACKUP_HOST_DIR")"
case "$BACKUP_DIR_REAL" in
  "$MOUNT_REAL"|"$MOUNT_REAL"/*) ;;
  *)
    printf '[backup-wrapper] refusing to write: BACKUP_HOST_DIR (%s) is outside BACKUP_MOUNT (%s)\n' \
      "$BACKUP_HOST_DIR" "$BACKUP_MOUNT" >&2
    exit 1
    ;;
esac

mkdir -p "$BACKUP_HOST_DIR"
cd "$ROOT"
mkdir -p "$(dirname -- "$LOCK_FILE")"
printf '[backup-wrapper] starting online SQLite backup; mount=%s destination=%s\n' \
  "$BACKUP_MOUNT" "$BACKUP_HOST_DIR"
exec flock -x "$LOCK_FILE" docker compose run --rm --no-deps backup python scripts/backup_db.py
