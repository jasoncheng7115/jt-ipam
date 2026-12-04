#!/usr/bin/env bash
# =============================================================================
# 安裝時 PostgreSQL 真的在 5432 接受連線（不做任何真實安裝；不需 root；不碰系統）
#
# 客戶 2026-12-04 在 Ubuntu 26.04 重跑 install：`systemctl enable --now postgresql` 成功，下一行 psql 卻是
# 「/var/run/postgresql/.s.PGSQL.5432: No such file or directory」。Debian / Ubuntu 的 postgresql.service
# 只是個空殼（ExecStart=/bin/true），它成功不代表任何叢集在跑。ensure_pg_ready 要處理：
#   1. 這個版本沒有叢集 → 建立（C.UTF-8，伺服器上不一定有使用者的語系）
#   2. 叢集停著 → 明確啟動 postgresql@<版本>-main
#   3. 叢集被分到 5433（5432 被別的叢集佔著）→ 直接講是誰佔著，不要讓 psql 報「找不到 socket」
#   4. 一直沒就緒 → 停下來並印出叢集清單與日誌
# 這裡 source 腳本、用 shell 函式取代 pg_lsclusters / systemctl / pg_isready 等指令。
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }

echo "== ensure_pg_ready =="

# 情境：$1＝pg_lsclusters 的輸出，$2＝幾次 pg_isready 之後就緒（0＝永遠不會）
scenario() {
    ( set +e
      # shellcheck disable=SC1090
      source "$SCRIPT" >/dev/null 2>&1
      trap - EXIT
      CLUSTERS="$1"; READY_AFTER="$2"; CALLS=0
      OS_FAMILY=debian
      pg_lsclusters() { printf '%s\n' "$CLUSTERS"; }
      pg_createcluster() { echo "CALL pg_createcluster $*"; CLUSTERS="18 main 5432 down postgres /var/lib/postgresql/18/main x"; }
      systemctl() { echo "CALL systemctl $*"; }
      pg_isready() { CALLS=$((CALLS+1)); [[ "$READY_AFTER" -gt 0 && "$CALLS" -ge "$READY_AFTER" ]]; }
      journalctl() { echo "JOURNAL: could not bind IPv4 address"; }
      sleep() { :; }
      ensure_pg_ready 18
      echo "RC=$?" ) 2>&1
}

out="$(scenario "" 1 || true)"
grep -q "CALL pg_createcluster --locale=C.UTF-8 18 main" <<<"$out" && ok "沒有叢集 → 用 C.UTF-8 建立" || bad "沒有叢集時沒建立：$out"
grep -q "CALL systemctl start postgresql@18-main" <<<"$out" && ok "建立後啟動 postgresql@18-main" || bad "建立後沒啟動：$out"
grep -q "RC=0" <<<"$out" && ok "就緒後繼續" || bad "應該成功：$out"

out="$(scenario "18 main 5432 down postgres /var/lib/postgresql/18/main x" 3 || true)"
grep -q "CALL systemctl start postgresql@18-main" <<<"$out" && ok "叢集停著 → 明確啟動" || bad "停著的叢集沒啟動：$out"
! grep -q "pg_createcluster" <<<"$out" && ok "已有叢集不重建" || bad "不該重建叢集：$out"
grep -q "RC=0" <<<"$out" && ok "啟動中等到就緒" || bad "應該等到就緒：$out"

out="$(scenario "18 main 5432 online postgres /var/lib/postgresql/18/main x" 1 || true)"
! grep -q "CALL systemctl start" <<<"$out" && ok "已經在跑就不動它" || bad "在跑的叢集不該再啟動：$out"

out="$(scenario $'16 main 5432 down postgres /var/lib/postgresql/16/main x\n18 main 5433 online postgres /var/lib/postgresql/18/main x' 1 || true)"
grep -q "FATAL" <<<"$out" && grep -q "5433" <<<"$out" && grep -q "16/main" <<<"$out" \
    && ok "被分到 5433 → 停下來並指出 16/main 佔著 5432" || bad "5433 的情況沒講清楚：$out"
! grep -q "RC=0" <<<"$out" && ok "5433 不會假裝成功" || bad "5433 不該成功：$out"

out="$(scenario "18 main 5432 down postgres /var/lib/postgresql/18/main x" 0 || true)"
grep -q "FATAL" <<<"$out" && grep -q "could not bind" <<<"$out" && grep -q "18 main" <<<"$out" \
    && ok "一直沒就緒 → 停下來並印出叢集清單與日誌" || bad "沒就緒時應印出診斷：$out"

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
