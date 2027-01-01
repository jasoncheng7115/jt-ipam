#!/usr/bin/env bash
# jt-ipam certificate distribution agent (pure bash; depends only on curl + coreutils, no Python / jq / YAML).
#
# Periodically (or once) asks jt-ipam "is there a newer version of the certificates I'm responsible for".
# If so, downloads each raw PEM part via curl, writes them to the site atomically, reloads only after
# config-test passes, rolls back automatically on failure, then reports the result back to jt-ipam.
#
# Config file (default /etc/jt-ipam-cert-agent/config, KEY=VALUE, one setting per line, sourced here):
#
#   SERVER=https://ipam.example.com
#   AGENT_KEY=<enrollment key>
#   VERIFY_TLS=true            # set false if the server cert is self-signed, or use CA_CERT / PINNED_PUBKEY
#   # CA_CERT=/etc/ssl/certs/ipam-ca.pem
#   # PINNED_PUBKEY=sha256//<base64>   # pin the jt-ipam server's public key (the install command fills this in);
#   #                                  # with a pin the agent only talks to that server, self-signed or not
#   AUTO_UPDATE=true           # auto-update self when the server has a newer agent
#   AUTO_PIN=true              # an agent that does not verify jt-ipam switches to verifying it by itself
#                              # (system CAs, else the server's public key), and follows a certificate
#                              # change signed by this jt-ipam; set false to keep the TLS settings above as-is
#   TLS_BASE=/etc/ssl/jt-ipam  # default write directory for built-in profiles
#
#   # Each deployment is a group of DEPLOY_<N>_* lines (one setting per line). N = 1, 2, 3, ...
#   #
#   # QUICK MODE (preferred): name the cert + service; the agent writes fixed paths and reloads.
#   #   DEPLOY_1_CERT=wildcard-example-com
#   #   DEPLOY_1_PROFILE=nginx
#   #   Where each profile writes (base = TLS_BASE, <cert> = DEPLOY_<N>_CERT):
#   #     nginx    cert+chain <base>/<cert>.fullchain.pem  key <base>/<cert>.key   reload: systemctl reload nginx
#   #     apache   cert <base>/<cert>.crt  chain .chain.pem  key .key              reload: systemctl reload apache2||httpd
#   #     haproxy  combined <base>/<cert>.pem (cert+chain+key)                     reload: systemctl reload haproxy
#   #     postfix  cert+chain <base>/<cert>.fullchain.pem  key .key                reload: systemctl reload postfix
#   #     dovecot  cert+chain <base>/<cert>.fullchain.pem  key .key                reload: systemctl reload dovecot
#   #     pve      /etc/pve/local/pveproxy-ssl.pem + .key (root:www-data 640)  reload: systemctl restart pveproxy
#   #     pmg      /etc/pmg/pmg-api.pem (root:www-data 640) + pmg-tls.pem (root:root 600)  reload: systemctl restart pmgproxy + pmgdaemon restart
#   #     pbs      /etc/proxmox-backup/proxy.pem + .key (root:backup 640)  reload: systemctl reload|restart proxmox-backup-proxy
#   #     pdm      /etc/proxmox-datacenter-manager/auth/api.pem + api.key (root:www-data 640)  reload: systemctl restart proxmox-datacenter-api.service
#   #     wazuh-dashboard  /etc/wazuh-dashboard/certs/dashboard.pem + dashboard-key.pem  reload: systemctl restart wazuh-dashboard
#   #     jitsi    docker-jitsi-meet web: /root/.jitsi-meet-cfg/web/keys/cert.crt + cert.key  reload: docker restart <jitsi web container>
#   #     coturn   /etc/coturn/certs/turn.crt + turn.key (root:65534)  reload: docker restart coturn (or systemctl coturn)
#   #     zimbra   commercial cert via zmcertmgr deploycrt comm + zmcontrol restart (needs intermediate/root in chain)
#   #   Then point your service config at the path(s) above.
#   #
#   # MANUAL MODE: choose exactly where each file goes (set RELOAD yourself or keep PROFILE for its reload):
#   #   DEPLOY_1_CERT=wildcard-example-com
#   #   DEPLOY_1_FULLCHAIN=/etc/nginx/ssl/site.pem  DEPLOY_1_KEY=/etc/nginx/ssl/site.key  DEPLOY_1_RELOAD=systemctl reload nginx
#   #   Other path fields: DEPLOY_1_CRT= (leaf)  DEPLOY_1_CHAIN=  DEPLOY_1_COMBINED=  DEPLOY_1_TEST=
#
#   # VERIFY (optional): after the reload, connect and check the service presents the new certificate;
#   # if it still presents the old one, the files are put back and the service reloaded again.
#   #   DEPLOY_1_VERIFY=www.example.com:443@127.0.0.1   (host:port[@connect-address]; host is the SNI name)
#   #   DEPLOY_1_VERIFY=smtp://mail.example.com:25@127.0.0.1   (STARTTLS: smtp / imap / pop3 / ftp; needs openssl)
#   #   DEPLOY_1_VERIFY=off   (Proxmox / Cockpit / Webmin verify 127.0.0.1 by default; nginx etc. only when set)
#
# Usage: jt_ipam_cert_agent.sh [--config PATH] [--dry-run] [--force] [--debug] [--upgrade] [--version]
AGENT_VERSION=0.4.181

# Public key that signs this script. Self-update only replaces the agent with a copy whose signature
# verifies against it, so neither a fake server nor a compromised one can push a script that runs as root.
AGENT_SIGNING_PUBKEY='-----BEGIN PUBLIC KEY-----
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

set -u
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
ARGS=("$@")
CONFIG=/etc/jt-ipam-cert-agent/config
STATE_DIR=/var/lib/jt-ipam-cert-agent
STATE_FILE="$STATE_DIR/state"
DRY_RUN=0
FORCE=0
UPGRADE_ONLY=0
DEBUG=0

log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
dbg() { [ "$DEBUG" = 1 ] && log "[debug] $*"; return 0; }
# Run a command string (may contain shell operators); show its output only in --debug, else discard.
run_q() {
  if [ "$DEBUG" = 1 ]; then log "[debug] \$ $1"; eval "$1"; else eval "$1" >/dev/null 2>&1; fi
}
# Run a command (argv form); show its output only in --debug, else discard.
run_qv() {
  if [ "$DEBUG" = 1 ]; then log "[debug] \$ $*"; "$@"; else "$@" >/dev/null 2>&1; fi
}

usage() {
  cat <<EOF
jt-ipam certificate distribution agent v$AGENT_VERSION

Usage: jt_ipam_cert_agent.sh [options]

Options:
  --config PATH   Config file (default: /etc/jt-ipam-cert-agent/config)
  --dry-run       Show what would be written / reloaded; make no changes
  --force         Re-deploy even if the certificate is already up to date
  --debug         Verbose: print each command and show its full output
                  (config-test, reload, zmcertmgr, downloads). Default off.
  --upgrade       Update this agent to the server's latest version, then exit
                  (works even if AUTO_UPDATE=false in the config)
  --version       Print the agent version and exit
  -h, --help      Show this help and exit

For each DEPLOY_<N>_* in the config the agent fetches that certificate's
current version and writes it to the target paths, reloading the service only
after a successful config-test (auto-rollback on failure).
Scheduled-run logs: journalctl -u jt-ipam-cert-agent.service
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --config) CONFIG="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --debug) DEBUG=1; shift ;;
    --upgrade) UPGRADE_ONLY=1; shift ;;
    --version) echo "$AGENT_VERSION"; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown arg: $1" >&2; usage >&2; exit 2 ;;
  esac
done

command -v curl >/dev/null 2>&1 || { echo "curl is required" >&2; exit 2; }
[ -r "$CONFIG" ] || { echo "cannot read config file $CONFIG" >&2; exit 2; }
# shellcheck disable=SC1090
. "$CONFIG"
: "${SERVER:?config missing SERVER}"
: "${AGENT_KEY:?config missing AGENT_KEY}"
VERIFY_TLS="${VERIFY_TLS:-true}"
PINNED_PUBKEY="${PINNED_PUBKEY:-}"
AUTO_UPDATE="${AUTO_UPDATE:-true}"
TLS_BASE="${TLS_BASE:-/etc/ssl/jt-ipam}"
SERVER="${SERVER%/}"
API="$SERVER/api/v1/cert-agents"

# How this agent makes sure it is talking to the real jt-ipam (reported to the server, shown on the agent list):
#   pinned   - the server's public key must equal PINNED_PUBKEY (works with a self-signed server certificate)
#   ca       - normal certificate verification against the system CAs or CA_CERT
#   insecure - no verification: anyone who can intercept the traffic could pose as jt-ipam (old default)
# The agent key goes to curl through a pipe, not as an argument: other users on this host can list arguments.
auth_curl() {
  curl --config <(printf 'header = "X-Agent-Key: %s"\n' "$AGENT_KEY") "$@"
}

build_curl() {
  if [ -n "$PINNED_PUBKEY" ]; then TLS_MODE=pinned
  elif [ "$VERIFY_TLS" = "false" ]; then TLS_MODE=insecure
  else TLS_MODE=ca; fi
  CURL=(auth_curl -fsS --max-time 30 -H "X-Agent-Version: $AGENT_VERSION"
        -H "X-Agent-Tls: $TLS_MODE")
  # The pin replaces CA verification (the usual case is a self-signed jt-ipam certificate), so -k goes with it;
  # curl still aborts before sending anything when the key does not match.
  if [ -n "$PINNED_PUBKEY" ]; then CURL+=(-k --pinnedpubkey "$PINNED_PUBKEY")
  elif [ "$VERIFY_TLS" = "false" ]; then CURL+=(-k); fi
  [ -n "${CA_CERT:-}" ] && CURL+=(--cacert "$CA_CERT")
  return 0
}

# ─────────────────── Verifying jt-ipam without a reinstall ───────────────────
# Agents installed before jt-ipam 1.0.20 do not verify the server. Instead of asking for a reinstall on
# every host, the agent switches by itself (AUTO_PIN): it fetches jt-ipam's trust data (the server
# certificate's public key, signed with this jt-ipam's own identity key; the agent key is never sent
# with it), tries normal CA verification, else pins the public key, and only keeps a setting that it
# actually connected with. It remembers the identity key: when jt-ipam later changes its certificate,
# the new key is accepted only with a valid signature from that identity, and only after connecting with it.
# What it learned lives in $STATE_DIR/trust and wins over the config file (the installer removes it).
AUTO_PIN="${AUTO_PIN:-true}"
TRUST_FILE="$STATE_DIR/trust"
TRUST_IDENTITY=""
valid_pin() { [[ "$1" =~ ^sha256//[A-Za-z0-9+/]{43}=$ ]]; }
valid_b64() { [ "${#1}" -lt 4096 ] && [[ "$1" =~ ^[A-Za-z0-9+/]+={0,2}$ ]]; }

load_trust() {
  [ -r "$TRUST_FILE" ] || return 0
  local line mode="" pin="" ident=""
  while IFS= read -r line; do
    case "${line%%=*}" in
      TRUST_MODE) mode="${line#*=}" ;;
      TRUST_PIN) pin="${line#*=}" ;;
      TRUST_IDENTITY) ident="${line#*=}" ;;
    esac
  done < "$TRUST_FILE"
  case "$mode" in
    pinned) valid_pin "$pin" || return 0; PINNED_PUBKEY="$pin"; VERIFY_TLS=true ;;
    ca) PINNED_PUBKEY=""; VERIFY_TLS=true ;;
    *) return 0 ;;
  esac
  valid_b64 "$ident" && TRUST_IDENTITY="$ident"
  return 0
}
load_trust
build_curl

# ─────────────────── Per-profile file list + test + reload ───────────────────
# Outputs to globals: PFILES (each line "kind|path|mode"), PTEST, PRELOAD, PSPECIAL
profile_spec() {
  local profile="$1" cert="$2" base="$3"
  PFILES=""; PTEST=""; PRELOAD=""; PSPECIAL=""
  # PVERIFY: where to check the presented certificate by default. Only for services that present
  # ONE certificate per port — on nginx / apache etc. a guessed SNI name could see another site's
  # certificate and roll back a good deployment, so those verify only when DEPLOY_N_VERIFY is set.
  PVERIFY=""
  case "$profile" in
    nginx)
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|600"
      PTEST="nginx -t"; PRELOAD="systemctl reload nginx" ;;
    apache)
      PFILES="cert|$base/$cert.crt|644
chain|$base/$cert.chain.pem|644
key|$base/$cert.key|600"
      PTEST="apachectl configtest 2>/dev/null || httpd -t"
      PRELOAD="systemctl reload apache2 2>/dev/null || systemctl reload httpd" ;;
    haproxy)
      PFILES="combined|$base/$cert.pem|600"
      PTEST="haproxy -c -f /etc/haproxy/haproxy.cfg"; PRELOAD="systemctl reload haproxy" ;;
    pve)
      # /etc/pve is pmxcfs (FUSE): chmod/chown are not permitted but the fs already
      # serves these files as root:www-data 0640, so the requested owner/mode are a
      # best-effort no-op there (and correct on any non-pmxcfs path).
      PFILES="fullchain|/etc/pve/local/pveproxy-ssl.pem|640|root:www-data
key|/etc/pve/local/pveproxy-ssl.key|640|root:www-data"
      PRELOAD="systemctl restart pveproxy"; PVERIFY="127.0.0.1:8006" ;;
    pmg)
      # pmgproxy runs as www-data and reads pmg-api.pem; pmg-tls.pem (postfix) stays root:root 0600.
      PFILES="combined|/etc/pmg/pmg-api.pem|640|root:www-data
combined|/etc/pmg/pmg-tls.pem|600|root:root"
      PRELOAD="systemctl restart pmgproxy; command -v pmgdaemon >/dev/null 2>&1 && pmgdaemon restart || true"
      PVERIFY="127.0.0.1:8006" ;;
    pbs)
      # proxmox-backup-proxy runs as the 'backup' user and must be able to read proxy.key.
      PFILES="fullchain|/etc/proxmox-backup/proxy.pem|640|root:backup
key|/etc/proxmox-backup/proxy.key|640|root:backup"
      PRELOAD="systemctl reload proxmox-backup-proxy 2>/dev/null || systemctl restart proxmox-backup-proxy"
      PVERIFY="127.0.0.1:8007" ;;
    pdm)
      # Proxmox Datacenter Manager (official: cert+chain -> auth/api.pem, key -> auth/api.key,
      # root:www-data; the API daemon runs as www-data on :8443). Key must NOT be password-protected.
      PFILES="fullchain|/etc/proxmox-datacenter-manager/auth/api.pem|640|root:www-data
key|/etc/proxmox-datacenter-manager/auth/api.key|640|root:www-data"
      PRELOAD="systemctl restart proxmox-datacenter-api.service"; PVERIFY="127.0.0.1:8443" ;;
    wazuh-dashboard)
      # Wazuh dashboard (OpenSearch Dashboards). opensearch_dashboards.yml must point
      # server.ssl.certificate / server.ssl.key at these files (the Wazuh default paths).
      PFILES="fullchain|/etc/wazuh-dashboard/certs/dashboard.pem|640|wazuh-dashboard:wazuh-dashboard
key|/etc/wazuh-dashboard/certs/dashboard-key.pem|640|wazuh-dashboard:wazuh-dashboard"
      PRELOAD="systemctl restart wazuh-dashboard" ;;
    jitsi)
      # docker-jitsi-meet: nginx in the web container terminates TLS. Cert lives in the CONFIG dir
      # (default ~/.jitsi-meet-cfg -> /root/... when run as root) with fixed names cert.crt/cert.key.
      # Non-root or custom CONFIG: use MANUAL MODE to override the paths.
      PFILES="fullchain|/root/.jitsi-meet-cfg/web/keys/cert.crt|644
key|/root/.jitsi-meet-cfg/web/keys/cert.key|600"
      PRELOAD='c=$(docker ps -qf name=jitsi-meet-web 2>/dev/null); [ -n "$c" ] && docker restart $c' ;;
    coturn)
      # coturn (commonly paired with jitsi). The container user (nobody, gid 65534) must read the key.
      # Tries the docker container first, then a native systemd coturn.
      PFILES="fullchain|/etc/coturn/certs/turn.crt|644|root:65534
key|/etc/coturn/certs/turn.key|640|root:65534"
      PRELOAD='c=$(docker ps -qf name=coturn 2>/dev/null); if [ -n "$c" ]; then docker restart $c; else systemctl reload coturn 2>/dev/null || systemctl restart coturn; fi' ;;
    postfix)
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|600"
      PRELOAD="systemctl reload postfix" ;;
    dovecot)
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|600"
      PRELOAD="systemctl reload dovecot" ;;
    caddy)
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|600"
      PRELOAD="systemctl reload caddy" ;;
    traefik)
      # Traefik file provider watches the files; no reload needed.
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|600" ;;
    lighttpd)
      PFILES="combined|$base/$cert.pem|600"
      PTEST="lighttpd -tt -f /etc/lighttpd/lighttpd.conf"; PRELOAD="systemctl reload lighttpd" ;;
    exim4)
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|640"
      PRELOAD="systemctl reload exim4 2>/dev/null || systemctl reload exim" ;;
    mosquitto)
      PFILES="cert|$base/$cert.crt|644
chain|$base/$cert.chain.pem|644
key|$base/$cert.key|600"
      PRELOAD="systemctl restart mosquitto" ;;
    cockpit)
      PFILES="combined|/etc/cockpit/ws-certs.d/$cert.cert|640"
      PRELOAD="systemctl try-restart cockpit.service 2>/dev/null || true"; PVERIFY="127.0.0.1:9090" ;;
    webmin)
      PFILES="combined|/etc/webmin/miniserv.pem|600"
      PRELOAD="systemctl restart webmin"; PVERIFY="127.0.0.1:10000" ;;
    zoraxy)
      # Zoraxy hot-reloads certs from disk; restart only if needed.
      PFILES="fullchain|$base/$cert.crt|644
key|$base/$cert.key|600"
      PRELOAD="systemctl restart zoraxy 2>/dev/null || true" ;;
    jetty)
      # Jetty uses a PKCS#12 keystore (no password); point jetty's SslContextFactory at it.
      PFILES="pkcs12|$base/$cert.p12|640"
      PRELOAD="systemctl reload jetty 2>/dev/null || systemctl restart jetty" ;;
    zimbra)
      PSPECIAL="zimbra" ;;
    files)
      # Files-only: write the cert files to the standard path, no config test,
      # no reload/restart of any service (the operator handles reloading themselves).
      PFILES="fullchain|$base/$cert.fullchain.pem|644
key|$base/$cert.key|640" ;;
    generic)
      : ;;  # overridden entirely via config
    *)
      return 1 ;;
  esac
  return 0
}

# Download one raw PEM part to a file; return 0 on success
fetch_part() {
  local cert="$1" part="$2" dest="$3"
  dbg "fetch $part of '$cert' -> $dest"
  if [ "$DEBUG" = 1 ]; then
    "${CURL[@]}" -G --data-urlencode "cert=$cert" --data-urlencode "part=$part" -o "$dest" "$API/bundle/raw"
    local rc=$?; dbg "fetch $part rc=$rc bytes=$(wc -c <"$dest" 2>/dev/null || echo 0)"; return $rc
  fi
  "${CURL[@]}" -G --data-urlencode "cert=$cert" --data-urlencode "part=$part" \
    -o "$dest" "$API/bundle/raw" 2>/dev/null
}

# ─────────────────── Verify: which certificate does the service actually present? ───────────────────
# served_fp <spec>  — spec is [proto://]host:port[@connect-address]; prints the SHA-256 of the leaf the
# service presents (lowercase hex, same as the server's fingerprint) or nothing when unreachable.
# Uses openssl when present; otherwise curl's %{certs} (curl 7.88+, direct TLS only). Exit 2 = no tool.
served_fp() {
  local spec="$1" proto="" hp addr host port pem=""
  case "$spec" in *://*) proto="${spec%%://*}"; spec="${spec#*://}" ;; esac
  hp="${spec%%@*}"; addr="$hp"; [ "$spec" != "$hp" ] && addr="${spec#*@}"
  host="${hp%:*}"; port="${hp##*:}"
  case "$addr" in *:*) ;; *) addr="$addr:$port" ;; esac
  if command -v openssl >/dev/null 2>&1; then
    local -a o=(openssl s_client -connect "$addr")
    case "$host" in *[!0-9.]*) o+=(-servername "$host") ;; esac   # SNI only for names
    [ -n "$proto" ] && o+=(-starttls "$proto")
    pem="$(timeout 10 "${o[@]}" </dev/null 2>/dev/null)"
  elif [ -z "$proto" ] && command -v curl >/dev/null 2>&1; then
    pem="$(curl -sk --max-time 10 --connect-to "$host:$port:${addr%:*}:${addr##*:}" \
      -o /dev/null -w '%{certs}' "https://$host:$port/" 2>/dev/null)"
  else
    return 2
  fi
  pem="$(printf '%s\n' "$pem" | awk '/-----BEGIN CERTIFICATE-----/{f=1;next} /-----END CERTIFICATE-----/{exit} f')"
  [ -n "$pem" ] || return 1
  printf '%s\n' "$pem" | base64 -d 2>/dev/null | sha256sum | cut -d' ' -f1
}

# wait_fp <spec> <want-fp> <tries>  — poll until the service presents <want-fp>; prints the last seen fp.
wait_fp() {
  local spec="$1" want="$2" tries="$3" i seen=""
  for ((i = 1; i <= tries; i++)); do
    seen="$(served_fp "$spec")"
    [ "$seen" = "$want" ] && { printf '%s' "$seen"; return 0; }
    [ "$i" -lt "$tries" ] && sleep "${VERIFY_WAIT:-3}"
  done
  printf '%s' "$seen"; return 1
}

# ─────────────────── Apply a single deployment ───────────────────
# Global REPORT_LINES accumulates TSV: cert\tprofile\tstatus\tfingerprint\tnot_after\tdry_run\tmessage
REPORT_LINES=()
add_report() {  # cert profile status fp not_after message
  local msg="${6:-}"
  msg="${msg//$'\t'/ }"; msg="${msg//$'\n'/ }"
  REPORT_LINES+=("$(printf '%s\t%s\t%s\t%s\t%s\t%s\t%s' "$1" "$2" "$3" "$4" "$5" "$DRY_RUN" "$msg")")
}

# Writing as root into a directory that may belong to a service account, which can put a link or a pipe under any name
# there, at any moment. So nothing is ever opened by name in it: the file is made ready in our own directory ($tmpd) with
# its final mode and owner, and mv puts it there, by a rename on the same filesystem, otherwise by removing what has the
# name and creating the file exclusively, with mode and owner set through the open file.
mv_over() { mv -fT "$1" "$2" 2>/dev/null || { [ ! -d "$2" ] && mv -f "$1" "$2" 2>/dev/null; }; }

put_file() {  # source path mode owner -> prints why it failed, or what the filesystem did not take
  local new="$2.jtnew" st="$tmpd/out" notes="" step
  local -a steps=("$1")
  # A private file: an empty one goes first, to see whether this filesystem keeps others out of it.
  [ "${3%0}" != "$3" ] && steps=(/dev/null "$1")
  for step in "${steps[@]}"; do
    notes=""
    rm -f "$new" "$st"
    if ! ( umask 077; cat "$step" > "$st" ) 2>/dev/null || ! chmod "$3" "$st"; then
      printf 'cannot write %s' "$2"; return 1
    fi
    # Proxmox pmxcfs (/etc/pve) refuses chmod and chown and manages permissions itself: not a failure.
    [ -z "$4" ] || chown "$4" "$st" 2>/dev/null || notes="owner "
    local want; want="$(stat -c '%a %u:%g' "$st")"
    if ! mv_over "$st" "$new"; then
      rm -f "$new" "$st"; printf 'cannot write %s' "$2"; return 1
    fi
    local got; got="$(stat -c '%a %u:%g' "$new" 2>/dev/null)"
    [ "${got% *}" = "${want% *}" ] || notes="permissions $notes"
    case "$notes" in *owner*) ;; *) [ "${got#* }" = "${want#* }" ] || notes="${notes}owner " ;; esac
    if [ "${3%0}" != "$3" ] && [ "$(ls -ld "$new" 2>/dev/null | cut -c8-10)" != "---" ]; then
      rm -f "$new"; printf 'cannot keep %s private on this filesystem (it would be readable by everyone)' "$2"; return 1
    fi
  done
  mv_over "$new" "$2" || { rm -f "$new"; printf 'cannot replace %s' "$2"; return 1; }
  printf '%s' "${notes% }"
}

put_back() {  # backup path
  if [ -L "$1" ]; then
    rm -f "$2.jtnew"; ln -s "$(readlink "$1")" "$2.jtnew" && mv_over "$2.jtnew" "$2"
  else
    put_file "$1" "$2" "$(stat -c %a "$1")" "$(stat -c %u:%g "$1")" >/dev/null
  fi
}

# Zimbra deploys commercial certs through zmcertmgr (not a plain file copy):
#   stage the key, verifycrt comm, deploycrt comm, then 'zmcontrol restart' as the zimbra user.
# The certificate's chain must contain the intermediate (and root) CA for zmcertmgr to verify.
deploy_zimbra() {  # cert fp not_after
  local cert="$1" fp="$2" na="$3"
  local zmcert=/opt/zimbra/bin/zmcertmgr
  local zssl=/opt/zimbra/ssl/zimbra/commercial
  # zmcertmgr refuses to run as root → it runs via 'su - zimbra'. The files are staged in a new directory
  # that belongs to root; zimbra may read it but not change anything in it.
  local work="<staging directory>"
  if [ ! -x "$zmcert" ]; then
    log "[$cert/zimbra] $zmcert not found — is this a Zimbra host?"
    add_report "$cert" zimbra failed "$fp" "$na" "zmcertmgr not found"; return 1
  fi
  if [ "$DRY_RUN" = 1 ]; then
    log "[$cert/zimbra] (dry-run) would deploy the commercial cert via zmcertmgr (run as the zimbra user):"
    log "    stage cert/chain/key in a temporary directory the zimbra user can read"
    log "    su - zimbra -c '$zmcert verifycrt comm <key> <cert> <chain>'   (chain must contain the intermediate(s) AND the root CA)"
    log "    cp <key> -> $zssl/commercial.key ; su - zimbra -c '$zmcert deploycrt comm <cert> <chain>' ; su - zimbra -c 'zmcontrol restart'"
    add_report "$cert" zimbra dry-run "$fp" "$na" "planned"; return 0
  fi
  work="$(mktemp -d /var/tmp/jt-ipam-zimbra.XXXXXX)" || { add_report "$cert" zimbra failed "$fp" "$na" "no staging directory"; return 1; }
  if ! fetch_part "$cert" cert "$work/cert.crt" \
     || ! fetch_part "$cert" chain "$work/chain.crt" \
     || ! fetch_part "$cert" key "$work/key.pem"; then
    log "[$cert/zimbra] download failed"; rm -rf "$work"
    add_report "$cert" zimbra failed "$fp" "$na" "download failed"; return 1
  fi
  chgrp -R zimbra "$work" 2>/dev/null || true
  chmod 640 "$work"/* && chmod 750 "$work"
  # verifycrt comm <key> <leaf cert> <ca chain> — must run as the zimbra user.
  log "[$cert/zimbra] verifying with zmcertmgr (as zimbra)…"
  if ! run_q "su - zimbra -c '$zmcert verifycrt comm $work/key.pem $work/cert.crt $work/chain.crt'"; then
    log "[$cert/zimbra] zmcertmgr verifycrt failed — the chain must contain the intermediate(s) AND the root CA, and the key must match (re-run with --debug for zmcertmgr's message)"
    rm -rf "$work"; add_report "$cert" zimbra failed "$fp" "$na" "verifycrt failed"; return 1
  fi
  # Zimbra expects the private key staged at the commercial path before deploycrt. That directory belongs to
  # zimbra, so the zimbra user writes there; root only does it when the directory belongs to root.
  local key_ok=1
  if [ "$(stat -c %U "$zssl" 2>/dev/null)" = root ]; then
    install -m 600 -o zimbra -g zimbra "$work/key.pem" "$zssl/commercial.key" || key_ok=0
  else
    run_q "su - zimbra -c 'umask 077; mkdir -p $zssl && rm -f $zssl/commercial.key && cp $work/key.pem $zssl/commercial.key'" || key_ok=0
  fi
  if [ "$key_ok" = 0 ]; then
    log "[$cert/zimbra] could not write $zssl/commercial.key"
    rm -rf "$work"; add_report "$cert" zimbra failed "$fp" "$na" "could not write commercial.key"; return 1
  fi
  log "[$cert/zimbra] deploying with zmcertmgr deploycrt…"
  if ! run_q "su - zimbra -c '$zmcert deploycrt comm $work/cert.crt $work/chain.crt'"; then
    log "[$cert/zimbra] zmcertmgr deploycrt failed"
    rm -rf "$work"; add_report "$cert" zimbra failed "$fp" "$na" "deploycrt failed"; return 1
  fi
  rm -rf "$work"
  # zmcontrol restart is heavy but is the documented way to load a new cert; the
  # fingerprint guard means this only runs when the certificate actually changed.
  log "[$cert/zimbra] restarting Zimbra (zmcontrol restart — can take a few minutes)…"
  if ! run_q "su - zimbra -c 'zmcontrol restart'"; then
    log "[$cert/zimbra] deployed, but 'zmcontrol restart' failed — restart Zimbra manually to load the new cert"
    add_report "$cert" zimbra ok "$fp" "$na" "deployed (manual restart needed)"; return 0
  fi
  log "[$cert/zimbra] applied (${fp:0:12}…)"
  add_report "$cert" zimbra ok "$fp" "$na" "applied"; return 0
}

apply_deployment() {  # cert profile fp not_after  (+ D_* override vars)
  local cert="$1" profile="$2" fp="$3" na="$4"
  local base="$TLS_BASE"
  if ! profile_spec "$profile" "$cert" "$base"; then
    log "[$cert/$profile] unknown profile"; add_report "$cert" "$profile" failed "$fp" "$na" "unknown profile"; return 1
  fi
  # Special deployment handlers that don't fit the file-copy model.
  if [ "${PSPECIAL:-}" = zimbra ]; then deploy_zimbra "$cert" "$fp" "$na"; return $?; fi

  # config overrides: reload / test / <kind>_path
  [ -n "${D_reload:-}" ] && PRELOAD="$D_reload"
  [ -n "${D_test:-}" ] && PTEST="$D_test"
  local files="$PFILES" line kind path mode owner
  # override each kind's path (generic relies on these too); preserve the owner column
  local newfiles="" ov
  if [ -n "$files" ]; then
    while IFS='|' read -r kind path mode owner; do
      [ -z "$kind" ] && continue
      ov="D_${kind}_path"
      [ -n "${!ov:-}" ] && path="${!ov}"
      newfiles+="$kind|$path|$mode|$owner"$'\n'
    done <<< "$files"
  fi
  # generic / overrides: add kinds not in the profile defaults (no owner override)
  for kind in cert key chain fullchain combined pkcs12; do
    ov="D_${kind}_path"
    if [ -n "${!ov:-}" ] && ! printf '%s' "$newfiles" | grep -q "^$kind|"; then
      local m=644; { [ "$kind" = key ] || [ "$kind" = combined ] || [ "$kind" = pkcs12 ]; } && m=600
      newfiles+="$kind|${!ov}|$m|"$'\n'
    fi
  done
  files="$(printf '%s' "$newfiles")"

  if [ "$profile" = generic ] && [ -z "$files" ]; then
    log "[$cert/$profile] generic specifies no *_path"; add_report "$cert" "$profile" failed "$fp" "$na" "generic: no path specified"; return 1
  fi

  # verify target: DEPLOY_N_VERIFY, else the profile default; "off" disables it
  local vspec="${D_verify:-$PVERIFY}"
  case "$vspec" in off|none|false|no) vspec="" ;; esac

  # dry-run: just print the plan
  if [ "$DRY_RUN" = 1 ]; then
    log "[$cert/$profile] (dry-run) would write:"
    while IFS='|' read -r kind path mode owner; do [ -n "$kind" ] && log "    $kind -> $path ($mode${owner:+, $owner})"; done <<< "$files"
    [ -n "$PRELOAD" ] && log "    reload: $PRELOAD"
    [ -n "$vspec" ] && log "    verify: $vspec"
    add_report "$cert" "$profile" dry-run "$fp" "$na" "planned"
    return 0
  fi

  # What does the service present right now? (empty = unreachable → we will not roll back on verify)
  local pre_fp=""
  [ -n "$vspec" ] && pre_fp="$(served_fp "$vspec")"

  # Download + install (atomic swap + backup, restore on failure)
  # The backups live in this root-only directory, never next to the certificate: an output directory may belong to a
  # service account, which could put a link where a predictable backup name is about to be written.
  local tmpd; local -a written=() backed=()
  tmpd="$(mktemp -d)" || { add_report "$cert" "$profile" failed "$fp" "$na" "no temporary directory"; return 1; }
  rollback() {
    local p i=0
    for p in "${written[@]}"; do rm -f "$p"; done
    for p in "${backed[@]}"; do
      put_back "$tmpd/b$i" "$p" || log "[$cert/$profile] could not put back $p"
      i=$((i+1))
    done
    rm -rf "$tmpd"
  }
  while IFS='|' read -r kind path mode owner; do
    [ -z "$kind" ] && continue
    if ! fetch_part "$cert" "$kind" "$tmpd/f"; then
      log "[$cert/$profile] download $kind failed"; rollback
      add_report "$cert" "$profile" failed "$fp" "$na" "download $kind failed"; return 1
    fi
    mkdir -p "$(dirname "$path")"
    # A backup counts only when it is complete; a file is put back only when it has really been replaced.
    local had=0 bak="$tmpd/b${#backed[@]}"
    if [ -e "$path" ] || [ -L "$path" ]; then
      had=1; rm -f "$bak"
      # a link is kept as a link; cp -p reports a failure on Proxmox /etc/pve (owner and mode), the content is what counts
      if { [ ! -f "$path" ] && [ ! -L "$path" ]; } || { ! cp -pP "$path" "$bak" 2>/dev/null && ! cp "$path" "$bak"; }; then
        log "[$cert/$profile] cannot back up $path -> rollback"; rollback
        add_report "$cert" "$profile" failed "$fp" "$na" "cannot back up $path"; return 1
      fi
    fi
    dbg "write $kind -> $path (mode $mode${owner:+ owner $owner})"
    local why; why="$(put_file "$tmpd/f" "$path" "$mode" "$owner")"
    case $? in
      0) [ -n "$why" ] && log "[$cert/$profile] note: kept filesystem-managed $why for $path (not permitted — normal on Proxmox /etc/pve)" ;;
      *) log "[$cert/$profile] $why -> rollback"; rollback
         add_report "$cert" "$profile" failed "$fp" "$na" "$why"; return 1 ;;
    esac
    if [ "$had" = 1 ]; then backed+=("$path"); else written+=("$path"); fi
  done <<< "$files"

  # config-test
  if [ -n "$PTEST" ] && ! run_q "$PTEST"; then
    log "[$cert/$profile] config-test failed -> rollback"; rollback
    add_report "$cert" "$profile" failed "$fp" "$na" "config-test failed"; return 1
  fi
  # reload
  if [ -n "$PRELOAD" ] && ! run_q "$PRELOAD"; then
    log "[$cert/$profile] reload failed -> rollback"; rollback
    add_report "$cert" "$profile" failed "$fp" "$na" "reload failed"; return 1
  fi
  # verify: connect and check the service presents the new certificate
  local vmsg="applied"
  if [ -n "$vspec" ]; then
    local seen
    if seen="$(wait_fp "$vspec" "$fp" "${VERIFY_TRIES:-10}")"; then
      vmsg="applied, verified $vspec"
    elif [ -z "$pre_fp" ] && [ -z "$seen" ]; then
      # unreachable before and after: nothing to compare against — keep it, say so
      vmsg="applied (not verified: $vspec unreachable)"
    else
      log "[$cert/$profile] verify failed: $vspec presents ${seen:0:12}… not ${fp:0:12}… -> rollback"
      rollback
      local back="rolled back"
      if [ -n "$PRELOAD" ] && ! run_q "$PRELOAD"; then
        back="rolled back files, reload failed — check the service"
      elif [ -n "$pre_fp" ] && ! wait_fp "$vspec" "$pre_fp" "${VERIFY_TRIES:-10}" >/dev/null; then
        back="rolled back, but $vspec does not present the previous certificate — check the service"
      fi
      local shown="${seen:0:12}…"; [ -z "$seen" ] && shown="nothing"
      add_report "$cert" "$profile" failed "$fp" "$na" "verify failed: $vspec presents $shown; $back"
      return 1
    fi
  fi
  rm -rf "$tmpd"      # success: drop the backups
  log "[$cert/$profile] $vmsg (${fp:0:12}…)"
  add_report "$cert" "$profile" ok "$fp" "$na" "$vmsg"
  return 0
}

# ─────────────────── Self-update ───────────────────
# self_update <server_sha> [force]  — force=1 ignores AUTO_UPDATE=false (used by --upgrade).
# verify_sig <file> <base64-signature-file>  — 0 = signed by AGENT_SIGNING_PUBKEY, 1 = bad, 2 = cannot check
verify_sig() {
  command -v openssl >/dev/null 2>&1 || return 2
  command -v base64 >/dev/null 2>&1 || return 2
  local pub sig rc
  pub="$(mktemp)"; sig="$(mktemp)"
  printf '%s\n' "$AGENT_SIGNING_PUBKEY" > "$pub"
  if ! base64 -d < "$2" > "$sig" 2>/dev/null; then rm -f "$pub" "$sig"; return 1; fi
  openssl dgst -sha256 -verify "$pub" -signature "$sig" "$1" >/dev/null 2>&1; rc=$?
  rm -f "$pub" "$sig"
  [ "$rc" = 0 ] && return 0
  return 1
}

not_older() {  # <version> -> true when it is at least AGENT_VERSION
  [ -n "$1" ] && [ "$(printf '%s\n%s\n' "$AGENT_VERSION" "$1" | sort -V | head -n1)" = "$AGENT_VERSION" ]
}

self_update() {
  local server_sha="$1" force="${2:-0}"
  [ "$force" != 1 ] && [ "$AUTO_UPDATE" = "false" ] && return 0
  [ -z "$server_sha" ] && return 0
  command -v sha256sum >/dev/null 2>&1 || return 0
  local self_sha; self_sha="$(sha256sum "$SELF" | cut -d' ' -f1)"
  [ "$server_sha" = "$self_sha" ] && return 0
  log "[update] server has a newer agent, downloading update…"
  local tmp="$SELF.new"
  if "${CURL[@]}" -o "$tmp" "$API/agent.sh" 2>/dev/null; then
    local new_sha; new_sha="$(sha256sum "$tmp" | cut -d' ' -f1)"
    if [ "$new_sha" != "$server_sha" ]; then
      log "[update] downloaded sha mismatch, skipping this round"; rm -f "$tmp"; return 0
    fi
    # Only a copy signed with the jt-ipam signing key replaces this script (it runs as root).
    if ! "${CURL[@]}" -o "$tmp.sig" "$API/agent.sh.sig" 2>/dev/null; then
      log "[update] could not download the signature, skipping this round"; rm -f "$tmp" "$tmp.sig"; return 0
    fi
    verify_sig "$tmp" "$tmp.sig"
    case $? in
      0) ;;
      2) log "[update] openssl is not installed, so the update signature cannot be checked; skipping (install openssl, or update with the installer)"
         rm -f "$tmp" "$tmp.sig"; return 0 ;;
      *) log "[update] SIGNATURE CHECK FAILED - the downloaded agent is not signed by jt-ipam; not installing it"
         rm -f "$tmp" "$tmp.sig"; return 0 ;;
    esac
    rm -f "$tmp.sig"
    # Signed builds stay signed for ever: an older one is refused, so a server cannot undo an update.
    if ! not_older "$(sed -n 's/^AGENT_VERSION=\([0-9.]*\)$/\1/p' "$tmp" | head -n1)"; then
      log "[update] the server's agent is older than this one ($AGENT_VERSION); keeping the current agent"
      rm -f "$tmp"; return 0
    fi
    chmod 0755 "$tmp"; mv -f "$tmp" "$SELF"
    log "[update] updated (signature verified), re-executing new version"
    exec "$SELF" "${ARGS[@]}"
  fi
}

# trust_get <out-file> <curl TLS options...>  — jt-ipam's signed trust data; never sends the agent key
trust_get() {
  local out="$1"; shift
  curl -fsS --max-time 20 "$@" -o "$out" "$SERVER/api/v1/agent-trust" 2>/dev/null
}
tfield() {  # name file
  local line
  while IFS= read -r line; do
    [ "${line%%=*}" = "$1" ] && { printf '%s' "${line#*=}"; return 0; }
  done < "$2"
  return 1
}
# trust_sig_ok <file> <identity SPKI base64>  — 0 = signed by that identity, 1 = bad, 2 = cannot check
trust_sig_ok() {
  command -v openssl >/dev/null 2>&1 || return 2
  local pub body sig rc
  pub="$(mktemp)"; body="$(mktemp)"; sig="$(mktemp)"
  printf -- '-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n' "$(printf '%s' "$2" | fold -w 64)" > "$pub"
  sed '/^sig=/,$d' "$1" > "$body"
  if ! tfield sig "$1" | base64 -d > "$sig" 2>/dev/null; then rm -f "$pub" "$body" "$sig"; return 1; fi
  openssl dgst -sha256 -verify "$pub" -signature "$sig" "$body" >/dev/null 2>&1; rc=$?
  rm -f "$pub" "$body" "$sig"
  [ "$rc" = 0 ]
}
save_trust() {  # mode pin identity
  local tmp="$TRUST_FILE.new"
  mkdir -p "$STATE_DIR"
  ( umask 077; printf 'TRUST_MODE=%s\nTRUST_PIN=%s\nTRUST_IDENTITY=%s\n' "$1" "$2" "$3" > "$tmp" ) \
    && mv -f "$tmp" "$TRUST_FILE" || return 1
  load_trust; build_curl
}
ca_opts() { [ -n "${CA_CERT:-}" ] && printf '%s\n' --cacert "$CA_CERT"; return 0; }

# Learn jt-ipam's identity once; an agent that does not verify the server also switches to verifying it.
trust_maintain() {
  case "$SERVER" in https://*) ;; *) return 0 ;; esac
  [ "$AUTO_PIN" = false ] && return 0
  [ -n "$TRUST_IDENTITY" ] && return 0
  if ! command -v openssl >/dev/null 2>&1; then
    [ "$TLS_MODE" = insecure ] && log "[trust] openssl is not installed, so this agent cannot switch to verifying jt-ipam by itself (install openssl)"
    return 0
  fi
  local tmp ident pin ok=0
  local -a ca; mapfile -t ca < <(ca_opts)
  tmp="$(mktemp)"
  case "$TLS_MODE" in
    insecure) trust_get "$tmp" -k && ok=1 ;;
    pinned) trust_get "$tmp" -k --pinnedpubkey "$PINNED_PUBKEY" && ok=1 ;;
    *) trust_get "$tmp" "${ca[@]}" && ok=1 ;;
  esac
  if [ "$ok" = 1 ] && [ "$(tfield jt-ipam-agent-trust "$tmp")" = 1 ]; then
    ident="$(tfield identity_spki "$tmp")"; pin="$(tfield spki_pin "$tmp")"
    if valid_b64 "$ident" && valid_pin "$pin" && trust_sig_ok "$tmp" "$ident"; then
      case "$TLS_MODE" in
        pinned) [ "$pin" = "$PINNED_PUBKEY" ] && save_trust pinned "$pin" "$ident" ;;
        ca) save_trust ca "" "$ident" ;;
        insecure)
          if [ "$(tfield auto_pin "$tmp")" != 1 ]; then
            dbg "[trust] switching automatically is turned off on jt-ipam"
          elif trust_get /dev/null "${ca[@]}"; then
            save_trust ca "" "$ident" && log "[trust] now verifying jt-ipam's certificate (certificate authorities)"
          elif trust_get /dev/null -k --pinnedpubkey "$pin"; then
            save_trust pinned "$pin" "$ident" && log "[trust] now only talking to the jt-ipam server with public key $pin"
          else
            dbg "[trust] could not connect with jt-ipam's certificate (a proxy in between?); not switching"
          fi ;;
      esac
    fi
  fi
  rm -f "$tmp"
  return 0
}

# A verified connection failed on the certificate: follow a certificate change signed by this jt-ipam.
# 0 = switched to the new public key (retry), 1 = nothing changed.
trust_recover() {
  [ -n "$TRUST_IDENTITY" ] || return 1
  [ "$TLS_MODE" = insecure ] && return 1
  local tmp pin na rc=1
  tmp="$(mktemp)"
  if trust_get "$tmp" -k && [ "$(tfield identity_spki "$tmp")" = "$TRUST_IDENTITY" ]; then
    pin="$(tfield spki_pin "$tmp")"; na="$(tfield not_after "$tmp")"
    if ! trust_sig_ok "$tmp" "$TRUST_IDENTITY"; then
      log "[trust] the server's certificate changed but the change is not signed by this jt-ipam; not following it"
    elif valid_pin "$pin" && [ "$pin" != "$PINNED_PUBKEY" ] && [[ "$na" =~ ^[0-9]+$ ]] && [ "$na" -gt "$(date +%s)" ] \
         && trust_get /dev/null -k --pinnedpubkey "$pin"; then
      save_trust pinned "$pin" "$TRUST_IDENTITY" && rc=0
      log "[trust] jt-ipam changed its certificate; following it (signed by this jt-ipam): $pin"
    fi
  fi
  rm -f "$tmp"
  return $rc
}

# ─────────────────── Main flow ───────────────────
mkdir -p "$STATE_DIR"; touch "$STATE_FILE"
[ "$DRY_RUN" = 1 ] || trust_maintain
CHECK="$(mktemp)"
"${CURL[@]}" -o "$CHECK" "$API/check?format=text" 2>/dev/null; rc=$?
# 51 / 60: certificate not accepted, 90: public key does not match the pin
case "$rc" in 51|60|90) [ "$DRY_RUN" != 1 ] && trust_recover && {
  "${CURL[@]}" -o "$CHECK" "$API/check?format=text" 2>/dev/null; rc=$?; } ;; esac
if [ "$rc" != 0 ]; then
  log "check failed (cannot reach $SERVER)"; rm -f "$CHECK"; exit 1
fi
SERVER_SHA="$(awk -F= '/^agent_sha=/{print $2}' "$CHECK")"
self_update "$SERVER_SHA" "$UPGRADE_ONLY"   # --upgrade forces even when AUTO_UPDATE=false
if [ "$UPGRADE_ONLY" = 1 ]; then
  # If an update was available, self_update already re-exec'd; reaching here means latest.
  log "[upgrade] agent is already at the latest version (v$AGENT_VERSION)"
  rm -f "$CHECK"; exit 0
fi

# State is keyed by cert + profile + target. The target is what makes two deployments of the
# same certificate under the same profile different from each other -- in manual mode, the
# output paths. Without it, a second DEPLOY block writing the same cert somewhere else is
# skipped as "already up to date" forever: silently never renewed, while reporting ok.
# Lines written by an older agent have 3 fields and no target; only trust those when this
# deployment has no target either.
state_fp() {  # cert profile target
  awk -F'\t' -v c="$1" -v p="$2" -v t="$3" '
    NF>=4 && $1==c && $2==p && $3==t { print $4; exit }
    NF==3 && $1==c && $2==p && t==""  { print $3; exit }' "$STATE_FILE"
}
set_state() {  # cert profile target fp
  local tmp; tmp="$(mktemp)"
  awk -F'\t' -v c="$1" -v p="$2" -v t="$3" '
    !(NF>=4 && $1==c && $2==p && $3==t) && !(NF==3 && $1==c && $2==p)' "$STATE_FILE" > "$tmp"
  printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$tmp"; mv -f "$tmp" "$STATE_FILE"
}
# Built-in profiles write to paths fixed by the profile, so only manual overrides distinguish.
deploy_target() {  # -> the D_* paths that make this deployment distinct
  printf '%s|%s|%s|%s|%s' "${D_cert_path:-}" "${D_chain_path:-}" "${D_fullchain_path:-}" \
    "${D_key_path:-}" "${D_combined_path:-}"
}

# Read one config field for deployment N, e.g. _f 1 FULLCHAIN -> value of DEPLOY_1_FULLCHAIN
_f() { local v="DEPLOY_${1}_${2}"; printf '%s' "${!v:-}"; }

FAILED=0; n=1
while :; do
  cert="$(_f "$n" CERT)"
  [ -z "$cert" ] && break
  profile="$(_f "$n" PROFILE)"; profile="${profile:-generic}"
  # Map the one-per-line path / reload / test fields to the D_* overrides used by apply_deployment.
  unset "${!D_@}" 2>/dev/null || true
  [ -n "$(_f "$n" FULLCHAIN)" ] && D_fullchain_path="$(_f "$n" FULLCHAIN)"
  [ -n "$(_f "$n" KEY)" ]       && D_key_path="$(_f "$n" KEY)"
  [ -n "$(_f "$n" CHAIN)" ]     && D_chain_path="$(_f "$n" CHAIN)"
  [ -n "$(_f "$n" CRT)" ]       && D_cert_path="$(_f "$n" CRT)"
  [ -n "$(_f "$n" COMBINED)" ]  && D_combined_path="$(_f "$n" COMBINED)"
  [ -n "$(_f "$n" RELOAD)" ]    && D_reload="$(_f "$n" RELOAD)"
  [ -n "$(_f "$n" TEST)" ]      && D_test="$(_f "$n" TEST)"
  [ -n "$(_f "$n" VERIFY)" ]    && D_verify="$(_f "$n" VERIFY)"
  target="$(deploy_target)"
  n=$((n+1))
  # look up this cert's current fingerprint from the check output
  fp="$(awk -F'\t' -v c="$cert" '$1==c{print $2}' "$CHECK")"
  na="$(awk -F'\t' -v c="$cert" '$1==c{print $3}' "$CHECK")"
  if [ -z "$fp" ]; then
    log "[$cert/$profile] cert not found on server or not in scope, skipping"
    add_report "$cert" "$profile" skipped "" "" "not in scope / no current version"; continue
  fi
  if [ "$DRY_RUN" != 1 ] && [ "$FORCE" != 1 ] && [ "$(state_fp "$cert" "$profile" "$target")" = "$fp" ]; then
    # Already applied locally — skip the file write/reload, but STILL report the
    # current state so the server reflects this deployment (e.g. after re-keying an
    # agent, whose local state matches but the new agent row has never reported).
    # --force overrides this and re-writes anyway.
    log "[$cert/$profile] already up to date (${fp:0:12}…), skipping write"
    add_report "$cert" "$profile" ok "$fp" "$na" "already up to date"; continue
  fi
  if apply_deployment "$cert" "$profile" "$fp" "$na"; then
    [ "$DRY_RUN" != 1 ] && set_state "$cert" "$profile" "$target" "$fp"
  else
    FAILED=1
  fi
done
rm -f "$CHECK"

# report (TSV; does not affect deployment result)
if [ "${#REPORT_LINES[@]}" -gt 0 ]; then
  printf '%s\n' "${REPORT_LINES[@]}" | \
    "${CURL[@]}" -X POST -H "Content-Type: text/plain" --data-binary @- "$API/report" >/dev/null 2>&1 \
    || log "report failed (does not affect deployment)"
fi
exit "$FAILED"
