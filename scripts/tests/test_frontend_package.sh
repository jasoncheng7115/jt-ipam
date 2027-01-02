#!/usr/bin/env bash
# =============================================================================
# 前端套件：連不到 npm registry 的站台怎麼升級（不連網、不需 root、不碰系統）
#
# 起因（2026-12-31 客戶實例）：客戶網路不開放 registry.npmjs.org，392 個套件有 388 個主機上已經有，新增的 4 個
# 下載不到。升級在「停服務、改完資料庫」之後才抓套件，於是洗出三個畫面的重試與堆疊，然後停在後端沒開回來的狀態。
#
# 守的是：
#   1. 主機上已經有全部套件 → 不用網路也能繼續
#   2. 缺套件又連不到 → 改用 GitHub Release 上建置好的前端；來源不同、檔案損壞的一律不收
#   3. 兩邊都不行 → 印得下一個畫面的說明，寫出要開放的網址與離線作法，而且不出現堆疊
#   4. 停了服務之後任何一步失敗，都要把服務開回來
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
has() { if grep -qF -- "$2" <<<"$OUT"; then ok "$1"; else bad "$1（沒有「$2」）：$OUT"; fi; }
hasnt() { if grep -qF -- "$2" <<<"$OUT"; then bad "$1（不該出現「$2」）"; else ok "$1"; fi; }

echo "== web UI packages without the npm registry =="
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export GIT_CONFIG_GLOBAL="$TMP/gitconfig" GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
R="$TMP/repo"; mkdir -p "$R/frontend/src/__tests__" "$R/frontend/e2e" "$TMP/bin" "$TMP/rel/v9.9.9"
printf '{\n  "name": "x",\n  "version": "9.9.9"\n}\n' > "$R/frontend/package.json"
echo 'a' > "$R/frontend/src/a.ts"; echo t > "$R/frontend/src/__tests__/a.test.ts"; echo e > "$R/frontend/e2e/a.spec.ts"
git -C "$R" init -q; git -C "$R" add -A; git -C "$R" commit -qm one

# 假指令：npm view 依 $TMP/npm 的內容回答；curl 從 $TMP/rel 拿檔案；node 只印版本
cat > "$TMP/bin/npm" <<'F'
#!/usr/bin/env bash
echo "npm $*" >> "$T/calls"
case "$1" in
  config) echo https://registry.npmjs.org/ ;;
  view) [[ "$(cat "$T/npm")" == ok ]] && { echo 9.0.0; exit 0; }; cat "$T/npm" >&2; exit 1 ;;
esac
F
cat > "$TMP/bin/pnpm" <<'F'
#!/usr/bin/env bash
echo "pnpm $*" >> "$T/calls"
[[ "$1" == --version ]] && { echo 9.0.0; exit 0; }
if [[ "$*" == *--offline* ]]; then grep -q full "$T/store"; exit; fi
[[ "$(cat "$T/pnpm")" == ok ]] && exit 0
echo "FetchError: request failed"; echo "    at ClientRequest.<anonymous> (pnpm.cjs:1:1)"; exit 1
F
cat > "$TMP/bin/curl" <<'F'
#!/usr/bin/env bash
echo "curl $*" >> "$T/calls"
while (( $# )); do case "$1" in -o) o="$2"; shift ;; http*) u="$1" ;; esac; shift; done
f="$T/rel/${u#*/download/}"; [[ -f "$f" ]] && cp "$f" "$o" || exit 22
F
printf '#!/bin/sh\necho v22.0.0\n' > "$TMP/bin/node"; chmod +x "$TMP/bin/"*

run() {   # run <bash 片段>：載入腳本後執行，結果在 $OUT / $RC
    : > "$TMP/calls"; set +e
    OUT="$(SCRIPT="$SCRIPT" T="$TMP" PATH="$TMP/bin:$PATH" HOME="$TMP" bash -c '
        source "$SCRIPT" >/dev/null 2>&1; set +e
        ensure_node() { :; }; ensure_build_user() { :; }; ensure_build_node() { :; }; take_over_package_store() { :; }
        run_as() { shift; "$@"; }; open_frontend_work() { FRONTEND_WORK="$(mktemp -d)"; }
        frontend_pnpm() { PNPM_BIN="$T/bin/pnpm"; }        # 真的那支會動 /usr/local/bin
        '"$1" t 2>&1)"; RC=$?; set -e
}
state() { echo "$1" > "$TMP/npm"; echo "$2" > "$TMP/pnpm"; echo "$3" > "$TMP/store"; }
PREP="prepare_frontend '$R' upgrade; rc=\$?; echo \"READY=\$FRONTEND_READY\"; exit \$rc"
pack() { mkdir -p "$R/frontend/dist/assets"; echo new > "$R/frontend/dist/index.html"; echo '{"version":"9.9.9"}' > "$R/frontend/dist/version.json"
    echo js > "$R/frontend/dist/assets/new.js"; bash "$R/pack.sh" >/dev/null; }
printf 'set -e\nsource "%s" >/dev/null 2>&1\npack_frontend "%s" 9.9.9 "%s"\n' "$SCRIPT" "$R" "$TMP/rel/v9.9.9" > "$R/pack.sh"
DOWN='npm error code ETIMEDOUT'

state ok ok empty; run "$PREP"
[[ $RC -eq 0 ]] && has "連得到 registry：照常下載套件" "READY=packages"

state "$DOWN" fail full; run "$PREP"
[[ $RC -eq 0 ]] && has "連不到，但主機上都有：不用網路" "READY=packages"
grep -q '^curl' "$TMP/calls" && bad "都有就不該再去 GitHub" || ok "沒有多下載"

state "$DOWN" fail empty; run "$PREP"
[[ $RC -ne 0 ]] && ok "兩邊都拿不到：停下來" || bad "兩邊都拿不到應該失敗"
has "寫出要開放的網址" "registry.npmjs.org"
has "寫出原因" "no answer (blocked or no route)"
has "寫出離線作法" "--frontend-tarball /path/to/jt-ipam-frontend-9.9.9.tar.gz"
has "寫出下載位置" "/v9.9.9/jt-ipam-frontend-9.9.9.tar.gz"
hasnt "沒有堆疊" "ClientRequest"
(( $(wc -l <<<"$OUT") <= 28 )) && ok "一個畫面看得完" || bad "說明太長：$(wc -l <<<"$OUT") 行"

pack
state "$DOWN" fail empty
mkdir -p "$TMP/site/frontend/dist/assets"; echo old > "$TMP/site/frontend/dist/index.html"
echo o > "$TMP/site/frontend/dist/assets/recent.js"; echo o > "$TMP/site/frontend/dist/assets/ancient.js"; touch -d '30 days ago' "$TMP/site/frontend/dist/assets/ancient.js"
touch -d '30 days ago' "$R/frontend/dist/assets/new.js"; pack; touch -d '30 days ago' "$R/frontend/dist/assets/new.js"
bash "$R/pack.sh"
run "prepare_frontend '$R' upgrade; rc=\$?; echo \"READY=\$FRONTEND_READY\"; place_frontend '$TMP/site/frontend'; exit \$rc"
has "連不到就用 GitHub 上建置好的前端" "READY=prebuilt"
D="$TMP/site/frontend/dist"
[[ "$(cat "$D/index.html")" == new && -f "$D/assets/new.js" ]] && ok "新的前端就位（一個月前建置的也不會被清掉）" || bad "新的前端沒有就位"
[[ -f "$D/assets/recent.js" ]] && ok "開著的舊分頁還抓得到上一版的檔案" || bad "上一版的檔案被刪了"
[[ ! -f "$D/assets/ancient.js" ]] && ok "一週前的舊檔清掉" || bad "很舊的檔案沒有清"

# registry 連得到、但某些套件被擋（代理或套件防火牆）
state ok fail empty; run "$PREP"
has "部分套件被擋：也改用 GitHub" "READY=prebuilt"

run "prepare_frontend '$R' upgrade '$TMP/rel/v9.9.9/jt-ipam-frontend-9.9.9.tar.gz'; echo \"READY=\$FRONTEND_READY\""
has "手上的檔案：直接用" "READY=prebuilt"
grep -qE '^(npm|curl)' "$TMP/calls" && bad "給了檔案還去連網" || ok "給了檔案就完全不連網"

state "$DOWN" fail empty
echo t2 > "$R/frontend/src/__tests__/a.test.ts"; git -C "$R" commit -qam tests; run "$PREP"
has "只改了測試：同一份仍可用" "READY=prebuilt"
echo b > "$R/frontend/src/a.ts"; git -C "$R" commit -qam code; run "$PREP"
[[ $RC -ne 0 ]] && has "原始碼不同：不收" "different source" || bad "原始碼不同卻收下了"

git -C "$R" reset -q --hard HEAD~1
echo x >> "$TMP/rel/v9.9.9/jt-ipam-frontend-9.9.9.tar.gz"; run "$PREP"
[[ $RC -ne 0 ]] && has "下載的檔案損壞：不收" "checksum does not match" || bad "損壞的檔案卻收下了"
echo junk > "$TMP/junk.tar.gz"; run "prepare_frontend '$R' upgrade '$TMP/junk.tar.gz'"
[[ $RC -ne 0 ]] && has "給錯檔案：講清楚" "not a jt-ipam web UI package" || bad "亂給的檔案卻收下了"

for c in "ENOTFOUND|cannot be resolved" "ECONNREFUSED|was refused" "SELF_SIGNED_CERT_IN_CHAIN|not trusted" "407 Proxy Authentication Required|user name and password"; do
    state "npm error ${c%%|*}" fail empty; run "$PREP"; has "原因：${c%%|*}" "${c#*|}"
done

# 停了服務之後失敗：開回來；使用者看得到現在是什麼狀態
printf '#!/usr/bin/env bash\necho "systemctl $*" >> "$T/calls"\n' > "$TMP/bin/systemctl"; chmod +x "$TMP/bin/systemctl"
run 'RESUME_SERVICES=(jt-ipam-backend jt-ipam-sync.timer); exit 1'
grep -q 'start jt-ipam-backend' "$TMP/calls" && grep -q 'start jt-ipam-sync.timer' "$TMP/calls" && ok "失敗時把服務與排程開回來" || bad "服務沒有開回來"
has "說明網站還在" "the site is running again"
run 'exit 1'; grep -q 'systemctl start' "$TMP/calls" && bad "沒停過服務卻去啟動" || ok "沒停過服務就不動"
# 備妥套件要排在備份、停服務、改資料庫之前
up="$(sed -n '/^cmd_upgrade() {/,/^}/p' "$SCRIPT")"
at() { grep -nF -m1 -- "$1" <<<"$up" | cut -d: -f1; }
(( $(at 'prepare_frontend "$ROOT" upgrade') < $(at 'Backing up the database') && $(at 'prepare_frontend "$ROOT" upgrade') < $(at 'systemctl stop "$SVC"') )) \
    && ok "動資料庫、停服務之前就備妥套件" || bad "套件太晚才抓"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
