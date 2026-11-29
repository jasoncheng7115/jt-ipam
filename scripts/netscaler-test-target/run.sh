#!/bin/bash
# 可丟棄的 NetScaler 測試靶：NetScaler CPX（容器版，Express 授權免費；NITRO API 與地端 ADC 相同）
# 14.1 與 13.1 各一個，只在 docker 內部網路，不綁主機的連接埠。
#
#   bash scripts/netscaler-test-target/run.sh      # 起容器、建一張 certkey「site」綁在 SSL 虛擬伺服器上
#   docker rm -f -v jtipam-cpx141 jtipam-cpx131    # 用完收掉
#
# CPX 的 nsroot 密碼是容器自己產生的（/var/deviceinfo/random_id），這裡讀出來放在 0600 的檔案裡、不印出來。
# 起好之後照最後印出的那行跑 tests/test_cert_push_netscaler_real.py。
set -euo pipefail
cd "$(dirname "$0")"
out="${NS_TARGET_DIR:-$(mktemp -d)}"
umask 077
targets=()
for spec in "cpx141 quay.io/netscaler/netscaler-cpx:14.1-73.30" "cpx131 quay.io/netscaler/netscaler-cpx:13.1-63.19"; do
  set -- $spec
  docker rm -f -v "jtipam-$1" >/dev/null 2>&1 || true
  docker run -d --name "jtipam-$1" --cap-add=NET_ADMIN --ulimit core=-1 -e EULA=yes "$2" >/dev/null
done
for c in cpx141 cpx131; do
  for _ in $(seq 1 60); do
    docker logs "jtipam-$c" 2>&1 | grep -q "CPX started successfully" && break
    sleep 5
  done
  docker exec "jtipam-$c" cat /var/deviceinfo/random_id > "$out/$c.pw"
  ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "jtipam-$c")
  python3 setup.py "http://$ip:9080" "$out/$c.pw" "$ip" >/dev/null
  targets+=("https://$ip:9443|$out/$c.pw")
done
ips=$(printf '%s\n' "${targets[@]}" | sed -E 's#https://([^:]+):.*#\1/32#' | paste -sd, -)
echo "JTIPAM_TEST_NETSCALER=$(IFS=,; echo "${targets[*]}") OUTBOUND_ALLOW_CIDRS=$ips pytest tests/test_cert_push_netscaler_real.py"
