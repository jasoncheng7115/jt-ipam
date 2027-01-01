#!/usr/bin/env bash
# Update a Docker Compose deployment to the latest version.
#   git pull  ->  rebuild images  ->  recreate containers
# Database migrations run automatically when the backend container starts
# (the entrypoint runs `alembic upgrade head`), so there is no separate step.
set -euo pipefail
cd "$(dirname "$0")"
REPO_ROOT="$(git -C ../.. rev-parse --show-toplevel)"

# shellcheck source=engine.sh
. ./engine.sh          # ENGINE (docker | podman) and dc (its compose)

echo "[update] current: $(git -C "$REPO_ROOT" rev-parse --short HEAD)"
echo "[update] pulling latest source..."
git -C "$REPO_ROOT" pull --ff-only
# go on with the version of this script that was just pulled
if [[ -z "${JT_IPAM_UPDATE_PULLED:-}" ]]; then JT_IPAM_UPDATE_PULLED=1 exec ./update.sh; fi

echo "[update] rebuilding images..."
dc build

save_app_files
echo "[update] recreating containers (alembic upgrade runs on backend start)..."
dc up -d
restore_app_files

echo "[update] now at: $(git -C "$REPO_ROOT" rev-parse --short HEAD)"
echo "[update] follow migration/boot logs with: $ENGINE compose logs -f backend"
