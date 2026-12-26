#!/usr/bin/env bash
# jt-ipam relay node: install, update and remove.
#
# A relay node takes over the RDP, VNC and Sunshine connections of browsers from the jt-ipam server. Install it on
# another host (never on the jt-ipam server itself): Debian 12/13, Ubuntu 22.04/24.04/26.04, or RHEL / Rocky /
# AlmaLinux 9 and 10. The command with its registration code comes from jt-ipam: Admin -> Relay nodes -> add a node.
#
#   curl ... /api/v1/relay-node/installer.sh | sudo env JT_IPAM_URL=https://ipam.example.com JT_IPAM_PIN=sha256//... \
#       JT_IPAM_RELAY_CODE=<code> bash
#
# Settings (kept in /etc/jt-ipam-relay.env; the ones not given on a later run stay as they are):
#   JT_IPAM_URL, JT_IPAM_PIN     the jt-ipam server and its public key (empty: the certificate is checked by the system)
#   JT_IPAM_RELAY_CODE           registration code, valid once and for 30 minutes; not needed when already registered
#   JT_IPAM_RELAY_LISTEN         [address]:port to listen on (default: the port of the node's address in jt-ipam)
#   JT_IPAM_RELAY_ALLOW          networks this node may connect to, comma separated (default: whatever jt-ipam admits)
#   JT_IPAM_RELAY_CERT, JT_IPAM_RELAY_CERT_KEY   certificate files on this host (when the node uses its own)
# Arguments:
#   install (default) | update | uninstall
#   --guacd-tarball FILE, --sunshine-tarball FILE   hosts without internet access
#
# What it sets up: /opt/jt-ipam-relay (program, owned by root), user jtipam-relay, /var/lib/jt-ipam-relay (state),
#   jt-ipam-relay-node.service, jt-ipam-relay-update.timer, plus guacd and the Sunshine gateway on 127.0.0.1.
# Updates: every 5 minutes the timer asks jt-ipam for the signed file list. Files are only installed when the
#   signature verifies and the list is newer; while somebody is connected the update waits, for a day at most.
#   guacd or the Sunshine gateway that could not be downloaded is tried again every hour.
set -euo pipefail

DEST=/opt/jt-ipam-relay
STATE=/var/lib/jt-ipam-relay
ENVFILE=/etc/jt-ipam-relay.env
RUN_USER=jtipam-relay
NODE_UNIT=jt-ipam-relay-node.service
TIMER=jt-ipam-relay-update.timer
SECRET=/etc/jt-ipam/sunshine-gateway.secret
SETTINGS=(JT_IPAM_URL JT_IPAM_PIN JT_IPAM_RELAY_KEY JT_IPAM_RELAY_LISTEN JT_IPAM_RELAY_ALLOW JT_IPAM_RELAY_CERT JT_IPAM_RELAY_CERT_KEY)

# Signs the file list. Nothing else can put a program on this host: neither a fake jt-ipam nor a compromised one.
SIGNING_PUBKEY='-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEA58yoM59293eHgMFKcrE6
nWfpIWVQqHr7SJIhyXmCjaAQVoqwCY2VNqinJIMGGDE2wAiKKjxm8xSi+0Cx89/f
F/hNAs59s+T9m8q4pV7f39QW/AeREcMj+1qk3Y+f4XbarAh2kd82f9eNx4mQ7P+1
AIpyFTfPRsX/lzcNVZ8L9PcwgOA08qydmiuJ0yLNR987OMaWuc2wRIXjcYmwjYLX
rpqxDC+jCccY2Ni25nCrJzJIoqGbhWJP5Ddu3lq/gD37DiNoqmleNYiDeEAM1/w7
LtplmMF0Pn4QsMvcRzgORMwYoBFrT09ouC3iKiIcZNlDnlg9dBvpE1QmyY2EwLVx
S7Y+FmMPyfgTvKQyT2s63+3KrXhR3nOESdfolZdbjW09dEybI6TPSRjAlQKl7cuI
KyJeySlxeFu4ARscP6HcmoBNVpqLZP2epoDz0mORCeGG9U2K4yDDHZwrmI+U+/Bv
O7LX+hO8YXbYeONCuztgg1MiwFyWdPk+xg0/jC651a2NAgMBAAE=
-----END PUBLIC KEY-----'

log()  { echo "==> $*"; }
warn() { echo "[warn] $*" >&2; }
die()  { echo "ERROR: $*" >&2; exit 1; }

# main() is defined first and called on the last line, so a download that was cut off does nothing.
main() {
    local mode=install
    GUACD_TARBALL="" SUNSHINE_TARBALL=""
    while (( $# )); do
        case "$1" in
            install|update|uninstall) mode="$1"; shift ;;
            upgrade) mode=update; shift ;;
            apply) mode=apply; APPLY_FROM="${2:?}"; shift 2 ;;
            --guacd-tarball) GUACD_TARBALL="$(readlink -f "${2:?}")"; shift 2 ;;
            --sunshine-tarball) SUNSHINE_TARBALL="$(readlink -f "${2:?}")"; shift 2 ;;
            *) die "unknown argument: $1 (see the first lines of this script)" ;;
        esac
    done
    [[ $EUID -eq 0 ]] || die "please run as root (sudo)"
    command -v systemctl >/dev/null || die "systemd is required"
    if [[ -f /etc/jt-ipam/backend.env || -f /etc/systemd/system/jt-ipam-backend.service ]]; then
        die "this is a jt-ipam server: it already handles connections itself. Install the relay node on another host."
    fi
    [[ "$mode" == uninstall ]] && { uninstall; return; }
    read_settings
    case "$mode" in
        install) do_install ;;
        update)  do_update ;;
        apply)   apply_package "$APPLY_FROM" ;;
    esac
}

# Values given on this run win; the others are kept. Parsed line by line, never sourced.
read_settings() {
    local line k v
    [[ -f "$ENVFILE" ]] || return 0
    while IFS= read -r line || [[ -n "$line" ]]; do
        k="${line%%=*}"; v="${line#*=}"         # not IFS='=': that drops the "=" at the end of JT_IPAM_PIN
        [[ " ${SETTINGS[*]} " == *" $k "* && -z "${!k+x}" ]] && printf -v "$k" '%s' "$v"
    done < "$ENVFILE"
    return 0
}

write_settings() {
    local k tmp="$ENVFILE.new"
    ( umask 077; : > "$tmp" )
    for k in "${SETTINGS[@]}"; do
        [[ "${!k:-}" == *$'\n'* ]] && die "$k must be one line"
        [[ -n "${!k:-}" ]] && printf '%s=%s\n' "$k" "${!k}" >> "$tmp"
    done
    mv -f "$tmp" "$ENVFILE"
}

packages() {   # what this script and the node need; guacd brings its own list
    local need=() c
    for c in python3 openssl curl tar runuser; do command -v "$c" >/dev/null || need+=("$c"); done
    if command -v apt-get >/dev/null; then
        DEBIAN_FRONTEND=noninteractive apt-get update -qq || warn "apt-get update failed; going on with the current lists"
        need=("${need[@]/runuser/util-linux}")
        (( ${#need[@]} == 0 )) || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ca-certificates "${need[@]}"
    elif (( ${#need[@]} )); then
        dnf install -y -q "${need[@]/runuser/util-linux}"
    fi
}

as_node() {   # <command...>  runs as the service user, with what the program needs to verify jt-ipam
    runuser -u "$RUN_USER" -- env -i PATH=/usr/bin:/bin LANG=C.UTF-8 JT_IPAM_URL="$JT_IPAM_URL" JT_IPAM_PIN="${JT_IPAM_PIN:-}" \
        JT_IPAM_TRUST_FILE="$STATE/jt-ipam-trust" "$@"
}

serial_of() { [[ ! -f "$1" ]] || sed -n '1s/^# serial \([0-9]\{1,12\}\)$/\1/p' "$1"; }   # nothing when there is no list yet

# verify_list <list> <signature>: signed by the project, and not older than what is installed
verify_list() {
    local pub sig new old
    pub="$(mktemp)"; sig="$(mktemp)"
    printf '%s\n' "$SIGNING_PUBKEY" > "$pub"
    if ! base64 -d "$2" > "$sig" 2>/dev/null || ! openssl dgst -sha256 -verify "$pub" -signature "$sig" "$1" >/dev/null 2>&1; then
        rm -f "$pub" "$sig"; die "the signature of the relay node package is not valid -- NOT installing it"
    fi
    rm -f "$pub" "$sig"
    new="$(serial_of "$1")"; old="$(serial_of "$DEST/package.sha256")"
    [[ -n "$new" ]] || die "the relay node package has no serial"
    (( new >= ${old:-0} )) || die "jt-ipam offers an older relay node package than the installed one -- NOT installing it"
}

# unpack <list> <tar.gz> <directory>: only the files of the verified list, and only when their checksums match
unpack() {
    local f names=()
    while read -r _ f; do names+=("$f"); done < <(grep -v '^#' "$1")
    tar -C "$3" --no-same-owner --no-same-permissions -xzf "$2" -- "${names[@]}" || die "the relay node package is not complete"
    for f in "${names[@]}"; do [[ -f "$3/$f" && ! -L "$3/$f" ]] || die "unexpected content in the relay node package: $f"; done
    ( cd "$3" && grep -v '^#' "$1" | sha256sum -c --quiet --strict - ) || die "checksum mismatch in the relay node package"
}

do_install() {
    : "${JT_IPAM_URL:?JT_IPAM_URL is required, e.g. https://ipam.example.com}"
    JT_IPAM_URL="${JT_IPAM_URL%/}"
    # 括號運算式裡 ] 要放最前面；寫成 \] 會提前結束，任何網址都比對不到
    local url_re='^https://[]A-Za-z0-9.:_[-]+$'
    [[ "$JT_IPAM_URL" =~ $url_re ]] || die "JT_IPAM_URL must look like https://ipam.example.com"
    [[ -n "${JT_IPAM_RELAY_CODE:-}${JT_IPAM_RELAY_KEY:-}" ]] \
        || die "JT_IPAM_RELAY_CODE is required (jt-ipam: Admin -> Relay nodes -> registration code)"
    log "Checking what this host needs"
    packages
    id "$RUN_USER" >/dev/null 2>&1 || useradd --system --home-dir "$STATE" --shell /usr/sbin/nologin "$RUN_USER"
    install -d -m 0700 -o "$RUN_USER" -g "$RUN_USER" "$STATE"
    install -d -m 0755 "$DEST"
    # A different server check than last time replaces what the node had learned by itself
    [[ -n "${JT_IPAM_RELAY_CODE:-}" ]] && rm -f "$STATE/jt-ipam-trust"

    log "Downloading the relay node from $JT_IPAM_URL"
    local tmp f opts=(-fsSL --connect-timeout 10 --max-time 120 --retry 2)
    tmp="$(mktemp -d)"
    [[ -n "${JT_IPAM_PIN:-}" ]] && opts+=(-k --pinnedpubkey "$JT_IPAM_PIN")
    for f in package.sha256 package.sha256.sig package.tar.gz; do
        curl "${opts[@]}" -o "$tmp/$f" "$JT_IPAM_URL/api/v1/relay-node/$f" \
            || die "could not download $f from $JT_IPAM_URL (unreachable, or its certificate does not verify)"
    done
    verify_list "$tmp/package.sha256" "$tmp/package.sha256.sig"
    install -d "$tmp/files"
    unpack "$tmp/package.sha256" "$tmp/package.tar.gz" "$tmp/files"

    if [[ -n "${JT_IPAM_RELAY_CODE:-}" ]]; then
        log "Registering this node"
        local line key="" url="" name=""
        install -m 0755 "$tmp/files/agent/jt_ipam_relay.py" "$DEST/jt_ipam_relay.py"
        printf '%s\n' "$JT_IPAM_RELAY_CODE" | as_node /usr/bin/python3 -I "$DEST/jt_ipam_relay.py" enroll > "$tmp/enrolled" \
            || die "jt-ipam did not accept the registration code (used or older than 30 minutes? make a new one)"
        while IFS= read -r line; do
            case "$line" in key=*) key="${line#*=}" ;; public_url=*) url="${line#*=}" ;; name=*) name="${line#*=}" ;; esac
        done < "$tmp/enrolled"
        [[ -n "$key" ]] || die "jt-ipam did not return a key"
        JT_IPAM_RELAY_KEY="$key"
        if [[ -z "${JT_IPAM_RELAY_LISTEN:-}" ]]; then
            JT_IPAM_RELAY_LISTEN=":443"
            [[ "$url" =~ :([0-9]+)$ ]] && JT_IPAM_RELAY_LISTEN=":${BASH_REMATCH[1]}"
        fi
        write_settings          # the code cannot be used again: keep the key before anything else can fail
        log "Registered as \"$name\" ($url)"
        self_signed "$url"
    fi
    write_settings
    cp "$tmp/package.sha256" "$tmp/files/package.sha256"
    apply_package "$tmp/files"
    rm -rf "$tmp"
    sleep 2
    summary
}

# The certificate used until jt-ipam provides one (or for testing); browsers do not accept it by themselves
self_signed() {
    [[ -s "$STATE/self_signed-cert.pem" ]] && return 0
    local host="${1#https://}" san tmp f
    host="${host%:*}"; [[ "$1" =~ ^https://\[ ]] && { host="${1#https://[}"; host="${host%%]*}"; }
    san="DNS:$host"; [[ "$host" =~ ^[0-9.]+$ || "$host" == *:* ]] && san="IP:$host"
    tmp="$(mktemp -d)"
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 825 -subj "/CN=jt-ipam relay node" \
        -addext "subjectAltName=$san" -keyout "$tmp/key.pem" -out "$tmp/cert.pem" 2>/dev/null \
        || die "openssl could not create a certificate for $host"
    for f in key cert; do put_state "self_signed-$f.pem" < "$tmp/$f.pem"; done
    rm -rf "$tmp"
}

# Files in the state directory are written as the service user: that directory is not root's
put_state() { runuser -u "$RUN_USER" -- sh -c 'umask 077; cat > "$1.new" && mv -f "$1.new" "$1"' _ "$STATE/$1"; }

# cmp (diffutils) is missing on minimal RHEL-family installations; sha256sum is always there
same_file() { [[ -f "$2" && "$(sha256sum < "$1")" == "$(sha256sum < "$2")" ]]; }

sync_files() {   # certificate files of this host -> where the node can read them; the node notices by itself
    local n src
    [[ -n "${JT_IPAM_RELAY_CERT:-}" && -n "${JT_IPAM_RELAY_CERT_KEY:-}" ]] || return 0
    for n in cert key; do
        src="$JT_IPAM_RELAY_CERT"; [[ "$n" == key ]] && src="$JT_IPAM_RELAY_CERT_KEY"
        [[ -s "$src" ]] || { warn "$src is missing or empty; keeping the certificate in use"; return 0; }
    done
    for n in key cert; do
        src="$JT_IPAM_RELAY_CERT"; [[ "$n" == key ]] && src="$JT_IPAM_RELAY_CERT_KEY"
        same_file "$src" "$STATE/file-$n.pem" || put_state "file-$n.pem" < "$src"
    done
}

busy() {   # is somebody connected? The number is written by the service, so read it as the service and briefly
    local n
    systemctl is-active --quiet "$NODE_UNIT" || return 1
    n="$(runuser -u "$RUN_USER" -- timeout 5 head -c 6 "$STATE/sessions" 2>/dev/null | tr -cd 0-9 || true)"
    [[ "${n:-0}" != 0 ]] || return 1
    log "$n open connection(s)"
}

older_than() { [[ ! -f "$1" || -n "$(find "$1" -mmin "+$2" 2>/dev/null)" ]]; }   # <file> <minutes>

do_update() {
    [[ -n "${JT_IPAM_RELAY_KEY:-}" && -f "$DEST/jt_ipam_relay.py" ]] || die "no relay node is installed here"
    sync_files
    local tmp f
    tmp="$(mktemp -d)"
    for f in package.sha256 package.sha256.sig; do
        as_node /usr/bin/python3 -I "$DEST/jt_ipam_relay.py" fetch "$f" > "$tmp/$f" \
            || { warn "jt-ipam is not reachable; trying again later"; rm -rf "$tmp"; return 0; }
    done
    if same_file "$tmp/package.sha256" "$DEST/package.sha256" && [[ -z "$GUACD_TARBALL$SUNSHINE_TARBALL" ]]; then
        if [[ ! -f "$DEST/incomplete" ]] || ! older_than "$DEST/incomplete" 60 || busy; then
            rm -rf "$tmp"; return 0
        fi
        log "Trying again: $(cat "$DEST/incomplete")"
    fi
    verify_list "$tmp/package.sha256" "$tmp/package.sha256.sig"
    [[ -f "$DEST/waiting" ]] || : > "$DEST/waiting"
    if ! older_than "$DEST/waiting" 1440 && busy; then
        log "A new version is waiting until they have ended (24 hours at most)"
        rm -rf "$tmp"; return 0
    fi
    as_node /usr/bin/python3 -I "$DEST/jt_ipam_relay.py" fetch package.tar.gz > "$tmp/package.tar.gz" \
        || { warn "could not download the package; trying again later"; rm -rf "$tmp"; return 0; }
    install -d "$tmp/files"
    unpack "$tmp/package.sha256" "$tmp/package.tar.gz" "$tmp/files"
    cp "$tmp/package.sha256" "$tmp/files/package.sha256"
    log "Updating the relay node"
    packages
    # the new version of this script knows how to install the new files
    local more=()
    [[ -n "$GUACD_TARBALL" ]] && more+=(--guacd-tarball "$GUACD_TARBALL")
    [[ -n "$SUNSHINE_TARBALL" ]] && more+=(--sunshine-tarball "$SUNSHINE_TARBALL")
    bash "$tmp/files/agent/jt-ipam-relay-node-installer.sh" apply "$tmp/files" "${more[@]}"
    rm -rf "$tmp"
}

apply_package() {   # <verified files>
    REPO_ROOT="$1"
    # shellcheck source=/dev/null
    source "$REPO_ROOT/scripts/guacd/os-tag.sh"
    # shellcheck disable=SC2034  # read by scripts/guacd/install.sh
    OS_FAMILY="$(jt_os_family)"
    # shellcheck source=/dev/null
    source "$REPO_ROOT/scripts/guacd/install.sh"
    # shellcheck source=/dev/null
    source "$REPO_ROOT/scripts/sunshine-gateway/install.sh"
    install -d -m 0755 /etc/jt-ipam
    if [[ ! -s "$SECRET" ]]; then ( umask 077; openssl rand -hex 32 > "$SECRET" ); fi
    local missing=()
    ensure_guacd_current "$GUACD_TARBALL"
    guacd_is_current || missing+=(guacd)
    install_sunshine_gateway_files "$SECRET" root "$SUNSHINE_TARBALL" || { sunshine_gateway_available && missing+=("Sunshine gateway"); }
    sync_files
    install -m 0755 "$REPO_ROOT/agent/jt_ipam_relay.py" "$DEST/jt_ipam_relay.py"
    install -m 0755 "$REPO_ROOT/agent/jt-ipam-relay-node-installer.sh" "$DEST/setup.sh.new"
    mv -f "$DEST/setup.sh.new" "$DEST/setup.sh"         # the timer may be running the old file right now
    local u
    for u in "$NODE_UNIT" jt-ipam-relay-update.service "$TIMER"; do
        install -m 0644 "$REPO_ROOT/deploy/systemd/$u" "/etc/systemd/system/$u"
    done
    systemctl daemon-reload
    systemctl enable "$NODE_UNIT" >/dev/null 2>&1 || true
    systemctl restart "$NODE_UNIT"
    systemctl enable --now "$TIMER" >/dev/null 2>&1 || true
    install -m 0644 "$REPO_ROOT/package.sha256" "$DEST/package.sha256"     # last: an interrupted update starts over
    rm -f "$DEST/waiting" "$DEST/incomplete"
    if (( ${#missing[@]} )); then printf '%s\n' "${missing[*]}" > "$DEST/incomplete"; fi
}

summary() {
    local state=running
    systemctl is-active --quiet "$NODE_UNIT" || state="NOT running: journalctl -u ${NODE_UNIT%.service} -n 50 --no-pager"
    cat <<EOF

  jt-ipam relay node: $state
    listens on : ${JT_IPAM_RELAY_LISTEN}
    settings   : $ENVFILE
    updates    : by itself, checked every 5 minutes ($TIMER)

  This host needs: browsers -> ${JT_IPAM_RELAY_LISTEN##*:}/tcp here; from here -> $JT_IPAM_URL and the target
  computers (RDP 3389, VNC 5900 and up, Sunshine 47984-48010 TCP and UDP).

  Next: jt-ipam -> Admin -> Relay nodes: run the test there, then enable the node.
  Remove: sudo $DEST/setup.sh uninstall
EOF
}

uninstall() {
    systemctl disable --now "$TIMER" "$NODE_UNIT" jt-ipam-sunshine-gateway.service jt-ipam-guacd.service 2>/dev/null || true
    rm -f "/etc/systemd/system/$NODE_UNIT" "/etc/systemd/system/$TIMER" /etc/systemd/system/jt-ipam-relay-update.service \
        /etc/systemd/system/jt-ipam-sunshine-gateway.service /etc/systemd/system/jt-ipam-guacd.service "$ENVFILE" "$SECRET"
    rmdir /etc/jt-ipam 2>/dev/null || true
    systemctl daemon-reload 2>/dev/null || true
    rm -rf "$DEST" "$STATE" /opt/jt-ipam-guacd /opt/jt-ipam-sunshine-gateway
    userdel "$RUN_USER" 2>/dev/null || true
    log "The relay node is removed. Delete it in jt-ipam as well (Admin -> Relay nodes)."
}

main "$@"
