# shellcheck shell=bash
# Sourced by scripts/jt-ipam.sh and agent/jt-ipam-relay-node-installer.sh. The caller provides log, warn,
# REPO_ROOT (the directory that holds scripts/, agent/ and deploy/), OS_FAMILY and scripts/guacd/os-tag.sh.

# ───────────────────────── guacd（必要元件：RDP／VNC 主控台的預設引擎，SSH 可選）─────────────────────────
# Distributions no longer ship a usable guacd (Debian removed it; Ubuntu only has 1.3.0 with
# known remote-code-execution bugs), so jt-ipam provides its own build per OS version:
# scripts/guacd/ builds them, GitHub releases carry them, scripts/guacd/SHA256SUMS pins them.
# The builds link against the distribution's own libraries (FreeRDP, libvncclient, cairo...),
# so security fixes for those still come from apt.
#
# guacd is a REQUIRED component (since 2026-09-27, GitHub issue #42): the default RDP / VNC console
# engine. The old engine, aardwolf, is optional (a fallback) -- it has no wheels for new Pythons
# and crashes on 3.14. install stops if guacd cannot be installed; upgrade installs it when
# missing and, if that fails, warns loudly but still finishes (stopping after the code update
# and before the migrations would leave the site broken) -- doctor then reports it as a problem.
#
#   install / upgrade                        install it, or keep it current
#   --guacd-tarball <file>                   offline hosts / builds that are not published yet:
#                                            use this file (its .deps must sit next to it)
GUACD_PREFIX=/opt/jt-ipam-guacd
GUACD_UNIT=jt-ipam-guacd.service
GUACD_RELEASE_BASE="https://github.com/jasoncheng7115/jt-ipam/releases/download"

# 要裝哪個 build：以 scripts/guacd/SHA256SUMS 實際列出的為準（這個 OS 最新的 rev），沒有才退回 source.env。
# source.env 的 GUACD_BUILD_REV 是「下一次要編」的版本：先升上去推到 GitHub 才能觸發 workflow 編出新 release，
# release 與新的 SHA256SUMS 進來之前不可以去抓還不存在的檔案（那段空窗期客戶安裝會失敗；2026-10-23 為了 Ubuntu 26.10）
guacd_published_rev() {
    local ver os_tag arch rev
    ver="$(grep -oP '^GUACD_VERSION=\K\S+' "$REPO_ROOT/scripts/guacd/source.env")"
    os_tag="$(jt_os_tag)"
    arch="$(jt_os_arch)"
    rev="$(grep -oP "jt-ipam-guacd-\Q${ver}\E-\K[0-9]+(?=-\Q${os_tag}-${arch}\E\.tar\.gz$)" \
             "$REPO_ROOT/scripts/guacd/SHA256SUMS" 2>/dev/null | sort -n | tail -1 || true)"
    [[ -n "$rev" ]] || rev="$(grep -oP '^GUACD_BUILD_REV=\K\S+' "$REPO_ROOT/scripts/guacd/source.env")"
    echo "$rev"
}

# jt-ipam-guacd-<version>-<rev>-<os tag>-<arch>, e.g. ...-ubuntu24.04-amd64, ...-el9-amd64
# (one build per RHEL major version: RHEL, Rocky and AlmaLinux of the same major are binary compatible)
guacd_package_name() {
    local ver rev
    ver="$(grep -oP '^GUACD_VERSION=\K\S+' "$REPO_ROOT/scripts/guacd/source.env")"
    rev="$(guacd_published_rev)"
    echo "jt-ipam-guacd-${ver}-${rev}-$(jt_os_tag)-$(jt_os_arch)"
}

# guacd's libvncserver and libssh2 are only in EPEL (Extra Packages for Enterprise Linux) on RHEL-family
# systems. Only EPEL itself is enabled, not CRB: every runtime dependency of those two is in BaseOS /
# AppStream (checked on Rocky 9 and AlmaLinux 10, 2026-12).
ensure_epel() {
    dnf -q repolist --enabled 2>/dev/null | grep -qi '^epel' && return 0
    local id major
    id="$(_jt_os_field ID)"; major="$(_jt_os_field VERSION_ID)"; major="${major%%.*}"
    log "Enabling EPEL (guacd needs libvncserver and libssh2 from it)…"
    case "$id" in
        rhel) dnf install -y -q "https://dl.fedoraproject.org/pub/epel/epel-release-latest-${major}.noarch.rpm" ;;
        ol)   dnf install -y -q "oracle-epel-release-el${major}" ;;
        *)    dnf install -y -q epel-release ;;
    esac
}

guacd_installed_version() {
    grep -oP '^version:\s*\K.*' "$GUACD_PREFIX/share/doc/jt-ipam-guacd/SOURCE" 2>/dev/null | head -1
}

guacd_wanted_version() {
    echo "$(grep -oP '^GUACD_VERSION=\K\S+' "$REPO_ROOT/scripts/guacd/source.env") (build $(guacd_published_rev))"
}

guacd_is_current() {
    [[ -x "$GUACD_PREFIX/sbin/guacd" && "$(guacd_installed_version)" == "$(guacd_wanted_version)"* ]]
}

# install_guacd [tarball]
install_guacd() {
    [[ "$OS_FAMILY" == debian || "$OS_FAMILY" == el ]] \
        || { warn "guacd: no prebuilt package for this OS ($(jt_os_tag)); skipped."; return 1; }
    local name tmp tarball deps sums want got
    name="$(guacd_package_name)"
    tmp="$(mktemp -d)"
    if [[ -n "${1:-}" ]]; then
        tarball="$1"
        deps="${tarball%.tar.gz}.deps"
        [[ -f "$tarball" && -f "$deps" ]] || { warn "guacd: $tarball or its .deps file is missing."; rm -rf "$tmp"; return 1; }
    else
        local tag="guacd-${name#jt-ipam-guacd-}"; tag="${tag%-*-*}"   # guacd-<version>-<rev>
        log "Downloading guacd for this OS ($name)…"
        if ! curl -fsSL --retry 2 -o "$tmp/$name.tar.gz" "$GUACD_RELEASE_BASE/$tag/$name.tar.gz" \
           || ! curl -fsSL --retry 2 -o "$tmp/$name.deps" "$GUACD_RELEASE_BASE/$tag/$name.deps"; then
            warn "guacd: no prebuilt package for this OS at $GUACD_RELEASE_BASE/$tag/ ($name)."
            warn "  Offline, or a new OS version not built yet: pass --guacd-tarball <file>."
            rm -rf "$tmp"; return 1
        fi
        tarball="$tmp/$name.tar.gz"; deps="$tmp/$name.deps"
    fi
    # Integrity: a published build must match scripts/guacd/SHA256SUMS. A local file that is not
    # listed (a build that has not been published yet) is allowed, but said out loud.
    sums="$REPO_ROOT/scripts/guacd/SHA256SUMS"
    got="$(sha256sum "$tarball" | cut -d' ' -f1)"
    # `|| true`：還沒有 SHA256SUMS（從未發佈過）時 awk 讀不到檔案，set -e 會讓整支腳本安靜地結束
    want="$(awk -v f="$(basename "$tarball")" '$2==f {print $1}' "$sums" 2>/dev/null || true)"
    if [[ -n "$want" && "$want" != "$got" ]]; then
        warn "guacd: checksum mismatch for $(basename "$tarball") (expected $want, got $got) -- NOT installing."
        rm -rf "$tmp"; return 1
    elif [[ -z "$want" ]]; then
        if [[ -z "${1:-}" ]]; then
            warn "guacd: $(basename "$tarball") is not listed in scripts/guacd/SHA256SUMS -- NOT installing."
            rm -rf "$tmp"; return 1
        fi
        warn "guacd: $(basename "$tarball") is not a published build (not in SHA256SUMS); installing the local file as given."
    fi
    # The list of packages goes to apt / dnf as root, so it is checked as well
    want="$(awk -v f="$(basename "$deps")" '$2==f {print $1}' "$sums" 2>/dev/null || true)"
    got="$(sha256sum "$deps" | cut -d' ' -f1)"
    if [[ -n "$want" && "$want" != "$got" ]] || [[ -z "$want" && -z "${1:-}" ]] \
       || grep -qvE '^[A-Za-z0-9][A-Za-z0-9.+:_-]*$' <(tr -s ' \t\r' '\n' < "$deps" | sed '/^$/d'); then
        warn "guacd: the package list $(basename "$deps") is not the published one -- NOT installing."
        rm -rf "$tmp"; return 1
    fi
    log "Installing guacd runtime packages ($(tr '\n' ' ' < "$deps"))…"
    if [[ "$OS_FAMILY" == el ]]; then
        ensure_epel || { warn "guacd: could not enable EPEL, which has two of its runtime packages."; rm -rf "$tmp"; return 1; }
        # shellcheck disable=SC2046
        if ! dnf install -y -q $(cat "$deps"); then
            warn "guacd: could not install its runtime packages."; rm -rf "$tmp"; return 1
        fi
    else
        # shellcheck disable=SC2046
        if ! DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $(cat "$deps"); then
            warn "guacd: could not install its runtime packages."; rm -rf "$tmp"; return 1
        fi
    fi
    systemctl stop "$GUACD_UNIT" 2>/dev/null || true
    rm -rf "$GUACD_PREFIX"
    tar -C / -xzf "$tarball" || { warn "guacd: could not unpack $tarball."; rm -rf "$tmp"; return 1; }
    rm -rf "$tmp"
    install -m 0644 "$REPO_ROOT/deploy/systemd/$GUACD_UNIT" "/etc/systemd/system/$GUACD_UNIT"
    systemctl daemon-reload
    systemctl enable --now "$GUACD_UNIT" >/dev/null 2>&1 || true
    local i
    for i in $(seq 1 20); do
        # 用連的：精簡映像常常沒有 iproute2（ss），用 ss 看的話在那種機器上永遠等滿 10 秒
        (exec 3<>/dev/tcp/127.0.0.1/4822) 2>/dev/null && break
        sleep 0.5
    done
    if ! systemctl is-active --quiet "$GUACD_UNIT"; then
        warn "guacd installed but not running -- journalctl -u jt-ipam-guacd -n 50"
        return 1
    fi
    log "guacd $(guacd_installed_version) running on 127.0.0.1:4822 (default RDP / VNC console engine)."
    return 0
}

# On upgrade: install guacd (required) when missing, or keep it on the build for this version.
ensure_guacd_current() {
    local tarball="${1:-}"
    [[ "$OS_FAMILY" == debian || "$OS_FAMILY" == el ]] || return 0
    local installed=0
    [[ -x "$GUACD_PREFIX/sbin/guacd" ]] && installed=1
    [[ "$installed" == "0" ]] && log "Installing guacd (required: the RDP / VNC console engine)…"
    if [[ -z "$tarball" ]] && guacd_is_current; then
        # Same build: just make sure the unit is current and running
        install -m 0644 "$REPO_ROOT/deploy/systemd/$GUACD_UNIT" "/etc/systemd/system/$GUACD_UNIT"
        systemctl daemon-reload
        systemctl enable --now "$GUACD_UNIT" >/dev/null 2>&1 || true
        systemctl restart "$GUACD_UNIT" 2>/dev/null || true
        return 0
    fi
    if ! install_guacd "$tarball"; then
        warn "================================================================================"
        warn "guacd (REQUIRED) was not installed/updated -- see above. The upgrade continues so the"
        warn "site keeps working, but RDP / VNC consoles only work through the optional built-in"
        warn "engine until guacd is in place. Fix, then re-run: sudo $0 upgrade"
        warn "  (offline host / OS without a prebuilt package: sudo $0 upgrade --guacd-tarball <file>)"
        warn "================================================================================"
    fi
}
