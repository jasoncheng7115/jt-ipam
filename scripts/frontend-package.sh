# shellcheck shell=bash
# The packages the web UI is built from, and the prebuilt web UI for hosts that cannot get them.
#
# Sourced by scripts/jt-ipam.sh (needs log, warn, die, REPO_ROOT, node on PATH, scripts/tree-ownership.sh: packages are
# installed and the web UI is built by the build account, in a copy of frontend/). Run directly by the release
# workflow:   bash scripts/frontend-package.sh pack <version> <output directory>
#
# Many sites only allow what they know they need, and registry.npmjs.org is often not on that list
# (2026-12-31, a customer upgrade: 388 of 392 packages were already on the host, the four new ones could not be
# downloaded, and pnpm answered with three screens of retries and stack traces -- after the backend had been
# stopped, so the site stayed down). Therefore:
#   1. the packages are fetched BEFORE the upgrade touches the database or stops anything;
#   2. packages already on this host are used without any network;
#   3. when the registry cannot be reached, the prebuilt web UI of this release is taken from GitHub, where the
#      source itself came from (same trust as the git pull: HTTPS to the same repository);
#   4. when that fails too, a short message says what is blocked and what can be done.
FRONTEND_RELEASE_BASE="${JT_IPAM_RELEASE_BASE:-https://github.com/jasoncheng7115/jt-ipam/releases/download}"
FRONTEND_READY=""          # "" | packages | prebuilt : what prepare_frontend settled on
FRONTEND_PREBUILT=""       # verified, unpacked prebuilt web UI (a temporary directory)
FRONTEND_WHY=""            # one line: why the registry could not be used
PNPM_BIN=""

# What a prebuilt web UI must have been built from: every tracked file below frontend/ except the tests.
# Empty when the tree is not a git checkout.
frontend_source_id() {
    local root="$1" list
    list="$(git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.quotePath=true -C "$root" ls-tree -r HEAD -- frontend 2>/dev/null \
        | grep -vE $'\t"?frontend/(e2e/|src/(.*/)?__tests__/)' || true)"
    [[ -n "$list" ]] || return 0
    sha256sum <<<"$list" | cut -d' ' -f1
}

frontend_version() { grep -m1 '"version"' "$1/frontend/package.json" | sed -E 's/.*"version"\s*:\s*"([^"]+)".*/\1/'; }

# Can npm reach its registry? Uses npm itself, so a mirror or a proxy set in .npmrc counts too. An empty cache,
# because npm answers from an old one when the network fails. On failure FRONTEND_WHY says why, in plain words.
npm_registry_reachable() {
    local tmp out rc=0 reg
    reg="$(npm config get registry 2>/dev/null || true)"; reg="${reg:-https://registry.npmjs.org/}"
    tmp="$(mktemp -d)"
    out="$(timeout 45 npm view pnpm@9 version --cache "$tmp" --fetch-retries=1 --fetch-retry-mintimeout=2000 \
        --fetch-timeout=15000 2>&1)" || rc=$?
    rm -rf "$tmp"
    (( rc == 0 )) && return 0
    local why
    case "$out" in
        *ENOTFOUND*|*EAI_AGAIN*)              why="its name cannot be resolved (DNS)" ;;
        *ECONNREFUSED*)                       why="the connection was refused" ;;
        *CERT*|*certificate*|*SSL*)           why="its certificate is not trusted here (a proxy that inspects HTTPS?)" ;;
        *E403*|*"403 Forbidden"*)             why="access is denied (403)" ;;
        *E407*|*"407 "*)                      why="the proxy asks for a user name and password (407)" ;;
        *ETIMEDOUT*|*ECONNRESET*|*EHOSTUNREACH*|*ENETUNREACH*|*ESOCKETTIMEDOUT*|"") why="no answer (blocked or no route)" ;;
        *)                                    why="$(grep -m1 -iE 'err(or|!)' <<<"$out" | cut -c1-160)" ;;
    esac
    FRONTEND_WHY="${reg} cannot be reached: ${why}"
    return 1
}

# pnpm in PNPM_BIN. $1 = 1 when the registry answers. Without it an earlier install is used again.
frontend_pnpm() {
    local online="$1" plog cjs
    # drop stale corepack pnpm shims (they may hardcode an old node path → v12 errors)
    rm -f /usr/bin/pnpm /usr/local/bin/pnpm 2>/dev/null || true
    # Install pnpm and VERIFY it runs. This used to be `>/dev/null 2>&1 || true` followed by a
    # fallback to the literal path /usr/local/bin/pnpm — when the install failed (a customer hit
    # this on Debian 12) the build died with "no such file or directory" and the actual npm error
    # had been thrown away. Keep the error, and try the other ways of getting pnpm before giving up.
    plog="$(mktemp)"
    if [[ "$online" == 1 ]]; then
        npm install -g --prefix /usr/local pnpm@9 >"$plog" 2>&1 \
            || npm install -g pnpm@9 >>"$plog" 2>&1 \
            || { command -v corepack >/dev/null 2>&1 && corepack enable pnpm >>"$plog" 2>&1; } \
            || true
    fi
    hash -r 2>/dev/null || true
    PNPM_BIN="$(command -v pnpm || true)"
    if [[ -z "$PNPM_BIN" ]]; then
        for cjs in /usr/local/lib/node_modules/pnpm/bin/pnpm.cjs /usr/lib/node_modules/pnpm/bin/pnpm.cjs; do
            [[ -f "$cjs" ]] || continue
            ln -sf "$cjs" /usr/local/bin/pnpm && PNPM_BIN=/usr/local/bin/pnpm && break
        done
    fi
    if [[ -z "$PNPM_BIN" ]] || ! "$PNPM_BIN" --version >/dev/null 2>&1; then
        if [[ "$online" == 1 ]]; then
            warn "Could not install pnpm; last output was:"
            sed 's/^/    /' "$plog" >&2 || true
        fi
        rm -f "$plog"; PNPM_BIN=""
        return 1
    fi
    rm -f "$plog"
}

# Unpack a prebuilt web UI and check that it was built from exactly this source. Sets FRONTEND_PREBUILT.
unpack_frontend() {
    local file="$1" root="$2" tmp ver src want
    tmp="$(mktemp -d)"
    # -m: files get today's time; the clean-up of old assets goes by age
    if ! tar -xzmf "$file" --no-same-owner --no-same-permissions -C "$tmp" 2>/dev/null \
        || [[ ! -s "$tmp/dist/index.html" || ! -s "$tmp/SOURCE" ]]; then
        rm -rf "$tmp"; FRONTEND_WHY="$(basename "$file") is not a jt-ipam web UI package, or is damaged"
        return 1
    fi
    ver="$(sed -n 's/^version=//p' "$tmp/SOURCE")"; src="$(sed -n 's/^source=//p' "$tmp/SOURCE")"
    want="$(frontend_source_id "$root")"
    if [[ "$ver" != "$(frontend_version "$root")" ]] || { [[ -n "$want" ]] && [[ "$src" != "$want" ]]; }; then
        rm -rf "$tmp"
        FRONTEND_WHY="$(basename "$file") (${ver:-?}) was built from a different source than the one on this host ($(frontend_version "$root"))"
        return 1
    fi
    FRONTEND_PREBUILT="$tmp"
}

fetch_frontend() {   # download the prebuilt web UI of this version from the GitHub release
    local root="$1" ver tmp name rc=0
    ver="$(frontend_version "$root")"; name="jt-ipam-frontend-${ver}.tar.gz"
    tmp="$(mktemp -d)"
    if ! curl -fsSL --retry 2 --connect-timeout 15 --max-time 600 -o "$tmp/$name" "$FRONTEND_RELEASE_BASE/v${ver}/$name" 2>/dev/null \
        || ! curl -fsSL --retry 2 --connect-timeout 15 --max-time 60 -o "$tmp/$name.sha256" "$FRONTEND_RELEASE_BASE/v${ver}/$name.sha256" 2>/dev/null; then
        FRONTEND_WHY="${FRONTEND_RELEASE_BASE}/v${ver}/${name} could not be downloaded"; rc=1
    elif ! ( cd "$tmp" && sha256sum -c --status "$name.sha256" ); then
        FRONTEND_WHY="${name}: the checksum does not match"; rc=1
    else
        unpack_frontend "$tmp/$name" "$root" || rc=1
    fi
    rm -rf "$tmp"
    return "$rc"
}

# Everything the web UI needs, settled in one place. Returns 1 (with the explanation printed) when there is no way.
# $1 = repository root, $2 = install | upgrade, $3 = prebuilt package given by hand (optional)
prepare_frontend() {
    local root="$1" mode="${2:-install}" given="${3:-}" npm_why gh_why plog online=1
    [[ -n "$FRONTEND_READY" ]] && return 0
    if [[ -n "$given" ]]; then
        if unpack_frontend "$given" "$root"; then
            FRONTEND_READY=prebuilt; log "Using the prebuilt web UI from $given"; return 0
        fi
        warn "$FRONTEND_WHY"
        return 1
    fi
    ensure_node "$mode"
    ensure_build_user
    ensure_build_node
    log "Checking the packages of the web UI…"
    npm_registry_reachable || online=0
    npm_why="$FRONTEND_WHY"
    plog="$(mktemp)"
    # CI=true: when node_modules was laid out by another pnpm version/config, pnpm asks
    # "The modules directory will be removed and reinstalled. Proceed?" and, with no terminal
    # (upgrade over SSH, cron, systemd), takes no answer as "no" and installs nothing; the build
    # then fails on the new dependency (2026-10-05, tweetnacl on the production host).
    if frontend_pnpm "$online"; then
        log "Using pnpm $("$PNPM_BIN" --version) (node $(node -v))"
        open_frontend_work "$root"
        if [[ "$online" == 0 ]]; then
            # everything may already be here from the last upgrade
            take_over_package_store
            if in_frontend_work env CI=true "$PNPM_BIN" install --frozen-lockfile --offline >"$plog" 2>&1; then
                rm -f "$plog"; FRONTEND_READY=packages
                log "The npm registry cannot be reached, but every package is already on this host."
                return 0
            fi
        elif in_frontend_work env CI=true "$PNPM_BIN" install --frozen-lockfile 2>&1 | tee "$plog"; then
            rm -f "$plog"; FRONTEND_READY=packages
            return 0
        elif grep -q 'LOCKFILE' "$plog" \
            && in_frontend_work env CI=true "$PNPM_BIN" install; then
            rm -f "$plog"; FRONTEND_READY=packages
            return 0
        else
            npm_why="some packages could not be downloaded from the npm registry (see above)"
        fi
    fi
    rm -f "$plog"
    close_frontend_work
    [[ -n "$npm_why" ]] || npm_why="pnpm could not be installed (see above)"
    log "${npm_why}. Trying the prebuilt web UI on GitHub instead…"
    if fetch_frontend "$root"; then
        FRONTEND_READY=prebuilt; log "Using the prebuilt web UI of version $(frontend_version "$root")."
        return 0
    fi
    gh_why="$FRONTEND_WHY"
    frontend_blocked_message "$mode" "$(frontend_version "$root")" "$npm_why" "$gh_why"
    return 1
}

frontend_blocked_message() {
    local mode="$1" ver="$2" npm_why="$3" gh_why="$4" me="scripts/jt-ipam.sh"
    local name="jt-ipam-frontend-${ver}.tar.gz"
    HELP_ANCHOR="#qa-npm-blocked"
    {
        echo
        warn "The web UI of version ${ver} cannot be built: this host cannot download what it needs."
        echo "    npm packages:    ${npm_why}"
        echo "    prebuilt web UI: ${gh_why}"
        echo
        echo "  This is a network restriction (firewall, proxy or an outage), not a fault in jt-ipam. Any one of these solves it:"
        echo
        echo "    1) Allow HTTPS (port 443) from this host to  registry.npmjs.org"
        echo "       or to  github.com  and  release-assets.githubusercontent.com , then run the same command again."
        echo
        echo "    2) If this network uses a proxy:"
        echo "         sudo HTTPS_PROXY=http://<proxy>:<port> bash ${me} ${mode} …"
        echo
        echo "    3) Without opening anything: on another computer, download"
        echo "         ${FRONTEND_RELEASE_BASE}/v${ver}/${name}"
        echo "       copy it to this host, then run:"
        echo "         sudo bash ${me} ${mode} --frontend-tarball /path/to/${name}"
        echo
    } >&2
}

# Put a prebuilt web UI in place the way a build does: files of the previous version stay for a week, so pages that
# are already open can still load their parts; index.html goes last, so it never points at files that are not there.
place_frontend() {
    local fdir="$1"
    mkdir -p "$fdir/dist/assets"
    ( cd "$FRONTEND_PREBUILT/dist" && find . -mindepth 1 -maxdepth 1 ! -name index.html ! -name version.json -exec cp -a {} "$fdir/dist/" \; )
    cp -a "$FRONTEND_PREBUILT/dist/index.html" "$fdir/dist/index.html"
    [[ -f "$FRONTEND_PREBUILT/dist/version.json" ]] && cp -a "$FRONTEND_PREBUILT/dist/version.json" "$fdir/dist/version.json"
    find "$fdir/dist/assets" -type f -mtime +7 -delete 2>/dev/null || true
    rm -rf "$FRONTEND_PREBUILT"; FRONTEND_PREBUILT=""
}

# Release workflow: pack frontend/dist (already built from HEAD) with the version and the source it was built from.
pack_frontend() {
    local root="$1" ver="$2" out="$3" tmp name="jt-ipam-frontend-$2.tar.gz"
    [[ "$(frontend_version "$root")" == "$ver" ]] || { echo "version $ver does not match frontend/package.json" >&2; return 1; }
    [[ -s "$root/frontend/dist/index.html" ]] || { echo "frontend/dist is not built" >&2; return 1; }
    tmp="$(mktemp -d)"
    cp -a "$root/frontend/dist" "$tmp/dist"
    printf 'version=%s\nsource=%s\ncommit=%s\n' "$ver" "$(frontend_source_id "$root")" "$(git -C "$root" rev-parse HEAD 2>/dev/null || echo unknown)" > "$tmp/SOURCE"
    tar -czf "$out/$name" --owner=0 --group=0 --mode=u=rwX,go=rX -C "$tmp" SOURCE dist
    ( cd "$out" && sha256sum "$name" > "$name.sha256" )
    rm -rf "$tmp"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    set -euo pipefail
    [[ "${1:-}" == pack && $# -eq 3 ]] || { echo "usage: $0 pack <version> <output directory>" >&2; exit 2; }
    pack_frontend "$(cd "$(dirname "$0")/.." && pwd)" "$2" "$(cd "$3" && pwd)"
fi
