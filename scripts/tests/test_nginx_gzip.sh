#!/usr/bin/env bash
# =============================================================================
# 靜態檔要壓縮再送（不做任何真實安裝；不需 root；不碰系統）
#
# 2026-12-29：nginx 預設只壓縮 text/html，前端的程式檔原樣送出。設備圖的描述就有 15 MB，
# 壓縮後約 2.4 MB；慢的線路（VPN、分公司）第一次開機櫃頁要等很久。
# 只壓縮靜態檔：API 的回應可能同時帶著使用者輸入與機密，不壓縮（BREACH）。
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"; ROOT="$HERE/../.."
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
echo "== nginx gzip =="

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
run() { ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT; nginx_gzip_static "$1" ) >/dev/null 2>&1 || true; }
# 印出「location / {」且裡面有 try_files 的那一段
spa() { awk '/^[ \t]*location \/ \{[ \t]*$/ {b=$0; on=1; next} on {b=b "\n" $0} on && /^[ \t]*\}/ {if (b ~ /try_files/) print b; on=0}' "$1"; }

for f in deploy/nginx/jt-ipam.conf deploy/nginx/jt-ipam-external-proxy.conf deploy/docker/nginx.conf; do
    s="$(spa "$ROOT/$f")"
    grep -q 'gzip on;' <<<"$s" && grep -qE 'gzip_types .*application/javascript' <<<"$s" && grep -q 'text/css' <<<"$s" && grep -q 'gzip_vary on;' <<<"$s" && grep -q 'gzip_proxied any;' <<<"$s" \
        && ok "$f 壓縮靜態檔" || bad "$f 沒有壓縮靜態檔"
    [[ "$(grep -vE '^\s*#' "$ROOT/$f" | grep -c 'gzip on;')" == 1 ]] && ok "$f 只有靜態檔那一段壓縮" || bad "$f 別的地方也開了壓縮"
done

for f in jt-ipam.conf jt-ipam-external-proxy.conf; do
    # 舊站台：拿掉壓縮的設定，升級後要與範本相同
    grep -vE '^\s*(gzip|# gzip:)' "$ROOT/deploy/nginx/$f" > "$TMP/site"
    grep -q gzip "$TMP/site" && bad "舊設定準備錯了"
    run "$TMP/site"
    cmp -s "$TMP/site" "$ROOT/deploy/nginx/$f" && ok "$f 升級後與範本相同" || { bad "$f 升級後與範本不同"; diff "$ROOT/deploy/nginx/$f" "$TMP/site" >&2 || true; }
    cp "$TMP/site" "$TMP/once"; run "$TMP/site"; cmp -s "$TMP/once" "$TMP/site" && ok "$f 重跑不會再改" || bad "$f 重跑又改了一次"
done

# 自己開過壓縮的站台不動
printf 'server {\n    gzip on;\n    gzip_types text/css;\n    location / {\n        try_files $uri $uri/ /index.html;\n    }\n}\n' > "$TMP/own"; cp "$TMP/own" "$TMP/own0"
run "$TMP/own"; cmp -s "$TMP/own" "$TMP/own0" && ok "管理員自己設過壓縮的不改" || bad "改到管理員自己的設定"
# 不是我們的前端（沒有 SPA fallback）不動
printf 'server {\n    location / { return 404; }\n    location / {\n        proxy_pass http://127.0.0.1:1;\n    }\n}\n' > "$TMP/other"; cp "$TMP/other" "$TMP/other0"
run "$TMP/other"; cmp -s "$TMP/other" "$TMP/other0" && ok "沒有前端靜態檔的站台不改" || bad "改到別的站台"

[[ "$(grep -cE '^\s+patch_nginx_gzip$' "$SCRIPT")" == 1 ]] && ok "升級時會套用" || bad "升級沒有套用"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
