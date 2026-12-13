#!/usr/bin/env bash
# Usage: bash deploy/synology/update.sh [--no-rebuild]
# Loads NAS_HOST, NAS_USER, NAS_PATH (and optional NAS_PORT, default 22) from deploy/synology/.env
#
# This NAS has no `git` binary and no SFTP subsystem (scp/rsync fail with
# "subsystem request failed"). So instead of `git pull` + `scp`, this script:
#   1. Archives the current committed tree locally (`git archive HEAD`).
#   2. Streams the tar to the NAS over a plain SSH pipe (`cat | ssh ... "cat >"`).
#   3. Extracts it in place on the NAS — this only adds/overwrites tracked
#      files, it never touches .env, garth/, logs/, data/ or .git on the NAS side.
# If your NAS does have a working git+SFTP setup, plain `git pull`/`scp` is
# simpler — swap it back in. See "Known Issues" in DEPLOY.md.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
source "${SCRIPT_DIR}/.env"
SSH_PORT="${NAS_PORT:-22}"

REBUILD=true
if [[ "${1:-}" == "--no-rebuild" ]]; then
  REBUILD=false
fi

echo "→ Pushing local commits..."
git -C "${REPO_ROOT}" push origin main

echo "→ Archiving current commit (HEAD)..."
ARCHIVE="$(mktemp -t garmin-workouts-mcp-deploy-XXXXXX.tar)"
git -C "${REPO_ROOT}" archive --format=tar HEAD -o "${ARCHIVE}"
trap 'rm -f "${ARCHIVE}"' EXIT

echo "→ Streaming archive to NAS (${NAS_HOST})..."
cat "${ARCHIVE}" | ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" "cat > /tmp/garmin-workouts-mcp-deploy.tar"

echo "→ Extracting on NAS..."
ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" \
  "cd ${NAS_PATH} && tar -xf /tmp/garmin-workouts-mcp-deploy.tar && rm -f /tmp/garmin-workouts-mcp-deploy.tar"

echo "→ Ensuring persistent volume directories exist (Synology Docker won't auto-create bind mounts)..."
ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" \
  "mkdir -p ${NAS_PATH}/deploy/synology/garth ${NAS_PATH}/deploy/synology/logs ${NAS_PATH}/deploy/synology/data"

if [[ "$REBUILD" == true ]]; then
  echo "→ Rebuilding and restarting container..."
  ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" \
    "cd ${NAS_PATH} && /usr/local/bin/docker compose -f deploy/synology/docker-compose.yml up -d --build"
else
  echo "→ Restarting container (no rebuild)..."
  ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" \
    "cd ${NAS_PATH} && /usr/local/bin/docker compose -f deploy/synology/docker-compose.yml up -d"
fi

echo "→ Checking container status..."
ssh -p "${SSH_PORT}" "${NAS_USER}@${NAS_HOST}" "/usr/local/bin/docker logs garmin-workouts-mcp-fork --tail 5 2>&1"

echo "✓ Done."
