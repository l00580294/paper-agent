#!/usr/bin/env bash
# Called by GitHub Actions after rsync has uploaded a tested release.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "\${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ARCH="$(uname -m)"
if [[ "$ARCH" != "aarch64" && "$ARCH" != "arm64" ]]; then
  echo "[deploy] refusing deployment: expected ARM64 host, got $ARCH" >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "[deploy] missing $ROOT/.env; create it from .env.example before deploying" >&2
  exit 1
fi

if [[ ! -d "\${DATA_DIR:-/opt/paper-agent/data}" ]]; then
  echo "[deploy] DATA_DIR does not exist; provision persistent data storage first" >&2
  exit 1
fi

docker compose config --quiet
docker compose build web
docker compose up -d --no-deps web
docker compose ps web
