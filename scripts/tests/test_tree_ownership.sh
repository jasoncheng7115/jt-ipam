#!/usr/bin/env bash
# =============================================================================
# 程式目錄的擁有者與建置帳號（scripts/tree-ownership.sh；不碰系統、不需 root）
#
# 守的是：
#   1. root 執行的腳本放在程式目錄裡，所以那裡的東西只有 root 改得到；舊站台由升級自動轉換
#   2. 從網路下載的程式（pip、npm 套件、建置）一律以建置帳號執行，不以 root、也不以服務帳號執行
#   3. 建置帳號交回來的只有一般檔案，連結不收
#   4. 原本放在服務帳號家目錄的鏡像站、代理設定會帶過來，但會指定程式的選項不帶
# 帳號切換與擁有者的實測在容器關卡（test-fresh-install.sh、test-upgrade.sh）。
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
eq()  { if [[ "$2" == "$3" ]]; then ok "$1"; else bad "$1（$2，應為 $3）"; fi; }
echo "== program directory and build account =="
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# shellcheck disable=SC1090
source "$SCRIPT" >/dev/null 2>&1; trap 'rm -rf "$TMP"' EXIT
set +e

# ── 帶過來的設定 ──
out="$(printf '%s\n' '# c' 'registry=https://npm.example.com/' '@x:registry=https://x.example.com' '//npm.example.com/:_authToken=t' \
    'https-proxy=http://p:1' 'cafile=/etc/ca.pem' 'script-shell=/tmp/x' 'node-options=--require /tmp/x' 'prefix=/tmp' 'git=/tmp/x' | npm_download_settings | wc -l)"
eq "npm：只帶下載用的設定" "$out" 5
out="$(printf '%s\n' '[global]' 'index-url = https://pip.example.com' 'extra-index-url =' '    https://a.example.com' '    https://b.example.com' \
    'target = /tmp/x' '    more' 'python = /tmp/x' '[install]' 'trusted-host = pip.example.com' | pip_download_settings | tr '\n' '|')"
eq "pip：只帶下載用的設定" "$out" "[global]|index-url = https://pip.example.com|extra-index-url =|    https://a.example.com|    https://b.example.com|[install]|trusted-host = pip.example.com|"

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
mkdir -p "$TMP/repo"; git -C "$TMP/repo" init -q; echo a > "$TMP/repo/a"; git -C "$TMP/repo" add a; git -C "$TMP/repo" commit -qm a
export GIT_CONFIG_GLOBAL="$TMP/former"
git config --global http.proxy http://proxy.example.com:3128; git config --global core.pager /tmp/x
git config --global url.https://mirror.example.com/.insteadOf https://github.com/
( run_as() { shift; "$@"; }; take_over_git_settings "$TMP/repo" former; take_over_git_settings "$TMP/repo" former )
export GIT_CONFIG_GLOBAL=/dev/null
eq "git：代理設定帶到程式目錄（重複執行也只有一份）" "$(git -C "$TMP/repo" config --local --get-all http.proxy)" http://proxy.example.com:3128
eq "git：鏡像站設定也帶" "$(git -C "$TMP/repo" config --local --get url.https://mirror.example.com/.insteadOf)" https://github.com/
eq "git：其他設定不帶" "$(git -C "$TMP/repo" config --local --get core.pager)" ""
printf '#!/bin/sh\ntouch "%s/hook-ran"\n' "$TMP" > "$TMP/repo/.git/hooks/post-checkout"; chmod +x "$TMP/repo/.git/hooks/post-checkout"
repo_git "$TMP/repo" checkout -q -b other
[[ ! -e "$TMP/hook-ran" ]] && ok "git 的掛勾不會以 root 執行" || bad "掛勾被執行了"

# ── 建置帳號交回來的檔案 ──
W="$TMP/work"; mkdir -p "$W/dist/assets" "$W/node_modules/.pnpm/vue@3.5.0/node_modules/vue/deep" "$W/node_modules/@a"
echo '<html>' > "$W/dist/index.html"; echo js > "$W/dist/assets/a.js"; chmod 0666 "$W/dist/assets/a.js"
ln -s /etc/passwd "$W/dist/assets/link.txt"; ln -s /etc "$W/dist/folder"
echo '{"version":"3.5.0"}' > "$W/node_modules/.pnpm/vue@3.5.0/node_modules/vue/package.json"
echo big > "$W/node_modules/.pnpm/vue@3.5.0/node_modules/vue/index.js"; echo '{}' > "$W/node_modules/.pnpm/vue@3.5.0/node_modules/vue/deep/package.json"
ln -s .pnpm/vue@3.5.0/node_modules/vue "$W/node_modules/vue"
(
    run_as() { shift; "$@"; }; FRONTEND_WORK="$W"; mkdir -p "$TMP/fe/node_modules/old"
    collect_frontend && mv "$FRONTEND_PREBUILT" "$TMP/out"; collect_package_list "$TMP/fe"
)
eq "只收一般檔案，連結不收" "$(cd "$TMP/out/dist" && find . ! -type d | sort | tr '\n' ' ')" "./assets/a.js ./index.html "
eq "別人不能寫" "$(stat -c %a "$TMP/out/dist/assets/a.js")" 644
eq "套件清單：版本讀得到" "$(grep -o '3.5.0' "$TMP/fe/node_modules/vue/package.json")" 3.5.0
[[ ! -e "$TMP/fe/node_modules/old" && ! -e "$TMP/fe/node_modules/vue/index.js" && ! -e "$TMP/fe/node_modules/vue/deep" ]] && ok "套件本身不留在程式目錄" || bad "程式目錄還有套件"
rm "$W/dist/index.html"
( run_as() { shift; "$@"; }; FRONTEND_WORK="$W"; collect_frontend ) && bad "沒有 index.html 也收下了" || ok "建置不完整：不收"

# ── set -e 之下不可以無聲結束（2027-01-02 全新安裝停在建好建置帳號之後，什麼訊息都沒有）──
if [[ $EUID -eq 0 ]]; then
    out="$(set -euo pipefail; pkill() { return 1; }; end_build_processes; echo done)"; eq "沒有程序可停時照樣往下走" "$out" done
    mkdir -p "$TMP/b"; export JT_IPAM_BUILD_BASE="$TMP/b"
    out="$(set -euo pipefail; BUILD_BASE="$TMP/b"; BUILD_USER=nobody; HOME="$TMP/none"; service_user() { echo nobody; }; pkill() { return 1; }
        venv_run "$TMP/b" sh -c 'exit 0'; echo "rc=$?"; venv_run "$TMP/b" sh -c 'exit 7' || echo "rc=$?")"
    eq "pip 成功與失敗都回得來" "$(tr '\n' ' ' <<<"$out")" "rc=0 rc=7 "
fi

# ── 誰改得到 ──
mkdir -p "$TMP/tree"; echo x > "$TMP/tree/f"
if [[ $EUID -eq 0 ]]; then
    chmod 0755 "$TMP/tree"; chmod 0644 "$TMP/tree/f"; eq "root 的目錄沒有問題" "$(ownership_problem "$TMP/tree")" ""
fi
chmod 0666 "$TMP/tree/f"; [[ -n "$(ownership_problem "$TMP/tree")" ]] && ok "別人能寫的檔案找得出來" || bad "沒找到"

# ── 舊的套件庫（以前以 root 建在服務帳號家目錄裡）──
if [[ $EUID -eq 0 ]]; then
    old="$TMP/home"; mkdir -p "$old/.local/share/pnpm/store/v3" "$old/.cache/pnpm" "$TMP/build/home/.local/share/pnpm/store" "$TMP/other/share/pnpm"
    try() { ( BUILD_BASE="$TMP/build"; service_user() { echo jtx; }; getent() { echo "jtx:x:1:1::$old:/bin/sh"; }; drop_old_package_store ); }
    try; [[ ! -e "$old/.local/share/pnpm" && ! -e "$old/.cache/pnpm" && -d "$old/.local/share" ]] && ok "root 建的舊套件庫也刪得掉" || bad "舊套件庫還在"
    rm -rf "${old:?}/.local"; ln -s "$TMP/other" "$old/.local"; try; [[ -d "$TMP/other/share/pnpm" ]] && ok "家目錄裡的連結不會帶到別的地方刪" || bad "刪到連結指向的目錄"
fi

# ── 腳本裡不可以再出現的寫法 ──
code="$(grep -vE '^\s*(#|log |warn |echo )' "$SCRIPT" "$HERE/../frontend-package.sh" "$HERE/../tree-ownership.sh" -h)"
none() { if grep -nE -- "$2" <<<"$code" | grep -vE "${3:-^$}"; then bad "$1"; else ok "$1"; fi; }
none "程式目錄不再交給服務帳號" 'chown.*(JTIPAM|SVC)_(USER|GROUP)' 'ENV_FILE|_tmp_pw'
none "pip 一律由建置帳號執行" '\.venv/bin/pip' 'venv_run|-x "\$bd/\.venv/bin/pip"'
none "套件安裝與建置不在服務帳號的家目錄" 'HOME=/var/lib/jt-ipam'
none "pnpm 的安裝與建置由建置帳號執行" 'PNPM_BIN" (install|run)|CI=true' 'in_frontend_work'
none "git 不以其他帳號執行" '(as_user|sudo[^|:]*) git '
none "執行環境的 Python 不以 root 執行" '\.venv/bin/(python|alembic)' 'sudo|as_user|bash -c|set -a|readlink|JT_IPAM_PYTHON|-x "'
body="$(sed -n '/^cmd_upgrade() {/,/^}/p' "$SCRIPT")"
at() { grep -nF -m1 -- "$1" <<<"$body" | cut -d: -f1; }
(( $(at 'take_ownership "$ROOT"') < $(at 'repo_git "$ROOT"') )) && ok "升級：先收回程式目錄，才以 root 執行 git" || bad "順序不對"

# 整批換成變數時把定義那一行也換掉：set -u 之下升級第一步就停
self="$(grep -nP '(^\s*|;\s*|\blocal\s+)(\w+)="\$\{?\2\}?"(?!\w)' <<<"$code" || true)"
[[ -z "$self" ]] && ok "沒有變數拿自己當初始值" || bad "拿自己當初始值：$self"
lines="$(grep -E '^    local SVC_(USER|GROUP);' <<<"$body")"
got="$(bash -euo pipefail -c 'service_user() { echo nobody; }; die() { echo "die $*"; exit 1; }; f() { '"$lines"'
    echo "$SVC_USER:$SVC_GROUP"; }; f' 2>&1)"
eq "升級找得到服務帳號的群組" "$got" "nobody:$(id -gn nobody)"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
