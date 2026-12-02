#!/usr/bin/env bash
# Build all images on an internet-connected host and save them into ONE archive,
# so they can be carried to an air-gapped (no-internet) host and loaded there.
#
#   online host :  ./offline-export.sh [--rhel 9|10 ...] [archive name]
#                    -> jt-ipam-images-<sha>.tar.gz
#                    -> jt-ipam-docker-rpms-el<N>.tar.gz for each --rhel (Docker CE for an air-gapped
#                       RHEL / Rocky / AlmaLinux host, which cannot reach download.docker.com)
#   air-gapped  :  ./offline-import.sh <archive>
#
# Why: on the internal host `docker compose build` / pull can't reach Docker Hub,
# so the app images AND the base images (postgres/redis) must travel pre-built.
set -euo pipefail
cd "$(dirname "$0")"

RHEL_VERSIONS=()
ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --rhel) [[ "${2:-}" =~ ^(9|10)$ ]] || { echo "usage: --rhel 9|10" >&2; exit 2; }; RHEL_VERSIONS+=("$2"); shift 2 ;;
    *) ARGS+=("$1"); shift ;;
  esac
done
set -- "${ARGS[@]+"${ARGS[@]}"}"
REPO_ROOT="$(git -C ../.. rev-parse --show-toplevel 2>/dev/null || (cd ../.. && pwd))"

# shellcheck source=engine.sh
. ./engine.sh          # ENGINE (docker | podman) and dc (its compose)

# Base images the compose pulls — they can't be pulled on the air-gapped host, so ship them too.
# BASE_IMAGES (engine.sh): same names as docker-compose.yml
APP_IMAGES="jt-ipam-backend:local jt-ipam-web:local"

sha="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo manual)"
OUT="${1:-jt-ipam-images-${sha}.tar.gz}"

echo "[export] building app images (jt-ipam-backend / jt-ipam-web)..."
dc build
echo "[export] pulling base images: $BASE_IMAGES"
for img in $BASE_IMAGES; do "$ENGINE" pull "$img"; done
echo "[export] saving all images -> $OUT (this file is large)..."
"$ENGINE" save $APP_IMAGES $BASE_IMAGES | gzip > "$OUT"

# Docker CE for an air-gapped RHEL-family host: the five packages from Docker's own repository, signature-checked
# here against Docker's key. Their dependencies (container-selinux, iptables, ...) are RHEL packages: the
# air-gapped host installs them from its own media or local mirror, like any other RHEL package.
for v in "${RHEL_VERSIONS[@]+"${RHEL_VERSIONS[@]}"}"; do
  rpm_out="jt-ipam-docker-rpms-el${v}.tar.gz"
  tmp="$(mktemp -d)"; mkdir -p "$tmp/docker-rpms-el${v}"
  echo "[export] downloading Docker CE RPMs for RHEL ${v} -> $rpm_out"
  "$ENGINE" run --rm -v "$tmp/docker-rpms-el${v}:/out" docker.io/rockylinux/rockylinux:9 bash -c "
    set -e
    curl -fsSL -o /out/docker.gpg https://download.docker.com/linux/rhel/gpg
    rpm --import /out/docker.gpg
    dnf -q -y install dnf-plugins-core >/dev/null
    dnf -q download --destdir /out --repofrompath=dockerce,https://download.docker.com/linux/rhel/${v}/x86_64/stable \
        --repo=dockerce docker-ce docker-ce-cli containerd.io docker-compose-plugin docker-buildx-plugin
    rpm -K /out/*.rpm | grep -v 'digests signatures OK' && { echo 'signature check failed' >&2; exit 1; } || true
    chown -R $(id -u):$(id -g) /out"
  cat > "$tmp/docker-rpms-el${v}/INSTALL.txt" <<TXT
Docker CE for RHEL / Rocky Linux / AlmaLinux ${v} (x86_64), downloaded from download.docker.com by jt-ipam's
offline-export.sh and signature-checked against docker.gpg. On the air-gapped host:

  sudo rpm --import docker.gpg
  sudo dnf install ./*.rpm          # dependencies (container-selinux, iptables, ...) come from your OS media / local repo
  sudo systemctl enable --now docker

Then load and start jt-ipam with deploy/docker/offline-import.sh.
TXT
  tar -C "$tmp" -czf "$rpm_out" "docker-rpms-el${v}"
  rm -rf "$tmp"
  echo "[export] $rpm_out: $(tar -tzf "$rpm_out" | grep -c '\.rpm$') RPMs"
done

echo
echo "[export] done: $OUT  ($(du -h "$OUT" | cut -f1))"
echo "[export] carry to the air-gapped host:"
echo "         1) $OUT"
echo "         2) the whole jt-ipam repo folder (compose needs the build-context path to exist,"
echo "            even though --no-build means it is never rebuilt there)"
for v in "${RHEL_VERSIONS[@]+"${RHEL_VERSIONS[@]}"}"; do
  echo "         +) jt-ipam-docker-rpms-el${v}.tar.gz (RHEL ${v} without Docker: see INSTALL.txt inside)"
done
echo "[export] then on the air-gapped host, in deploy/docker/:"
echo "         first install :  ./gen-env.sh && ./offline-import.sh $OUT"
echo "         upgrade       :  ./offline-import.sh $OUT     (.env stays; just load the newer archive)"
