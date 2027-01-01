# shellcheck shell=bash
# Container engine for the scripts in deploy/docker (sourced by offline-export.sh, offline-import.sh, update.sh).
#
#   ENGINE   docker | podman
#   dc ...   the matching compose: `docker compose`, `docker-compose`, or `podman compose`
#
# Docker first (Docker CE, also on RHEL / Rocky / AlmaLinux); otherwise Podman, which RHEL-family systems ship in
# their own repositories. With Podman, podman-compose is used when installed; otherwise `podman compose` (Podman 4.7+,
# RHEL 9.3+) runs docker-compose against podman.socket. JT_IPAM_ENGINE=docker|podman overrides the choice.

if [[ -n "${JT_IPAM_ENGINE:-}" ]]; then
    ENGINE="$JT_IPAM_ENGINE"
elif command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1 \
        && ! docker --version 2>/dev/null | grep -qi podman; then
    ENGINE=docker
elif command -v podman >/dev/null 2>&1; then
    ENGINE=podman
else
    echo "[jt-ipam] needs Docker (with the compose plugin) or Podman (with podman-compose or docker-compose)." >&2
    echo "          RHEL / Rocky / AlmaLinux: dnf install podman, or Docker CE (offline: offline-export.sh --rhel <9|10>)." >&2
    exit 1
fi

# Base images docker-compose.yml uses (fully qualified: Podman does not guess registries). offline-export.sh ships them.
BASE_IMAGES="docker.io/pgvector/pgvector:pg16 docker.io/library/redis:7-alpine"

# podman-compose has its own flags: `--pull never` would be read as --pull plus a service called "never", and it then
# creates the pod and starts nothing while reporting success. It never pulls an image that is present anyway.
dc_uses_podman_compose() { [[ "$ENGINE" == podman ]] && command -v podman-compose >/dev/null 2>&1; }

dc() {
    if dc_uses_podman_compose; then
        podman-compose "$@"
    elif [[ "$ENGINE" == podman ]]; then
        # `podman compose` falls back to docker-compose, which talks to Podman through its API socket
        systemctl start podman.socket 2>/dev/null || true
        podman compose "$@"
    elif docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
}

# Files of the application (uploaded floor plans, GeoIP databases, audit anchors) lived inside the backend container
# before 1.0.44 and would go with it when it is recreated. save_app_files copies them out while the old container is
# still there; restore_app_files puts them into the volume the new one uses. Nothing to do once the volume is in use.
APP_FILES=""
backend_id() { "$ENGINE" ps -aq --filter name='jt-ipam[-_]backend' | head -1; }
save_app_files() {
    local cid; cid="$(backend_id)"
    [[ -n "$cid" ]] || return 0
    if "$ENGINE" inspect --format '{{range .Mounts}}{{println .Destination}}{{end}}' "$cid" | grep -qx /var/lib/jt-ipam; then return 0; fi
    APP_FILES="$(mktemp -d)"
    if ! "$ENGINE" cp "$cid:/var/lib/jt-ipam/." "$APP_FILES/"; then
        echo "[jt-ipam] could not copy the uploaded files out of the old container; stopping before it is replaced." >&2
        rm -rf "$APP_FILES"
        exit 1
    fi
}
restore_app_files() {
    [[ -n "$APP_FILES" ]] || return 0
    local cid; cid="$(backend_id)"
    if [[ -n "$cid" ]] && "$ENGINE" cp "$APP_FILES/." "$cid:/var/lib/jt-ipam/" \
            && "$ENGINE" exec -u 0 "$cid" chown -R 10001:10001 /var/lib/jt-ipam; then
        rm -rf "$APP_FILES"
        APP_FILES=""
        echo "[jt-ipam] uploaded files moved to the appdata volume"
    else
        echo "[jt-ipam] could not put the uploaded files into the new volume; they are in $APP_FILES" >&2
    fi
}
