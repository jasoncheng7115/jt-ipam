#!/usr/bin/env bash
# Load images exported by offline-export.sh and (re)start the stack on an
# air-gapped host. Same script for FIRST INSTALL and UPGRADE: carry over the
# newer archive and run it again. Database migrations run automatically when the
# backend container starts (its entrypoint runs `alembic upgrade head`).
set -euo pipefail
cd "$(dirname "$0")"

ARCHIVE="${1:-}"
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "usage: ./offline-import.sh <jt-ipam-images-*.tar.gz>" >&2
  exit 1
fi
if [[ ! -f .env ]]; then
  echo "[import] .env not found — run ./gen-env.sh first (first install only)." >&2
  exit 1
fi

# shellcheck source=engine.sh
. ./engine.sh          # ENGINE (docker | podman) and dc (its compose)

echo "[import] loading images from $ARCHIVE ($ENGINE)..."
"$ENGINE" load -i "$ARCHIVE"
if [[ "$ENGINE" == podman ]]; then
  # Docker saves Hub images under their short names, and Podman loads those as localhost/<name>; give them the
  # docker.io names docker-compose.yml asks for (with --pull never a missing name means nothing starts)
  for img in $BASE_IMAGES; do
    short="${img#docker.io/}"; short="${short#library/}"
    podman image exists "$img" || podman tag "localhost/$short" "$img"
  done
fi
if [[ "$ENGINE" == podman ]]; then
  # Podman has no daemon to bring containers back after a reboot: podman-restart.service starts the ones with a
  # restart policy at boot
  systemctl enable podman-restart.service >/dev/null 2>&1 \
    && echo "[import] enabled podman-restart.service (containers start again after a reboot)" \
    || echo "[import] could not enable podman-restart.service: after a reboot start the stack again with this script" >&2
fi
save_app_files
echo "[import] starting stack (--no-build, no pull: images come only from the archive)..."
if dc_uses_podman_compose; then
  dc up -d --no-build
else
  dc up -d --no-build --pull never
fi
restore_app_files
echo "[import] done. follow boot/migration logs with: $ENGINE compose logs -f backend"
