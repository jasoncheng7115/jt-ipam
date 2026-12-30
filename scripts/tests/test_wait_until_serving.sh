#!/usr/bin/env bash
# 升級後等後端起來：主機很忙時後端啟動可能超過 90 秒，服務還在跑就要繼續等，停掉了才馬上報錯（2026-12-29）
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
eval "$(sed -n '/^wait_until_serving() {/,/^}/p' "$ROOT/scripts/jt-ipam.sh")"
FAILS=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: want $2, got $3"; FAILS=$((FAILS + 1)); fi; }
# 假的時鐘與假的服務：curl 第 READY 次才答得出來
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
curl() { local n; n=$(( $(cat "$T/n") + 1 )); echo "$n" > "$T/n"; if (( n >= READY )); then printf '%s' "$CODE"; else printf 000; return 7; fi; }
sleep() { :; }
log() { echo "$*" >> "$T/log"; }
systemctl() { local n; n="$(cat "$T/n")"; (( n < DIES )); }
run() { READY=$1; DIES=$2; CODE=${3:-401}; shift 3; echo 0 > "$T/n"; : > "$T/log"; wait_until_serving https://x "$@"; echo $?; }

check "quick start" 0 "$(run 3 9999 401 90 svc)"
check "slow start past 90 s keeps waiting while the service runs" 0 "$(run 70 9999 401 90 svc)"
check "says so once" 1 "$(run 70 9999 401 90 svc >/dev/null; grep -c 'still starting' "$T/log")"
check "service stopped: fails" 1 "$(run 9999 50 401 90 svc)"
check "service stopped: no long wait" yes "$(run 9999 50 401 90 svc >/dev/null; (( $(cat "$T/n") < 60 )) && echo yes || echo no)"
check "never answers: gives up after 5 minutes" 1 "$(run 99999 99999 401 90 svc)"
check "gave up at about 150 tries" yes "$(run 99999 99999 401 90 svc >/dev/null; n=$(cat "$T/n"); (( n >= 145 && n <= 155 )) && echo yes || echo no)"
check "502 is not an answer" 1 "$(run 1 9999 502 90 svc)"
check "without a service name the time limit stays" 1 "$(run 70 9999 401 90)"
(( FAILS == 0 )) || { echo "$FAILS failed"; exit 1; }
echo "all passed"
