#!/usr/bin/env bash
# test-install-scenarios.sh — fresh installs that start from host states customers actually had.
#
# Every one of these passed the plain fresh-install gate and still failed on a customer's machine, because
# a throwaway container is "too clean" (it has IPv6 on lo, a valid locale, a PostgreSQL cluster when the
# package installs one). Each scenario recreates one such state with PRE_INSTALL, then runs the normal
# test-fresh-install.sh checks. Release gate: TEST_CHECKLIST 5b.
#
#   pg-no-cluster   PostgreSQL packages present, no cluster (psql: ".s.PGSQL.5432: No such file", 2026-12-04)
#   no-ipv6         IPv6 off (Redis "bind ::1" refused to start, 2026-12-07)
#   bad-locale      default LANG names a locale never generated: only zh_TW.UTF-8 generated, LANG=en_US.UTF-8
#                   (Redis 8 "Failed to configure LOCALE for invalid locale name", 2026-12-07)
#
# Usage: scripts/test-install-scenarios.sh [image] [scenario ...]     (default ubuntu:26.04, all scenarios)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${1:-ubuntu:26.04}"; shift || true
ALL=(pg-no-cluster no-ipv6 bad-locale)
SCEN=("$@"); [[ ${#SCEN[@]} -eq 0 ]] && SCEN=("${ALL[@]}")

pre_for() {
    case "$1" in
        pg-no-cluster)
            echo 'apt-get update -qq && apt-get install -y -qq postgresql >/dev/null && for c in $(pg_lsclusters -h | awk "{print \$1\"/\"\$2}"); do pg_dropcluster --stop ${c%/*} ${c#*/}; done; pg_lsclusters' ;;
        no-ipv6)
            echo 'sysctl -w net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1 net.ipv6.conf.lo.disable_ipv6=1' ;;
        bad-locale)
            echo 'apt-get update -qq && apt-get install -y -qq locales >/dev/null && locale-gen zh_TW.UTF-8 && printf "LANG=\"en_US.UTF-8\"\nLC_CTYPE=\"zh_TW.UTF-8\"\nLC_TIME=\"en_US.UTF-8\"\n" > /etc/default/locale && { [ /etc/locale.conf -ef /etc/default/locale ] || cp /etc/default/locale /etc/locale.conf; } && systemctl daemon-reexec && sleep 2 && systemctl show-environment | grep -E "^(LANG|LC_)"' ;;
        *) return 1 ;;
    esac
}

rc_all=0
for s in "${SCEN[@]}"; do
    pre="$(pre_for "$s")" || { echo "unknown scenario: $s (known: ${ALL[*]})" >&2; exit 2; }
    name="jt-scen-$s-$(echo "$IMAGE" | tr -c 'a-z0-9' '-')"
    echo "===== scenario $s on $IMAGE"
    NAME="$name" PRE_INSTALL="$pre" bash "$ROOT/scripts/test-fresh-install.sh" "$IMAGE"
    rc=$?
    echo "===== scenario $s: exit=$rc"
    [[ $rc -eq 0 ]] || rc_all=1
    docker rm -f -v "$name" >/dev/null 2>&1 || true
done
exit $rc_all
