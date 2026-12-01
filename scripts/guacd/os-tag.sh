# shellcheck shell=bash
# 作業系統識別：scripts/jt-ipam.sh（安裝／升級）、guacd 的預編（in-container-build.sh）與驗證（verify.sh）
# 都 source 這一份，三邊對 OS 的判斷才不會不一致（檔名對不上 = 客戶裝不到 guacd）。
#
#   jt_os_family   debian | el | other     決定用 apt 還是 dnf
#   jt_os_tag      debian12、ubuntu24.04、el9、el10 …   guacd 預編檔名裡的作業系統
#   jt_os_arch     amd64 | arm64 …          guacd 預編檔名裡的架構
#
# RHEL 系（RHEL、Rocky、AlmaLinux、CentOS Stream、Oracle Linux）同一個主版號彼此二進位相容，
# 所以標籤只取主版號（el9）：VERSION_ID 帶小版號（9.5），照 Debian 的寫法會變成 rocky9.5，每個小版號一份。
# Fedora 不算 RHEL 系：套件版本與命名都不同，也不在支援清單裡。
# JT_IPAM_OS_RELEASE / JT_IPAM_UNAME_M 只給測試用。

_jt_os_field() {   # _jt_os_field <欄位>：讀 os-release，去掉引號
    local f="${JT_IPAM_OS_RELEASE:-/etc/os-release}"
    sed -n "s/^$1=//p" "$f" 2>/dev/null | head -1 | tr -d '"'"'"
}

jt_os_family() {
    local id like
    id="$(_jt_os_field ID)"; like=" $(_jt_os_field ID_LIKE) "
    case "$id" in
        debian|ubuntu) echo debian; return ;;
        rhel|rocky|almalinux|centos|ol) echo el; return ;;
        fedora) echo other; return ;;
    esac
    if [[ "$like" == *" rhel "* ]]; then echo el
    elif [[ "$like" == *" debian "* || "$like" == *" ubuntu "* ]]; then echo debian
    else echo other
    fi
}

jt_os_tag() {
    local ver; ver="$(_jt_os_field VERSION_ID)"
    if [[ "$(jt_os_family)" == el ]]; then
        echo "el${ver%%.*}"
    else
        echo "$(_jt_os_field ID)${ver}"
    fi
}

jt_os_arch_from_uname() {
    local m="${JT_IPAM_UNAME_M:-$(uname -m)}"
    case "$m" in
        x86_64) echo amd64 ;;
        aarch64) echo arm64 ;;
        *) echo "$m" ;;
    esac
}

jt_os_arch() {
    if command -v dpkg >/dev/null 2>&1; then
        dpkg --print-architecture
    else
        jt_os_arch_from_uname
    fi
}
