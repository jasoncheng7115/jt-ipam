#!/usr/bin/env bash
# test-upgrade.sh — install the *previous* release in a throwaway container, then upgrade to
# the current one, the way a customer site does it.
#
# Why this is separate from test-fresh-install.sh: a fresh install and an upgrade exercise
# different code. `install` starts from nothing; `upgrade` starts from **a machine that is
# already running an older version** — it has to pull, notice new OS packages, run migrations
# against real data, rebuild the frontend, and restart without losing the instance. Nothing in
# the fresh-install path touches any of that, so a release can pass that gate and still break
# every existing customer.
#
# This is a release gate. See TEST_CHECKLIST.md section 5b.
#
# Usage:  scripts/test-upgrade.sh [v0.6.15] [debian:12]
#         (first argument is the tag to install first; defaults to the previous tag)
# Mirror: APT_MIRROR=ftp.tw.debian.org 讓容器裡的 apt 改走指定的 Debian 鏡像站。deb.debian.org
#         慢的時候（2026-09-24 實測 59 KB/s），PID 1 裝 systemd 就會超過等待時間而回報
#         「systemd never came up」—— 看起來像 systemd 壞了，其實是 apt 還在下載。
#         PIP_MIRROR=https://<index>/simple 同理換 PyPI（files.pythonhosted.org 同一天也只有 50 KB/s）。
#         兩者只影響這個拋棄式容器，不影響發佈內容與客戶安裝。
# Needs:  docker, and network access to the public repository.
#
# The container runs systemd (privileged + host cgroups) because the upgrade restarts real
# units — a rebuild that succeeds while the service fails to come back is the failure that
# matters here, and only systemd can show it.

set -euo pipefail

FROM_REF="${1:-}"
IMAGE="${2:-debian:12}"
REPO="${JT_IPAM_REPO:-https://github.com/jasoncheng7115/jt-ipam.git}"
# 名稱帶起點版本：同一台機器可以同時從好幾個舊版各跑一次
NAME="jt-upgrade-test-$(echo "$IMAGE-${FROM_REF:-prev}" | tr -c 'a-z0-9\n' '-')"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FAILED=0

say()  { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
pass() { printf '  \033[1;32mPASS\033[0m %s\n' "$*"; }
fail() { printf '  \033[1;31mFAIL\033[0m %s\n' "$*"; FAILED=$((FAILED + 1)); }
UNVERIFIED=0
skip() { printf '  \033[1;33mUNVERIFIED\033[0m %s\n' "$*"; UNVERIFIED=$((UNVERIFIED + 1)); }
dex()  { docker exec "$NAME" "$@"; }

command -v docker >/dev/null || { echo "docker is required"; exit 1; }

# 要升到的版本（工作樹目前的版本）
TO_VER="$(grep -m1 '"version"' "$ROOT/frontend/package.json" | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/')"

# 沒有指定起點就用「公開 repo 上、比目前版本舊的最後一個 tag」——
# 升級要從**別人手上真的在跑的那一版**開始，不是從隨便一個提交。
if [[ -z "$FROM_REF" ]]; then
    FROM_REF="$(git -C "$ROOT" tag --sort=-v:refname | grep -v "^v${TO_VER}$" | head -1)"
fi
[[ -n "$FROM_REF" ]] || { echo "cannot work out which version to start from"; exit 1; }

say "Upgrade path under test: $FROM_REF  →  v$TO_VER  (on $IMAGE)"

# 本機路徑當 origin：**關卡要測的是即將發出去的那份，不是已經發出去的那份**。
# 預設指向公開 repo 會讓 `upgrade` 拉到上一個released 版本，等於把剛修好的東西測不到。
MOUNT_ARGS=()
if [[ -d "$REPO" ]]; then
    MOUNT_ARGS=(-v "$(cd "$REPO" && pwd):/srv/jt-ipam-origin:ro")
    CLONE_URL="file:///srv/jt-ipam-origin"
    say "Origin: local repository $REPO (mounted read-only)"
else
    CLONE_URL="$REPO"
fi

say "Starting a clean $IMAGE with systemd"
docker rm -f -v "$NAME" >/dev/null 2>&1 || true
docker run -d --name "$NAME" --privileged --cgroupns=host \
    -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run --tmpfs /run/lock \
    "${MOUNT_ARGS[@]}" \
    -e DEBIAN_FRONTEND=noninteractive -e APT_MIRROR="${APT_MIRROR:-}" \
    -e PIP_MIRROR="${PIP_MIRROR:-}" "$IMAGE" \
    sh -c 'if [ -n "$PIP_MIRROR" ]; then
             # 寫全域設定：安裝腳本用 sudo -u jtipam 跑 pip，環境變數會被 sudo 清掉
             printf "[global]\nindex-url = %s\n" "$PIP_MIRROR" > /etc/pip.conf; fi
           if [ -n "$APT_MIRROR" ]; then
             # 只換主套件庫；debian-security 多數鏡像站沒有，維持官方來源
             sed -i -e "s#//deb.debian.org/debian\$#//$APT_MIRROR/debian#" \
               -e "s#//deb.debian.org/debian #//$APT_MIRROR/debian #" \
               /etc/apt/sources.list.d/*.sources /etc/apt/sources.list 2>/dev/null; fi
           apt-get update -qq && apt-get install -y -qq systemd systemd-sysv \
           ca-certificates curl git >/dev/null && exec /sbin/init' >/dev/null
state=""
# PID 1 先裝 systemd 再變成 systemd，所以這裡等的其實是**容器裡的 apt**。
# 原本給 90 次（180 秒）—— 在網路慢的建置機上 apt 光下載就要好幾分鐘，關卡會回
# 「systemd never came up」，看起來像 systemd 壞了，其實只是還沒裝完。
# 可用 SYSTEMD_WAIT_TRIES 覆寫。
for _ in $(seq "${SYSTEMD_WAIT_TRIES:-450}"); do
    state=$(dex systemctl is-system-running 2>/dev/null || true)
    [[ "$state" == running || "$state" == degraded ]] && break
    sleep 2
done
[[ "$state" == running || "$state" == degraded ]] || { fail "systemd never came up"; exit 1; }
pass "systemd is up ($state)"

# 很舊的安裝程式（0.4.x）要求系統先有 gpg 與 sudo；後來的版本自己會裝，所以只替 0.x 補，新版缺套件才看得出來
case "$FROM_REF" in v0.*) dex sh -c '{ command -v gpg && command -v sudo; } >/dev/null || ! command -v apt-get >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq gnupg sudo' >/dev/null 2>&1 || true ;; esac

say "Cloning the repository at $FROM_REF (what an existing site has)"
# 刻意建成一般分支而不是 detached HEAD：升級走 `git pull --ff-only`，
# detached HEAD 下那個指令根本不成立，測起來就不是客戶的情境。
# 掛進來的來源是唯讀、且擁有者與容器內的 root 對不上 → git 會擋「dubious ownership」。
# 非 bare 的 repo git 檢查的是 `<path>/.git`，光加 `<path>` 不夠（加了還是會被擋，
# 而且錯誤訊息只出現在 clone 那一步，看起來像連不到 remote）。兩個都加。
# 用 --system：升級是以服務帳號（jtipam）跑 git pull，只設 root 的 --global 時 pull 會失敗，
# 腳本接著退回 clone 當下的 origin/main —— 關卡照樣全 PASS，測的卻是舊的提交。
dex git config --system --add safe.directory /srv/jt-ipam-origin 2>/dev/null || true
dex git config --system --add safe.directory /srv/jt-ipam-origin/.git 2>/dev/null || true
dex git clone -q "$CLONE_URL" /opt/jt-ipam
dex git -C /opt/jt-ipam checkout -q -B main "$FROM_REF"
dex git -C /opt/jt-ipam branch -q --set-upstream-to=origin/main main
installed_ref="$(dex git -C /opt/jt-ipam describe --tags --always)"
pass "checked out $installed_ref"

say "Installing $FROM_REF (this is the site's starting state)"
if dex env DEBIAN_FRONTEND=noninteractive bash /opt/jt-ipam/scripts/jt-ipam.sh install \
        >/tmp/$NAME.install.log 2>&1; then
    pass "install exited 0"
# 0.4.x 的安裝程式有兩個老毛病，再執行就過：找 Python 時 grep -q 遇上 pipefail 偶爾誤判沒有；最後只 reload 沒啟動的 nginx
elif [[ "$FROM_REF" == v0.4.* ]] && { ok=; for _ in 1 2 3; do dex systemctl start nginx >/dev/null 2>&1 || true
        dex env DEBIAN_FRONTEND=noninteractive bash /opt/jt-ipam/scripts/jt-ipam.sh install >/tmp/$NAME.install.log 2>&1 && ok=1 && break; done; [[ -n "$ok" ]]; }; then
    pass "install exited 0 (after another try)"
else
    fail "install of $FROM_REF failed -- last 40 lines:"; tail -40 "/tmp/$NAME.install.log"
    echo "Container kept as '$NAME'"; exit 1
fi

before_ver="$(dex sh -c "grep -m1 '\"version\"' /opt/jt-ipam/frontend/package.json" | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/')"
before_node="$(dex node -v 2>/dev/null || echo none)"
pass "site is running $before_ver (Node.js $before_node)"

say "Leaving a row behind, so the migration has real data to move"
dex bash -c 'set -a; . /etc/jt-ipam/backend.env; set +a;
  PGPASSWORD="$POSTGRES_PASSWORD" psql -h "${POSTGRES_HOST:-127.0.0.1}" -U "$POSTGRES_USER" \
    -d "$POSTGRES_DB" -qAtc "INSERT INTO sections (id, name, description, created_at, updated_at)
       VALUES (gen_random_uuid(), '\''upgrade-probe'\'', '\''written before the upgrade'\'', now(), now());"' \
  >/dev/null 2>&1 && pass "probe row written" || fail "could not write the probe row"

# 交接包 physical-v1.2 UPGRADE.md 的固定案例：2 配電盤、3 迴路、9 插座、8 纜線、跨機房、雙電源、
# 正背面同一 U、空線標、已除役線。升級要逐筆比對這些資料，所以先在「上一版」建好。
# fixture 在新版的 repo 裡（掛進來的 /srv/jt-ipam-origin）；沒有掛載（從遠端 clone）就略過。
FIXTURE=/srv/jt-ipam-origin/scripts/upgrade-fixture.sql
# 固定案例用到配線架（0097）與電源埠；更舊的版本沒有這些資料表，只驗升級本身
OLD_REV="$(dex bash -c 'ls /opt/jt-ipam/backend/alembic/versions | grep -oE "^[0-9]{4}" | sort | tail -1' 2>/dev/null || echo 9999)"
if (( 10#$OLD_REV < 97 )); then
  skip "physical fixture: the schema of $FROM_REF ($OLD_REV) is older than the tables it needs"
elif dex test -r "$FIXTURE"; then
  say "Loading the physical fixture into the old version"
  dex bash -c 'set -a; . /etc/jt-ipam/backend.env; set +a;
    PGPASSWORD="$POSTGRES_PASSWORD" psql -v ON_ERROR_STOP=1 -h "${POSTGRES_HOST:-127.0.0.1}" -U "$POSTGRES_USER" \
      -d "$POSTGRES_DB" -q -f '"$FIXTURE" >/tmp/$NAME.fixture.log 2>&1 \
    && pass "physical fixture loaded" || { fail "could not load the fixture"; tail -20 /tmp/$NAME.fixture.log; }
fi

say "Running scripts/jt-ipam.sh upgrade (the part an existing site does)"
if dex env DEBIAN_FRONTEND=noninteractive bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade \
        >/tmp/$NAME.upgrade.log 2>&1; then
    pass "upgrade exited 0"
# 0.4.x 的升級腳本不會換 Node，停在建置網頁；那時程式已經是新的，再執行一次就由新腳本做完（客戶也是這樣做）
elif [[ "$FROM_REF" == v0.4.* ]] && dex env DEBIAN_FRONTEND=noninteractive bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade \
        >/tmp/$NAME.upgrade.log 2>&1; then
    pass "upgrade exited 0 (second run, by the script of the new version)"
else
    fail "upgrade failed -- last 60 lines:"; tail -60 "/tmp/$NAME.upgrade.log"
fi

say "Checking the result the way the site's admin would"
# 升到的必須是來源目前的 main：沒拉到新程式時，後面的檢查全部會通過，但什麼都沒測到。
want="$(dex git ls-remote "$CLONE_URL" refs/heads/main 2>/dev/null | cut -f1)"
got="$(dex git -c safe.directory=/opt/jt-ipam -C /opt/jt-ipam rev-parse HEAD 2>/dev/null || true)"
if [[ -n "$want" && "$want" == "$got" ]]; then
    pass "upgraded to the tip of origin/main (${got:0:8})"
else
    fail "upgraded to ${got:0:8}, but origin/main is ${want:0:8} -- the new code was not tested"
fi
db_rev="$(dex su postgres -c "psql -d jt_ipam -Atc 'select version_num from alembic_version'" 2>/dev/null || true)"
echo "  database revision: ${db_rev:-unknown}"


# 逐筆核對（UPGRADE.md P0）：升級腳本要跑過、要通過，報告只給授權的人看（0600）
if grep -q "Upgrade data check passed" "/tmp/$NAME.upgrade.log"; then
  pass "upgrade data check passed (every record compared by id and field)"
  grep -E "^\s+\[(OK |ERR|pre)\]" "/tmp/$NAME.upgrade.log" | sed 's/^/        /'
else
  fail "upgrade data check did not pass -- see the upgrade log"
  grep -E "upgrade data check|\[ERR\]|RESULT" "/tmp/$NAME.upgrade.log" | tail -20
fi
rep_mode="$(dex sh -c 'stat -c %a /var/lib/jt-ipam/upgrade-checks/*/report.json 2>/dev/null | tail -1')"
[[ "$rep_mode" == "600" ]] && pass "check report is private (0600)" || fail "check report mode is '${rep_mode:-missing}', expected 600"

after_ver="$(dex sh -c "grep -m1 '\"version\"' /opt/jt-ipam/frontend/package.json" | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/')"
if [[ "$after_ver" == "$TO_VER" ]]; then
    pass "version moved $before_ver -> $after_ver"
else
    fail "version is $after_ver, expected $TO_VER"
fi

# 版本字串是在**進程啟動時**讀進記憶體的：只 rebuild 前端會讓版本資訊頁落後。
running_ver="$(dex sh -c 'grep -m1 __version__ /opt/jt-ipam/backend/app/version.py' | sed -E 's/.*"([^"]+)".*/\1/')"
[[ "$running_ver" == "$TO_VER" ]] && pass "backend version.py at $running_ver" \
                                  || fail "backend version.py is $running_ver, expected $TO_VER"

if dex systemctl is-active --quiet jt-ipam-backend; then
    pass "jt-ipam-backend came back up"
else
    fail "jt-ipam-backend is not running after the upgrade"
    dex journalctl -u jt-ipam-backend -n 30 --no-pager || true
fi

# 建置前端用的 Node.js：升級要自己把舊版（v0.6.61 以前裝的是 NodeSource 20）換成 "engines" 要求的版本
want_node="$(grep -oP '"node":\s*">=\K[0-9]+' "$ROOT/frontend/package.json" || echo 22)"
after_node="$(dex node -v 2>/dev/null || echo none)"
nmaj="${after_node#v}"; nmaj="${nmaj%%.*}"
if [[ "$nmaj" =~ ^[0-9]+$ ]] && (( nmaj >= want_node )); then
    pass "Node.js $before_node -> $after_node (the frontend build needs >= $want_node)"
else
    fail "Node.js is $after_node after the upgrade (was $before_node); the frontend build needs >= $want_node"
fi

code="$(dex curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1/api/v1/system/version || true)"
[[ "$code" == 401 || "$code" == 200 ]] && pass "answers over HTTPS (HTTP $code)" \
                                       || fail "no answer over HTTPS (HTTP ${code:-none})"

UI_URL="https://127.0.0.1"
# 畫面本身也要送得出來：API 有回應只證明後端活著；nginx 送的 dist 可能根本沒建、或 index.html 指到不存在的檔案
page="$(dex curl -sk --max-time 15 "${UI_URL}/" 2>/dev/null || true)"
asset="$(grep -oP 'src="\K/assets/[^"]+\.js' <<<"$page" | head -1 || true)"
acode="000"
[[ -n "$asset" ]] && acode="$(dex curl -sk -o /dev/null -w '%{http_code}' --max-time 15 "${UI_URL}${asset}" 2>/dev/null || echo 000)"
if [[ "${page,,}" == *"<!doctype html"* && "$acode" == 200 ]]; then
    pass "UI page and its script bundle are served (${UI_URL}${asset})"
else
    fail "UI is not served end to end (page: ${#page} bytes, bundle '${asset:-none}' HTTP $acode)"
fi

# 資料要還在 —— 升級把資料弄丟是最糟的失敗，而它不會讓任何指令回非零。
probe="$(dex bash -c 'set -a; . /etc/jt-ipam/backend.env; set +a;
  PGPASSWORD="$POSTGRES_PASSWORD" psql -h "${POSTGRES_HOST:-127.0.0.1}" -U "$POSTGRES_USER" \
    -d "$POSTGRES_DB" -qAtc "SELECT count(*) FROM sections WHERE name = '\''upgrade-probe'\'';"' \
  2>/dev/null || echo 0)"
[[ "$probe" == 1 ]] && pass "the row written before the upgrade is still there" \
                    || fail "the pre-upgrade row is gone (found $probe)"

# Sunshine gateway (optional, off until an administrator turns it on): a host that can reach GitHub
# must end up with it running, answering to the backend, and reachable on loopback only -- it holds
# the pairing keys of the PCs.
if dex bash -c 'sudo -u jtipam bash -c "cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.sunshine_gateway check"' \
        >"/tmp/$NAME.sunshine.log" 2>&1; then
    pass "Sunshine gateway $(dex cat /opt/jt-ipam-sunshine-gateway/VERSION 2>/dev/null) is running on 127.0.0.1:18111"
else
    fail "Sunshine gateway is not usable: $(tail -1 "/tmp/$NAME.sunshine.log")"
    grep -A2 'Sunshine gateway' "/tmp/$NAME.upgrade.log" | head -6 || true
    dex journalctl -u jt-ipam-sunshine-gateway -n 25 --no-pager || true
fi
ext=$(dex sh -c "hostname -I | awk '{print \$1}'" 2>/dev/null || true)
if [[ -n "$ext" ]] && dex bash -c "exec 3<>/dev/tcp/$ext/18111" 2>/dev/null; then
    fail "the Sunshine gateway answers on $ext:18111 -- it must listen on 127.0.0.1 only"
else
    pass "Sunshine gateway does not answer on the container address ($ext)"
fi
sperm=$(dex stat -c '%U:%G %a' /etc/jt-ipam/sunshine-gateway.secret 2>/dev/null || echo missing)
[[ "$sperm" == "root:jtipam 640" ]] && pass "Sunshine gateway secret is private ($sperm)" || fail "Sunshine gateway secret is $sperm"
# what the service writes to must belong to the account it runs as, also when the checkout belongs to root (0.4.x)
bad_own=$(dex sh -c "stat -c '%U %n' /var/lib/jt-ipam /var/lib/jt-ipam/uploads /var/lib/jt-ipam/uploads/floorplans /var/lib/jt-ipam/tls-apply | grep -v '^jtipam '" 2>&1 || true)
[[ -z "$bad_own" ]] && pass "the folders the service writes to belong to it" || fail "folders the service cannot write to: $bad_own"

# the upgrade runs as root from the program directory: the service account must not be able to change anything there
bad=$(dex sh -c "find /opt/jt-ipam/ \\( ! -user root -o -type f -perm /022 -o -type d -perm /022 \\) | head -5" 2>&1 || true)
[[ -z "$bad" ]] && pass "the program directory belongs to root alone" || fail "others can change the program directory: $bad"
if dex runuser -u jtipam -- sh -c 'for p in /opt/jt-ipam /opt/jt-ipam/scripts/jt-ipam.sh /opt/jt-ipam/backend/.venv/bin/pip /opt/jt-ipam/frontend/dist/index.html; do [ -r "$p" ] && [ ! -w "$p" ] || { echo "$p"; exit 1; }; done'; then
    pass "the service account can read the program and change nothing in it"
else fail "the service account can change the program, or cannot read it"; fi
[[ "$(dex sh -c 'stat -c %U /var/lib/jt-ipam-build /var/lib/jt-ipam-build/home; pgrep -u jtipam-build | wc -l; ls -d /var/lib/jt-ipam-build/work.* 2>/dev/null' | tr '\n' ' ')" == "root jtipam-build 0 " ]] \
    && pass "the build account has its own work area, and nothing of it is left running" || fail "the work area of the build account is not as expected"

# 參考資料排程（GeoIP／OUI／Recog）：舊版站台從來沒有這三個 timer —— upgrade 要補上，而且每支都要真的跑成功
for unit in jt-ipam-geoip-refresh jt-ipam-oui-refresh jt-ipam-recog-refresh jt-ipam-device-library-refresh; do
    if ! dex systemctl is-enabled --quiet "$unit.timer" 2>/dev/null; then
        fail "$unit.timer is not enabled"
        continue
    fi
    dex systemctl start "$unit.service" >/dev/null 2>&1 || true
    for _ in $(seq 150); do
        dex systemctl is-active --quiet "$unit.service" || break
        sleep 2
    done
    result=$(dex systemctl show -p Result --value "$unit.service" 2>/dev/null || echo unknown)
    if [[ "$result" == success ]]; then
        pass "$unit ran successfully"
    else
        # GitHub 未登入時同一個對外位址一小時只能問 60 次，同時跑好幾套關卡會用完：這是環境限制不是產品問題，
        # 記成「未驗證」；同一版至少要有一套真的通過這項（TEST_CHECKLIST 5b）
        log="$(dex journalctl -u "$unit" -n 25 --no-pager 2>/dev/null || true)"
        if grep -q 'request limit reached' <<<"$log"; then
            skip "$unit: GitHub request limit reached on this network"
        else
            fail "$unit Result=$result"; printf '%s\n' "$log"
        fi
    fi
done
# Recog is optional, but a host that can reach GitHub must end up with it installed
if dex bash -c 'sudo -u jtipam bash -c "cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.recog status"' \
        >"/tmp/$NAME.recog.log" 2>&1; then
    pass "Recog fingerprint database: $(tr '\t' ' ' <"/tmp/$NAME.recog.log" | head -1)"
else
    fail "Recog fingerprint database is not installed: $(head -3 "/tmp/$NAME.recog.log")"
fi
# ...and it must be the upgrade itself that installed it: a later timer run covering for a failed
# download hid a real race here once (2026-09-29, duplicate key on recog_databases)
if grep -q 'Recog fingerprint database was not installed' "/tmp/$NAME.upgrade.log" 2>/dev/null; then
    fail "upgrade failed to install Recog by itself:"; grep -A1 'Recog fingerprint database was not installed' "/tmp/$NAME.upgrade.log" | head -4
else
    pass "upgrade installed Recog without warnings"
fi
# The device model library ships with jt-ipam: every host must have it, online or not
if dex bash -c 'sudo -u jtipam bash -c "cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.device_library status"' \
        >"/tmp/$NAME.devlib.log" 2>&1; then
    pass "Device model library: $(tr '\t' ' ' <"/tmp/$NAME.devlib.log" | head -1)"
else
    fail "Device model library is not installed: $(head -3 "/tmp/$NAME.devlib.log")"
fi
if grep -q 'Device model library was not imported' "/tmp/$NAME.upgrade.log" 2>/dev/null; then
    fail "upgrade failed to import the device model library by itself"
else
    pass "upgrade imported the device model library without warnings"
fi

if dex bash /opt/jt-ipam/scripts/jt-ipam.sh doctor >/tmp/$NAME.doctor.log 2>&1; then
    pass "doctor reports a healthy install"
else
    fail "doctor is unhappy after the upgrade:"; tail -30 "/tmp/$NAME.doctor.log"
fi

if dex test -e /var/lib/jt-ipam/.local/share/pnpm; then
    fail "the package store in the home of the service account is still there"
else
    pass "the old package store is gone"
fi

# ── 網路不開放 npm registry 的站台（2026-12-31 客戶實例）──
# 擋掉 registry、清掉主機上現有的套件，從前一個提交再升級一次。
say "Upgrading again on a network that does not allow the npm registry"
serving() { [[ "$(dex curl -sk -o /dev/null -w '%{http_code}' --max-time 20 https://127.0.0.1/api/v1/system/version || true)" =~ ^(200|401)$ ]]; }
dex sh -c 'printf "0.0.0.0 registry.npmjs.org\n:: registry.npmjs.org\n" >> /etc/hosts; mkdir -p /srv/fe/v'"$TO_VER"'
           cd /opt/jt-ipam && bash scripts/frontend-package.sh pack '"$TO_VER"' /srv/fe/v'"$TO_VER"'
           rm -rf frontend/node_modules /var/lib/jt-ipam-build/home/.local /var/lib/jt-ipam-build/home/.cache' || fail "could not prepare the blocked network"
# a secret that an earlier upgrade left to root alone is handed back by the next one, with its contents
key_was="$(dex sh -c 'chown root:root /etc/jt-ipam/sunshine-gateway.secret 2>/dev/null; cat /etc/jt-ipam/sunshine-gateway.secret 2>/dev/null')"
back="$(dex sh -c 'git -C /opt/jt-ipam reset -q --hard HEAD~1 && git -C /opt/jt-ipam rev-parse HEAD')"
if dex env DEBIAN_FRONTEND=noninteractive JT_IPAM_RELEASE_BASE=file:///srv/none bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade \
        >/tmp/$NAME.blocked.log 2>&1; then
    fail "npm and GitHub both blocked: the upgrade should have stopped"
else
    if grep -q 'registry.npmjs.org' /tmp/$NAME.blocked.log && grep -q -- '--frontend-tarball' /tmp/$NAME.blocked.log && ! grep -q '    at ' /tmp/$NAME.blocked.log; then
        pass "npm and GitHub both blocked: stops with an explanation"
    else fail "npm and GitHub both blocked: no usable explanation:"; tail -40 /tmp/$NAME.blocked.log; fi
    if ! grep -q 'Stopping writes' /tmp/$NAME.blocked.log && serving; then pass "the site kept running"; else fail "the site was stopped"; fi
    [[ "$(dex git -c safe.directory=/opt/jt-ipam -C /opt/jt-ipam rev-parse HEAD)" == "$back" ]] \
        && pass "the source is back at the version that is running" || fail "the source was left at the new version"
fi
if dex env DEBIAN_FRONTEND=noninteractive JT_IPAM_RELEASE_BASE=file:///srv/fe bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade \
        >/tmp/$NAME.prebuilt.log 2>&1 && grep -q 'Using the prebuilt web UI' /tmp/$NAME.prebuilt.log; then
    pass "only npm blocked: upgraded with the prebuilt web UI"
    serving && [[ "$(dex curl -sk https://127.0.0.1/version.json)" == *"\"$TO_VER\""* ]] && pass "the site answers and serves the new web UI" || fail "the site does not answer after the prebuilt upgrade"
else
    fail "only npm blocked: upgrade failed -- last 40 lines:"; tail -40 /tmp/$NAME.prebuilt.log
fi

if [[ -n "$key_was" ]]; then
    [[ "$(dex stat -c '%U:%G %a' /etc/jt-ipam/sunshine-gateway.secret)" == "root:jtipam 640" && "$(dex cat /etc/jt-ipam/sunshine-gateway.secret)" == "$key_was" ]] \
        && pass "a Sunshine secret that belonged to root alone is readable again, unchanged" || fail "the Sunshine secret still belongs to root alone, or was replaced"
fi

say "Result"
if [[ $FAILED -eq 0 ]]; then
    printf '\033[1;32mUpgrade %s -> v%s on %s is clean.\033[0m\n' "$FROM_REF" "$TO_VER" "$IMAGE"
else
    printf '\033[1;31m%d check(s) failed.\033[0m\n' "$FAILED"
fi
if (( UNVERIFIED > 0 )); then echo "$UNVERIFIED check(s) not verified here: they must pass on another system before a release."; fi
echo "Container kept as '$NAME' for inspection: docker exec -it $NAME bash"
echo "Remove it with: docker rm -f -v $NAME"
exit $((FAILED > 0))
