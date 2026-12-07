#!/usr/bin/env bash
# =============================================================================
# 沒有 IPv6 的主機（不做任何真實安裝；不需 root；不碰系統）
#
# 客戶 2026-12-07 Ubuntu 26.04：Redis 設成 `bind 127.0.0.1 ::1`，主機沒有 IPv6 就拒絕啟動。
#   - Redis 要寫 `-::1`（沒有就略過，Redis 6.0.9 起、Valkey 都支援）
#   - 開機參數停用 IPv6（沒有 /proc/sys/net/ipv6）的主機，nginx 的 `listen [::]` 也會讓它起不來 → 拿掉
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
echo "== no IPv6 =="

grep -q 'local bind_line="bind 127.0.0.1 -::1"' "$SCRIPT" && ok "Redis 一律 bind 127.0.0.1 -::1" || bad "Redis 的 bind 沒有 -::1"
! grep -qE 'bind_line="bind 127\.0\.0\.1 ::1"' "$SCRIPT" && ok "沒有會讓 Redis 起不來的 ::1" || bad "還有 bind 127.0.0.1 ::1"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cp "$HERE/../../deploy/nginx/jt-ipam.conf" "$TMP/site"
run() {  # $1 = 假的 /proc/sys/net/ipv6 路徑
    ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT; JT_IPV6_PROC="$1" nginx_drop_ipv6_listen "$TMP/site" ) >/dev/null 2>&1 || true
}
mkdir -p "$TMP/ipv6"
run "$TMP/ipv6"
grep -q 'listen \[::\]' "$TMP/site" && ok "有 IPv6 的主機保留 listen [::]" || bad "有 IPv6 卻拿掉了 listen [::]"
run "$TMP/no-such-dir"
! grep -q 'listen \[::\]' "$TMP/site" && ok "沒有 IPv6 的主機拿掉 listen [::]" || bad "沒有 IPv6 卻還留著 listen [::]"
grep -qE '^\s*listen 443 ssl' "$TMP/site" && ok "IPv4 的 listen 還在" || bad "IPv4 的 listen 被拿掉了"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
