# shellcheck shell=bash
# Sourced by scripts/jt-ipam.sh and agent/jt-ipam-relay-node-installer.sh. The caller provides log, warn,
# REPO_ROOT (the directory that holds scripts/, agent/ and deploy/).

# Sunshine gateway (optional; browser remote desktop to PCs that run Sunshine). It is the official
# release of moonlight-web-stream, checked against scripts/sunshine-gateway/SHA256SUMS and run
# unmodified on 127.0.0.1, one process per PC, started by agent/jt_ipam_relay.py. Installed on every install / upgrade so that turning
# the feature on in the web UI is all an administrator has to do; any failure only warns.
# Offline hosts: --sunshine-tarball <file>.
SUNSHINE_PREFIX=/opt/jt-ipam-sunshine-gateway
SUNSHINE_UNIT=jt-ipam-sunshine-gateway.service
SUNSHINE_STATE=/var/lib/jt-ipam-sunshine-gateway

_sunshine_skipped() {
    warn "Sunshine gateway was not installed/updated (optional -- everything else works):"
    warn "  $1"
    warn "  Retry: sudo $0 upgrade    Offline host: download $2"
    warn "  from $SUNSHINE_GATEWAY_URL/ and add --sunshine-tarball <file>"
}

# Is there a build for this kind of processor at all?
sunshine_gateway_available() { grep -q " moonlight-web-$(uname -m)-" "$REPO_ROOT/scripts/sunshine-gateway/SHA256SUMS"; }

# install_sunshine_gateway_files <secret file> <group that may read it> [tarball]
# Returns 1 when the gateway is not there afterwards (already explained); 0 when it was installed and started.
install_sunshine_gateway_files() {
    local secret="$1" group="$2" given="${3:-}"
    local src="$REPO_ROOT/scripts/sunshine-gateway" name want got tmp i
    local SUNSHINE_GATEWAY_VERSION="" SUNSHINE_GATEWAY_URL=""
    # shellcheck source=/dev/null
    source "$src/source.env"
    name="moonlight-web-$(uname -m)-unknown-linux-musl.tar.gz"
    want="$(awk -v f="$name" '$2==f {print $1}' "$src/SHA256SUMS" 2>/dev/null || true)"
    if [[ -z "$want" ]]; then
        log "Sunshine gateway: no build for $(uname -m); skipped (optional)."
        return 1
    fi
    if [[ "$(cat "$SUNSHINE_PREFIX/SHA256" 2>/dev/null || true)" != "$want" || ! -x "$SUNSHINE_PREFIX/web-server" ]]; then
        log "Installing the Sunshine gateway $SUNSHINE_GATEWAY_VERSION (optional, browser remote desktop)…"
        tmp="$(mktemp -d)"
        if [[ -n "$given" ]]; then
            cp "$given" "$tmp/$name" 2>/dev/null || true
        else
            curl -fsSL --retry 2 --connect-timeout 15 --max-time 300 -o "$tmp/$name" "$SUNSHINE_GATEWAY_URL/$name" 2>/dev/null || true
        fi
        if [[ ! -s "$tmp/$name" ]]; then
            rm -rf "$tmp"; _sunshine_skipped "could not get $name" "$name"; return 1
        fi
        got="$(sha256sum "$tmp/$name" | cut -d' ' -f1)"
        if [[ "$got" != "$want" ]]; then
            rm -rf "$tmp"; _sunshine_skipped "checksum mismatch (expected $want, got $got)" "$name"; return 1
        fi
        # Only the program: its own web pages are not needed and are not served
        if ! tar -C "$tmp" -xzf "$tmp/$name" package/web-server; then
            rm -rf "$tmp"; _sunshine_skipped "could not unpack $name" "$name"; return 1
        fi
        systemctl stop "$SUNSHINE_UNIT" 2>/dev/null || true
        install -d -m 0755 "$SUNSHINE_PREFIX"
        install -m 0755 "$tmp/package/web-server" "$SUNSHINE_PREFIX/web-server"
        printf '%s\n' "$want" > "$SUNSHINE_PREFIX/SHA256"
        printf '%s\n' "$SUNSHINE_GATEWAY_VERSION" > "$SUNSHINE_PREFIX/VERSION"
        rm -rf "$tmp"
    fi
    install -m 0644 "$REPO_ROOT/deploy/systemd/jt-ipam-sunshine-gateway.json" "$SUNSHINE_PREFIX/config.json"
    install -m 0644 "$REPO_ROOT/agent/jt_ipam_relay.py" "$SUNSHINE_PREFIX/jt_ipam_relay.py"
    install -m 0644 "$REPO_ROOT/deploy/systemd/$SUNSHINE_UNIT" "/etc/systemd/system/$SUNSHINE_UNIT"
    if [[ ! -s "$secret" ]]; then
        ( umask 077; openssl rand -hex 32 > "$secret" )
    fi
    # Also when it is there already: an upgrade before 1.0.46 may have left it to root alone, then the backend cannot read it
    if [[ -f "$secret" && ! -L "$secret" ]]; then
        chown "root:$group" "$secret"
        chmod 0640 "$secret"
    fi
    systemctl daemon-reload
    systemctl enable "$SUNSHINE_UNIT" >/dev/null 2>&1 || true
    systemctl restart "$SUNSHINE_UNIT" 2>/dev/null || true
    for i in $(seq 1 20); do
        (exec 3<>/dev/tcp/127.0.0.1/18111) 2>/dev/null && break
        sleep 0.5
    done
    return 0
}
