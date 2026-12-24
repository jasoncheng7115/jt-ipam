#!/usr/bin/env bash
# =============================================================================
# nginx 的 HTTP/2 寫法依版本選（不做任何真實安裝；不需 root；不碰系統）
#
# 客戶 2026-12-23：nginx 1.25.1 起 `listen ... http2` 已棄用，`nginx -t` 每次都印警告，
# 看起來像設定有問題。新寫法是獨立一行 `http2 on;`，但 1.25.0 以前不認得、會起不來
# （Debian 12 是 1.22、Ubuntu 24.04 是 1.24），所以範本維持舊寫法，由腳本依版本改。
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
echo "== nginx http2 =="

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"
printf '#!/bin/sh\necho "nginx version: $FAKE_NGINX" >&2\n' > "$TMP/bin/nginx"; chmod +x "$TMP/bin/nginx"
run() {  # $1 = nginx -v 的版本字串，$2 = 設定檔
    ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT
      PATH="$TMP/bin:$PATH" FAKE_NGINX="$1" nginx_modern_http2 "$2" ) >/dev/null 2>&1 || true
}
TEMPLATE="$HERE/../../deploy/nginx/jt-ipam.conf"
fresh() { cp "$TEMPLATE" "$TMP/site"; }

for v in "nginx/1.18.0 (Ubuntu)" "nginx/1.22.1" "nginx/1.24.0 (Ubuntu)" "nginx/1.25.0" "garbage"; do
    fresh; run "$v" "$TMP/site"
    cmp -s "$TEMPLATE" "$TMP/site" && ok "$v 維持舊寫法" || bad "$v 被改成它不認得的寫法"
done

for v in "nginx/1.25.1" "nginx/1.26.3 (Ubuntu)" "nginx/1.28.0" "nginx/2.0.0" "openresty/1.27.1.1"; do
    fresh; run "$v" "$TMP/site"
    ! grep -qE '^\s*listen .*http2' "$TMP/site" && ok "$v 的 listen 沒有 http2" || bad "$v 的 listen 還有 http2"
    [[ "$(grep -cE '^\s*http2 on;' "$TMP/site")" == 1 ]] && ok "$v 有一行 http2 on;" || bad "$v 的 http2 on; 不是剛好一行"
    [[ "$(grep -cE '^\s*listen .*443 ssl default_server;' "$TMP/site")" == 2 ]] && ok "$v 的 default_server 還在" || bad "$v 的 listen 參數掉了"
done

cp "$TMP/site" "$TMP/once"; run "nginx/1.28.0" "$TMP/site"
cmp -s "$TMP/once" "$TMP/site" && ok "重跑不會再改" || bad "重跑又改了一次"

# 沒有 IPv6 的主機只剩一行 listen；客戶自己多加的 server 也要各自有 http2 on;
printf 'server {\n    listen 443 http2 ssl;\n    server_name a;\n}\nserver {\n    listen 8443 ssl http2;\n}\nserver {\n    listen 80;\n    # listen 443 ssl http2;\n}\n' > "$TMP/multi"
run "nginx/1.28.0" "$TMP/multi"
want=$'server {\n    listen 443 ssl;\n    http2 on;\n    server_name a;\n}\nserver {\n    listen 8443 ssl;\n    http2 on;\n}\nserver {\n    listen 80;\n    # listen 443 ssl http2;\n}'
[[ "$(cat "$TMP/multi")" == "$want" ]] && ok "每個用到 http2 的 server 各加一行，註解與 80 埠不動" || { bad "多個 server 改錯了"; cat "$TMP/multi" >&2; }

grep -q 'nginx_modern_http2 /etc/nginx/sites-available/jt-ipam' "$SCRIPT" && ok "安裝時會套用" || bad "安裝沒有套用"
[[ "$(grep -cE '^\s+patch_nginx_http2$' "$SCRIPT")" == 1 ]] && ok "升級時會套用" || bad "升級沒有套用"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
