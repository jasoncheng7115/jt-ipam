# shellcheck shell=bash
# Who owns the program directory, and which account may do what with it.
#
# Sourced by scripts/jt-ipam.sh (needs log, warn, die, service_user). Three accounts:
#   root           owns everything below the program directory (source, .git, scripts, Python environment, web UI).
#                  `sudo scripts/jt-ipam.sh upgrade` runs from there, so nobody else may write there.
#   the service    (jtipam) reads it and runs the backend, the timers, the migrations. Writes only to /var/lib/jt-ipam
#                  and /var/log/jt-ipam.
#   jtipam-build   downloads and builds: pip packages and the web UI. Those run code from the internet, so this account
#                  owns nothing but its work area /var/lib/jt-ipam-build; root puts the finished result in place.
# Until 1.0.46 the program directory belonged to the service account while root ran scripts from it. The upgrade
# converts such sites by itself (take_ownership).
BUILD_USER=jtipam-build
BUILD_BASE="${JT_IPAM_BUILD_BASE:-/var/lib/jt-ipam-build}"
FRONTEND_WORK=""           # copy of frontend/ that the build account works in

# git in the program directory, as root. No hooks and no helper programs: nothing in there starts by itself.
repo_git() {  # <root> <arguments…>
    git -c core.hooksPath=/dev/null -c core.fsmonitor=false -C "$1" "${@:2}"
}

# Run something as another account: a clean environment (proxy, certificate, npm and pip settings are kept), no way to
# gain rights, and a session of its own, so it cannot type into the administrator's terminal. Ctrl-C still ends it.
run_as() {  # <user> <command…>
    local user="$1" home pid rc=0; shift
    if [[ $EUID -ne 0 ]]; then "$@"; return; fi
    home="$(getent passwd "$user" | cut -d: -f6)"
    (
        local v
        if [[ -t 0 ]]; then exec </dev/null; fi
        for v in $(compgen -e); do
            case "$v" in
                [hH][tT][tT][pP]*_[pP][rR][oO][xX][yY]|[nN][oO]_[pP][rR][oO][xX][yY]|LANG|LC_ALL|TERM|CI) ;;
                NODE_EXTRA_CA_CERTS|NODE_OPTIONS|SSL_CERT_FILE|SSL_CERT_DIR|REQUESTS_CA_BUNDLE|PIP_*|npm_config_*|NPM_CONFIG_*) ;;
                *) unset "$v" 2>/dev/null || true ;;
            esac
        done
        export HOME="${home:-/}" USER="$user" LOGNAME="$user" SHELL=/bin/sh
        export PATH="$BUILD_BASE/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
        exec setsid setpriv --reuid="$user" --regid="$(id -g "$user")" --init-groups --no-new-privs -- "$@"
    ) <&0 &
    pid=$!
    trap 'kill -TERM -- "-$pid" 2>/dev/null; trap - INT TERM; kill -INT $$' INT TERM
    wait "$pid" || rc=$?
    trap - INT TERM
    return "$rc"
}

# ── the build account ──

# Settings of sites that use a mirror or a proxy. They used to be read from the service account's home; what matters for
# downloading is taken over once. Nothing else is: some npm and pip options name programs to run.
npm_download_settings() {
    grep -iE '^[[:space:]]*(registry|@[^=[:space:]]+:registry|//[^=[:space:]]+:(_authToken|_auth|username|_password|email|certfile|keyfile)|(https?-)?proxy|no-?proxy|cafile|ca(\[\])?|strict-ssl|fetch-[a-z-]+|network-[a-z-]+)[[:space:]]*=' || true
}
pip_download_settings() {
    awk '/^[[:space:]]*\[/ { print; keep = 0; next }
         /^[^[:space:]#;]/  { keep = (tolower($0) ~ /^(index-url|extra-index-url|trusted-host|proxy|cert|client-cert|timeout|retries|find-links|no-index)[[:space:]]*[=:]/) }
         keep'
}

# A file of another account, read with that account's own rights.
file_of() {  # <user> <path relative to the home>
    local home; home="$(getent passwd "$1" | cut -d: -f6)"
    run_as "$1" cat "${home:?}/$2" 2>/dev/null || true
}

ensure_build_user() {
    [[ $EUID -eq 0 ]] || return 0
    local group svc text f
    if ! id -u "$BUILD_USER" >/dev/null 2>&1; then
        log "Creating system user $BUILD_USER (downloads and builds; owns nothing else)…"
        useradd --system --user-group --home-dir "$BUILD_BASE/home" --shell /usr/sbin/nologin "$BUILD_USER" \
            || die "The system user $BUILD_USER could not be created (see above). Create it by hand, then run this again:
  useradd --system --user-group --home-dir $BUILD_BASE/home --shell /usr/sbin/nologin $BUILD_USER"
    fi
    group="$(id -gn "$BUILD_USER")"
    install -d -m 0755 -o root -g root "$BUILD_BASE"
    install -d -m 0755 -o "$BUILD_USER" -g "$group" "$BUILD_BASE/home"
    install -d -m 0750 -o root -g "$group" "$BUILD_BASE/etc"
    if [[ ! -e "$BUILD_BASE/etc/npmrc.site" ]]; then
        svc="$(service_user jtipam)"
        ( umask 077; file_of "$svc" .npmrc | npm_download_settings > "$BUILD_BASE/etc/npmrc.site"
          for f in .config/pip/pip.conf .pip/pip.conf; do
              text="$(file_of "$svc" "$f" | pip_download_settings)"
              if [[ -n "$text" ]]; then printf '%s\n' "$text" > "$BUILD_BASE/etc/pip.site"; break; fi
          done )
    fi
    # root's own settings first, those of the site after them (the later line wins)
    ( umask 077; cat "${HOME:-/root}/.npmrc" "$BUILD_BASE/etc/npmrc.site" 2>/dev/null > "$BUILD_BASE/etc/npmrc" || true
      cat "$BUILD_BASE/etc/pip.site" 2>/dev/null > "$BUILD_BASE/etc/pip.conf" \
          || cat "${HOME:-/root}/.config/pip/pip.conf" 2>/dev/null > "$BUILD_BASE/etc/pip.conf" || true )
    chgrp "$group" "$BUILD_BASE/etc/npmrc" "$BUILD_BASE/etc/pip.conf"
    chmod 0640 "$BUILD_BASE/etc/npmrc" "$BUILD_BASE/etc/pip.conf"
    export NPM_CONFIG_USERCONFIG="$BUILD_BASE/etc/npmrc"
    [[ -n "${PIP_CONFIG_FILE:-}" || ! -s "$BUILD_BASE/etc/pip.conf" ]] || export PIP_CONFIG_FILE="$BUILD_BASE/etc/pip.conf"
}

# Node.js may come from the home of the person who runs sudo (nvm), where no other account can look: then the build
# account gets a copy of the program.
ensure_build_node() {
    [[ $EUID -eq 0 ]] || return 0
    local want node; want="$(node -v)"; node="$(readlink -f "$(command -v node)")"
    rm -f "$BUILD_BASE/bin/node"
    [[ "$(cd / && run_as "$BUILD_USER" node -v 2>/dev/null || true)" == "$want" ]] && return 0
    install -d -m 0755 -o root -g root "$BUILD_BASE/bin"
    install -m 0755 -o root -g root "$node" "$BUILD_BASE/bin/node"
}

# Nothing of the build account keeps running once its work is done.
end_build_processes() {
    [[ $EUID -eq 0 ]] || return 0
    # pkill reports "nothing found" as a failure, which must not end the script (set -e)
    if command -v pkill >/dev/null 2>&1; then pkill -KILL -u "$BUILD_USER" 2>/dev/null || true; fi
}

# ── the program directory ──

# Downloads for the git of root: a proxy or a mirror that was set for the former owner.
take_over_git_settings() {  # <root> <former owner>
    local root="$1" owner="$2" entry key value
    while IFS= read -r -d '' entry; do
        key="${entry%%$'\n'*}"; value="${entry#*$'\n'}"
        case "$key" in
            http.*proxy|https.*proxy|http.*sslcainfo|http.*sslcapath|http.*sslverify|http.*extraheader|url.*insteadof) ;;
            *) continue ;;
        esac
        [[ "$value" == ext::* ]] && continue
        repo_git "$root" config --local --get-all "$key" 2>/dev/null | grep -qxF -- "$value" \
            || repo_git "$root" config --local --add "$key" "$value"
    done < <(cd / && run_as "$owner" git config --global --null --list 2>/dev/null || true)
}

# root owns the program directory; the service account reads it through its group. Runs on every install and upgrade.
take_ownership() {  # <root> <service group>
    [[ $EUID -eq 0 ]] || return 0
    local root="$1" group="$2" owner
    [[ -f "$root/scripts/jt-ipam.sh" && -d "$root/backend/app" ]] || die "$root does not look like the jt-ipam program directory"
    owner="$(stat -c '%U' "$root/.")"
    [[ "$owner" == root ]] || log "The program directory $root now belongs to root (it belonged to $owner)…"
    chown -R -h "root:$group" "$root/."        # "/.": the directory itself may be a link
    chmod -R u+rwX,g+rX,go-w "$root/."
    # the web server and the build account read the program too; files that hold settings stay with root and the service
    chmod o+rx "$root"
    ( cd "$root" && find agent backend deploy docs frontend scripts \( -name '.env*' -o -name .venv -o -name node_modules \) -prune \
        -o ! -type l -exec chmod o+rX {} + 2>/dev/null ) || true
    if [[ "$owner" != root && "$owner" != UNKNOWN && -d "$root/.git" ]]; then take_over_git_settings "$root" "$owner"; fi
}

# Anything in the program directory that somebody other than root could change? Prints the first such path.
ownership_problem() {  # <root>
    find "$1/." \( ! -user root -o -type f -perm /022 -o -type d -perm /022 \) -print -quit 2>/dev/null
}

# ── Python environment ──

# Run pip (or python -m venv) as the build account: the environment is handed to it for the moment, then it is root's again.
venv_run() {  # <backend directory> <command…>
    local bd="$1" rc=0; shift
    if [[ $EUID -ne 0 ]]; then ( cd "$bd" && "$@" ); return; fi
    ensure_build_user
    mkdir -p "$bd/.venv"
    chown -R -h "$BUILD_USER:$(id -gn "$BUILD_USER")" "$bd/.venv"
    ( cd "$bd" && run_as "$BUILD_USER" "$@" ) || rc=$?
    end_build_processes
    chown -R -h root:root "$bd/.venv"
    chmod -R u+rwX,go+rX,go-w "$bd/.venv"
    return "$rc"
}

# The service account cannot write compiled files next to the source any more. With the system's own Python (never the
# one of the environment), which only translates the files and does not run them.
compile_backend() {  # <backend directory>
    [[ $EUID -eq 0 ]] || return 0
    local py; py="$(readlink -f "$1/.venv/bin/python" 2>/dev/null || true)"
    [[ -n "$py" && "$py" != "$1"/* && "$(stat -c '%U' "$py" 2>/dev/null)" == root ]] || return 0
    "$py" -I -m compileall -q "$1/app" "$1/alembic" >/dev/null 2>&1 || true
}

# ── web UI ──

# A copy of frontend/ for the build account (without what is built or installed there).
open_frontend_work() {  # <root>
    [[ -n "$FRONTEND_WORK" ]] && return 0
    if [[ $EUID -eq 0 ]]; then
        ensure_build_user
        rm -rf "${BUILD_BASE:?}"/work.*
        FRONTEND_WORK="$(mktemp -d "$BUILD_BASE/work.XXXXXX")"
    else
        FRONTEND_WORK="$(mktemp -d)"
    fi
    tar -C "$1/frontend" --exclude=./node_modules --exclude=./dist --exclude=./e2e --exclude=./test-results -cf - . \
        | tar -C "$FRONTEND_WORK" -xf -
    [[ $EUID -ne 0 ]] || chown -R -h "$BUILD_USER:$(id -gn "$BUILD_USER")" "$FRONTEND_WORK"
}

close_frontend_work() {
    [[ -n "$FRONTEND_WORK" ]] || return 0
    rm -rf "$FRONTEND_WORK"; FRONTEND_WORK=""
}

in_frontend_work() { ( cd "$FRONTEND_WORK" && run_as "$BUILD_USER" "$@" ); }

# The packages this host already has belong to the service account until the first upgrade that builds this way. Only
# needed when they cannot be downloaded again; copied between the two accounts, root does not touch them.
take_over_package_store() {
    [[ $EUID -eq 0 && ! -e "$BUILD_BASE/home/.local/share/pnpm/store" ]] || return 0
    local svc home; svc="$(service_user jtipam)"; home="$(getent passwd "$svc" | cut -d: -f6)"
    [[ -d "$home/.local/share/pnpm/store" ]] || return 0
    log "Taking over the web UI packages that are already on this host…"
    ( cd / && run_as "$svc" tar -C "$home/.local/share/pnpm" -cf - store ) \
        | ( cd / && run_as "$BUILD_USER" sh -c 'mkdir -p "$HOME/.local/share/pnpm" && tar -C "$HOME/.local/share/pnpm" -xf -' ) || true
}
# The old store: older installers made it as root inside the home of the service account, so only root can remove it. That
# account can rename what is in its home, so root first stands in the real folder, makes sure where that is, and removes
# by a name relative to it (a link in that place is removed as a link).
drop_old_package_store() {
    [[ $EUID -eq 0 && -e "$BUILD_BASE/home/.local/share/pnpm/store" ]] || return 0
    local svc home d; svc="$(service_user jtipam)"; home="$(getent passwd "$svc" | cut -d: -f6)"
    [[ -n "$home" && -d "$home" ]] || return 0
    home="$(realpath -- "$home")"
    for d in .local/share .cache; do
        ( cd -P -- "$home/$d" 2>/dev/null && [[ "$(pwd -P)" == "$home/$d" ]] && rm -rf -- ./pnpm ) || true
    done
}

# What the build account made, as plain files that belong to root. Packed by that account (it can only hand over what it
# can read) and unpacked by root; links do not come along. Sets FRONTEND_PREBUILT, which place_frontend puts in place.
collect_frontend() {
    local out; out="$(mktemp -d)"; mkdir "$out/dist"
    in_frontend_work tar -C dist -cf - . | tar -xmf - --no-same-owner --no-same-permissions -C "$out/dist" || { rm -rf "$out"; return 1; }
    find "$out/dist" ! -type f ! -type d -delete
    [[ -s "$out/dist/index.html" ]] || { rm -rf "$out"; return 1; }
    chmod -R u=rwX,go=rX "$out/dist"
    FRONTEND_PREBUILT="$out"
}

# The version page and the SBOM read which packages the web UI was built from; that is all that stays of node_modules
# (the packages themselves stay with the build account).
collect_package_list() {  # <frontend directory>
    local new="$1/node_modules.new"
    rm -rf "$new"; mkdir "$new"
    if in_frontend_work sh -c 'cd node_modules && { find . -maxdepth 2 -type l
            find . -type f -name package.json | grep -E "/node_modules/(@[^/]+/)?[^/]+/package\.json$"; } | tar -cf - -T -' \
        | tar -xf - --no-same-owner --no-same-permissions -C "$new"; then
        rm -rf "$1/node_modules"; mv "$new" "$1/node_modules"; chmod -R u=rwX,go=rX "$1/node_modules"
    else
        rm -rf "$new"
    fi
}
