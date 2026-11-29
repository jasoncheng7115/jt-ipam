#!/usr/bin/env bash
# VyOS／OpenWrt 測試靶（見 README.md）。用法：bash run.sh up|down
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
DIR=${NS_TARGET_DIR:-/tmp/jt-router-targets}
VYOS_ISO_URL=${VYOS_ISO_URL:-$(curl -fsSL https://api.github.com/repos/vyos/vyos-nightly-build/releases?per_page=1 \
  | python3 -c 'import json,sys; r=json.load(sys.stdin)[0]; print(next(a["browser_download_url"] for a in r["assets"] if a["name"].endswith(".iso")))')}
OPENWRT_TAG=${OPENWRT_TAG:-x86-64-25.12.6}
VY=jtipam-vyos-test OW=jtipam-openwrt-test

down() { docker rm -f "$VY" "$OW" >/dev/null 2>&1 || true; echo "removed $VY $OW"; }
[ "${1:-}" = "down" ] && { down; exit 0; }
[ "${1:-}" = "up" ] || { echo "usage: $0 up|down"; exit 2; }
mkdir -p "$DIR"; chmod 700 "$DIR"

# ── VyOS ──
IMG="jtipam-vyos-test:$(basename "$VYOS_ISO_URL" .iso)"
if ! docker image inspect "$IMG" >/dev/null 2>&1; then
  curl -fsSL -o "$DIR/vyos.iso" "$VYOS_ISO_URL"
  mkdir -p "$DIR/iso" "$DIR/rootfs"
  mount -o loop,ro "$DIR/vyos.iso" "$DIR/iso"
  unsquashfs -q -f -d "$DIR/rootfs" "$DIR/iso/live/filesystem.squashfs" >/dev/null
  umount "$DIR/iso"
  tar -C "$DIR/rootfs" -c . | docker import - "$IMG" >/dev/null
  rm -rf "$DIR/rootfs" "$DIR/iso" "$DIR/vyos.iso"
fi
docker rm -f "$VY" >/dev/null 2>&1 || true
docker run -d --name "$VY" --privileged -v /lib/modules:/lib/modules:ro "$IMG" /sbin/init >/dev/null
for _ in $(seq 1 60); do
  st=$(docker exec "$VY" systemctl is-system-running 2>/dev/null || true)
  [ "$st" = running ] || [ "$st" = degraded ] && break; sleep 5
done
docker exec "$VY" sh -c 'echo "127.0.1.1 $(hostname)" >> /etc/hosts; make-ssl-cert generate-default-snakeoil --force-overwrite >/dev/null 2>&1'
KEY=$(openssl rand -hex 16); printf %s "$KEY" > "$DIR/vyos_api_key"
sed "s/__KEY__/$KEY/" "$HERE/vyos-setup.sh" > "$DIR/vyos-setup.sh"
docker cp "$DIR/vyos-setup.sh" "$VY:/tmp/setup.sh"; docker exec "$VY" chmod 755 /tmp/setup.sh
# 開機完成不代表設定服務好了：第一次 commit 可能失敗 → 等 vyos-configd，API 沒起來就再套一次
for _ in 1 2 3; do
  for _ in $(seq 1 30); do docker exec "$VY" systemctl is-active -q vyos-configd && break; sleep 2; done
  docker exec "$VY" su - vyos -s /bin/vbash -c /tmp/setup.sh >/dev/null 2>&1 || true
  docker exec "$VY" systemctl is-active -q vyos-http-api && break
  sleep 5
done
docker exec "$VY" systemctl is-active -q vyos-http-api || { echo "VyOS API did not start" >&2; exit 1; }
docker exec "$VY" systemctl restart nginx
VY_IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$VY")

# ── OpenWrt ──
docker rm -f "$OW" >/dev/null 2>&1 || true
docker run -d --name "$OW" --cap-add NET_ADMIN --cap-add NET_RAW "openwrt/rootfs:$OPENWRT_TAG" /sbin/init >/dev/null
sleep 8
read -r OW_CIDR OW_GW < <(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}/{{.IPPrefixLen}} {{.Gateway}}{{end}}' "$OW")
docker exec "$OW" sh -c "uci set network.lan.ipaddr='$OW_CIDR'; uci set network.lan.gateway='$OW_GW'; uci add_list network.lan.dns='1.1.1.1'; uci set network.lan.ip6assign=''; uci commit network; /etc/init.d/network restart" >/dev/null 2>&1
sleep 4
docker exec "$OW" sh -c 'apk update >/dev/null 2>&1; apk add luci >/dev/null 2>&1'
docker cp "$REPO/deploy/openwrt/jt-ipam.json" "$OW:/usr/share/rpcd/acl.d/jt-ipam.json"
RO=$(openssl rand -hex 10); printf %s "$RO" > "$DIR/openwrt_ro_pw"
docker exec "$OW" sh -c "
uci add firewall redirect >/dev/null; uci set firewall.@redirect[-1].name='Publish web'; uci set firewall.@redirect[-1].src=wan; uci set firewall.@redirect[-1].src_dport=8443; uci set firewall.@redirect[-1].dest=lan; uci set firewall.@redirect[-1].dest_ip=192.0.2.10; uci set firewall.@redirect[-1].dest_port=443; uci set firewall.@redirect[-1].proto=tcp; uci set firewall.@redirect[-1].target=DNAT
uci add firewall rule >/dev/null; uci set firewall.@rule[-1].name='Allow SSH from mgmt'; uci set firewall.@rule[-1].src=wan; uci set firewall.@rule[-1].src_ip=198.51.100.0/24; uci set firewall.@rule[-1].dest_port=22; uci set firewall.@rule[-1].proto=tcp; uci set firewall.@rule[-1].target=ACCEPT
uci add firewall ipset >/dev/null; uci set firewall.@ipset[-1].name=servers; uci set firewall.@ipset[-1].match=src_net; uci add_list firewall.@ipset[-1].entry=192.0.2.10; uci add_list firewall.@ipset[-1].entry=192.0.2.0/28
uci add dhcp host >/dev/null; uci set dhcp.@host[-1].name=printer; uci set dhcp.@host[-1].mac=00:1b:44:11:3a:c1; uci set dhcp.@host[-1].ip=192.0.2.50
H=\$(uhttpd -m '$RO'); uci add rpcd login >/dev/null; uci set rpcd.@login[-1].username=jtipam; uci set rpcd.@login[-1].password=\"\$H\"; uci add_list rpcd.@login[-1].read=jt-ipam-read
uci commit; /etc/init.d/firewall reload >/dev/null 2>&1; /etc/init.d/rpcd restart
echo \"\$(( \$(date +%s) + 3600 )) 00:1b:44:11:3a:d1 192.0.2.120 laptop-07 *\" > /tmp/dhcp.leases"
OW_IP=${OW_CIDR%/*}

cat <<OUT
VyOS    https://$VY_IP   key file $DIR/vyos_api_key
OpenWrt http://$OW_IP    user jtipam, password file $DIR/openwrt_ro_pw
被測後端要放行：OUTBOUND_ALLOW_CIDRS=$VY_IP/32,$OW_IP/32
pytest： JTIPAM_TEST_VYOS="https://$VY_IP|$DIR/vyos_api_key" JTIPAM_TEST_OPENWRT="http://$OW_IP|jtipam|$DIR/openwrt_ro_pw" .venv/bin/pytest tests/test_vyos_real.py tests/test_openwrt_real.py
e2e：    E2E_VYOS_URL=https://$VY_IP E2E_VYOS_KEY=\$(cat $DIR/vyos_api_key) E2E_OPENWRT_URL=http://$OW_IP E2E_OPENWRT_USER=jtipam E2E_OPENWRT_PASS=\$(cat $DIR/openwrt_ro_pw)
OUT
