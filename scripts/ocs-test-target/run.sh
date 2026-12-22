#!/bin/bash
# 可丟棄的 OCS Inventory 3.1.0 測試靶：官方後端映像檔 + PostgreSQL + nginx，只在 docker 內部網路，不綁主機的連接埠。
#
#   bash scripts/ocs-test-target/run.sh           # 起容器、建帳號、放一台 2.x 代理的電腦與一台 3.x 代理的電腦
#   bash scripts/ocs-test-target/run.sh down      # 用完收掉
#
# 起好之後照最後印出的那行跑 tests/test_ocs3_real.py。帳號密碼只在這個測試靶裡有效。
set -euo pipefail
cd "$(dirname "$0")"
net=jtipam-ocs3
docker rm -f -v $net-db $net-backend $net-proxy $net-agent >/dev/null 2>&1 || true
docker volume rm $net-sock >/dev/null 2>&1 || true
docker network rm $net >/dev/null 2>&1 || true
[ "${1:-up}" = down ] && exit 0

docker network create $net >/dev/null
docker run -d --name $net-db --network $net \
  -e POSTGRES_USER=ocsuser -e POSTGRES_PASSWORD=ocsuser -e POSTGRES_DB=ocsdb postgres:15 >/dev/null
for _ in $(seq 1 30); do docker exec $net-db pg_isready -q -U ocsuser -d ocsdb && break; sleep 1; done
sleep 2
docker run -d --name $net-backend --network $net -v $net-sock:/var/run/ocsinventory-backend \
  -e DEBUG_ENV=False -e FRONTEND_REDIRECT_ENV=http://localhost:8080 \
  -e DB_ENGINE_ENV=django.db.backends.postgresql -e DB_HOST_ENV=$net-db -e DB_PORT_ENV=5432 \
  -e DB_NAME_ENV=ocsdb -e DB_USER_ENV=ocsuser -e DB_PASSWORD_ENV=ocsuser \
  ocsinventory/ocsinventory-backend:3.1.0 >/dev/null
docker create --name $net-proxy --network $net -v $net-sock:/var/run/ocsinventory-backend nginx >/dev/null
docker cp nginx.conf $net-proxy:/etc/nginx/conf.d/default.conf >/dev/null
docker start $net-proxy >/dev/null
ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $net-proxy)
for _ in $(seq 1 90); do curl -fs "http://$ip/api-check/" >/dev/null && break; sleep 2; done
curl -fs "http://$ip/api-check/" >/dev/null || { docker logs --tail 40 $net-backend; exit 1; }

docker exec -i -w /app/ocsinventory-backend $net-backend /app/ocs-venv/bin/python manage.py shell < users.py
python3 legacy.py "http://$ip/asset/legacy/"

# 真的 3.x 代理：官方 apt 套件，回報一次
docker run -d --name $net-agent --hostname ocs3-native --network $net ubuntu:24.04 sleep infinity >/dev/null
docker exec -e DEBIAN_FRONTEND=noninteractive $net-agent bash -c '
  set -e
  apt-get update -qq; apt-get install -y -qq --no-install-recommends curl gnupg ca-certificates iproute2 dmidecode pciutils util-linux
  curl -fsSL https://deb-v3.ocsinventory-ng.org/repo-signing-key.gpg | gpg --dearmor -o /usr/share/keyrings/ocs.gpg
  echo "deb [signed-by=/usr/share/keyrings/ocs.gpg] https://deb-v3.ocsinventory-ng.org/ noble main" > /etc/apt/sources.list.d/ocs.list
  apt-get update -qq; apt-get install -y -qq --no-install-recommends ocsinventory-agent' >/dev/null 2>&1
docker exec $net-agent ocsinventory-cli -s "http://$ip" -u t-agent -p 'Test-Only-1!' -m 1 >/dev/null
mac=$(docker exec $net-agent cat /sys/class/net/eth0/address)
sleep 65     # 剛更新的電腦 jt-ipam 會等一分鐘才讀（區段可能還沒寫完）
echo "JTIPAM_TEST_OCS3=http://$ip JTIPAM_TEST_OCS3_MAC=$mac OUTBOUND_ALLOW_CIDRS=$ip/32 pytest tests/test_ocs3_real.py"
