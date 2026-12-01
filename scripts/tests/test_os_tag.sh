#!/usr/bin/env bash
# =============================================================================
# 作業系統識別（scripts/guacd/os-tag.sh）：安裝腳本、guacd 預編與驗證共用同一份判斷。
#
# 守的是：
# 1. Debian／Ubuntu 的標籤維持 <ID><VERSION_ID>（debian12、ubuntu24.04）：已發佈的 guacd 檔名就是這樣，
#    改了既有站台升級會找不到預編檔。
# 2. RHEL 系（RHEL、Rocky、AlmaLinux、CentOS Stream、Oracle Linux）一律是 el<主版號>：
#    同一個主版號彼此二進位相容，guacd 一份就夠；VERSION_ID 帶小版號（9.5），不可以變成 rocky9.5。
# 3. 家族決定用哪個套件管理員：衍生版（Linux Mint）看 ID_LIKE；Fedora 不是 RHEL 系（套件與版本都不同）。
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB="$HERE/../guacd/os-tag.sh"

PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }

echo "== os-tag: OS family and guacd build tag =="
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# case <說明> <期望家族> <期望標籤> <os-release 內容>
case_() {
    local name="$1" want_fam="$2" want_tag="$3" body="$4" fam tag
    printf '%s\n' "$body" > "$TMP/os-release"
    fam="$(JT_IPAM_OS_RELEASE="$TMP/os-release" bash -c ". '$LIB'; jt_os_family")"
    tag="$(JT_IPAM_OS_RELEASE="$TMP/os-release" bash -c ". '$LIB'; jt_os_tag")"
    if [[ "$fam" == "$want_fam" && "$tag" == "$want_tag" ]]; then
        ok "$name -> $fam / $tag"
    else
        bad "$name: got $fam / $tag, want $want_fam / $want_tag"
    fi
}

case_ "Debian 12"        debian debian12    $'ID=debian\nVERSION_ID="12"'
case_ "Ubuntu 24.04"     debian ubuntu24.04 $'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"'
case_ "Linux Mint 22"    debian linuxmint22 $'ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22"'
case_ "Rocky Linux 9.9"  el     el9         $'ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.9"'
case_ "AlmaLinux 10.3"   el     el10        $'ID="almalinux"\nID_LIKE="rhel centos fedora"\nVERSION_ID="10.3"'
case_ "RHEL 9.6"         el     el9         $'ID="rhel"\nID_LIKE="fedora"\nVERSION_ID="9.6"'
case_ "CentOS Stream 10" el     el10        $'ID="centos"\nID_LIKE="rhel fedora"\nVERSION_ID="10"'
case_ "Oracle Linux 9.5" el     el9         $'ID="ol"\nID_LIKE="fedora"\nVERSION_ID="9.5"'
case_ "Fedora 43"        other  fedora43    $'ID=fedora\nVERSION_ID=43'

# 架構：有 dpkg 用 dpkg 的名稱；沒有（RHEL 系）用 uname -m 換成同一套名稱，檔名才對得上
arch="$(bash -c ". '$LIB'; jt_os_arch")"
if [[ "$arch" =~ ^(amd64|arm64)$ ]]; then ok "arch -> $arch"; else bad "arch: got '$arch'"; fi
arch="$(JT_IPAM_UNAME_M=x86_64 bash -c ". '$LIB'; jt_os_arch_from_uname")"
[[ "$arch" == amd64 ]] && ok "x86_64 -> amd64" || bad "x86_64 -> '$arch'"
arch="$(JT_IPAM_UNAME_M=aarch64 bash -c ". '$LIB'; jt_os_arch_from_uname")"
[[ "$arch" == arm64 ]] && ok "aarch64 -> arm64" || bad "aarch64 -> '$arch'"

echo "== $PASS passed, $FAIL failed =="
(( FAIL == 0 ))
