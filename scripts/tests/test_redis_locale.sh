#!/usr/bin/env bash
# =============================================================================
# Redis / Valkey 不吃主機的預設語系（不做任何真實安裝；不需 root；不碰系統）
#
# 客戶 2026-12-07 Ubuntu 26.04：/etc/default/locale 的 LANG 是沒有產生的 en_US.UTF-8，Redis 8 啟動時
# 「Failed to configure LOCALE for invalid locale name」就結束，redis-server.service 一直失敗。
# 安裝與升級都放一份 drop-in（Environment=LC_ALL=C）；升級時只有新放的才重啟，而且只重啟沒在跑的。
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
echo "== Redis locale drop-in =="

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
run() {
    ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT
      systemctl() { :; }
      # 寫進暫存目錄，不碰 /etc
      eval "$(declare -f ensure_redis_locale_dropin | sed "s#/etc/systemd/system#$TMP#")"
      ensure_redis_locale_dropin redis-server 2>/dev/null )
}
out="$(run)"
f="$TMP/redis-server.service.d/jt-ipam-locale.conf"
[[ -f "$f" ]] && grep -q '^Environment=LC_ALL=C$' "$f" && ok "drop-in 固定 LC_ALL=C" || bad "drop-in 沒寫或內容不對"
[[ "$out" == changed ]] && ok "第一次回報 changed" || bad "第一次應回報 changed，實得 [$out]"
out="$(run)"
[[ -z "$out" ]] && ok "內容一樣就不再回報（升級不會無故重啟）" || bad "第二次不該回報 changed，實得 [$out]"
grep -q 'ensure_redis_locale_dropin "$REDIS_SVC"' "$SCRIPT" && ok "安裝會放" || bad "安裝沒有呼叫"
awk '/^cmd_upgrade\(\)/,/^}/' "$SCRIPT" | grep 'ensure_redis_locale_dropin "$_kv"' >/dev/null && ok "升級也會放" || bad "升級沒有呼叫"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
