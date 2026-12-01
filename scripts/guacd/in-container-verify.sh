#!/bin/bash
# 在「乾淨」的目標作業系統容器裡驗一份預編檔：只裝 .deps 列的執行期套件（不裝編譯工具），
# 解開、跑 guacd、確認 rdp／vnc 外掛載得起來；有給 RDP_TARGET 就再真的連一次 RDP、打一行字。
# RHEL 系跟客戶主機一樣只多開 EPEL（不開 CRB），驗的就是安裝腳本實際會裝的那一組。
# 由 scripts/guacd/verify.sh 呼叫。
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
. /src/source.env
. /etc/os-release
. /src/os-tag.sh
PKG="$1"          # 不含副檔名的檔名
if [ -n "${APT_MIRROR:-}" ] && [ "$ID" = debian ]; then
  sed -i -e "s#//deb.debian.org/debian\$#//$APT_MIRROR/debian#" -e "s#//deb.debian.org/debian #//$APT_MIRROR/debian #" \
    /etc/apt/sources.list.d/*.sources /etc/apt/sources.list 2>/dev/null || true
fi
if [ -n "${UBUNTU_MIRROR:-}" ] && [ "$ID" = ubuntu ]; then
  sed -i "s#//archive.ubuntu.com#//$UBUNTU_MIRROR#g" /etc/apt/sources.list.d/*.sources /etc/apt/sources.list 2>/dev/null || true
fi
if [ "$(jt_os_family)" = el ]; then
  dnf -q -y install epel-release >/dev/null
  # 測試客戶端要的 PIL 在 RHEL 系不在預設套件庫：用 pip 裝在這個拋棄式容器裡；useradd／chpasswd、sshd 一起補
  EXTRA=""; [ -n "${RDP_TARGET:-}" ] && EXTRA="python3 python3-pip openssh-server shadow-utils procps-ng"
  # shellcheck disable=SC2046
  dnf -q -y install $(cat /dist/"$PKG".deps) $EXTRA tar gzip util-linux >/dev/null
  if [ -n "${RDP_TARGET:-}" ]; then python3 -m pip install -q pillow >/dev/null; fi
else
  echo 'Acquire::Retries "5";' > /etc/apt/apt.conf.d/80-jt-retries     # 同 in-container-build.sh
  apt-get update -qq
  # 實際連線要用的工具：測試客戶端（python3＋PIL）、SSH 靶（openssh-server，只在這個拋棄式容器裡）
  EXTRA=""; [ -n "${RDP_TARGET:-}" ] && EXTRA="python3 python3-pil openssh-server"
  # shellcheck disable=SC2046
  apt-get install -y -qq --no-install-recommends $(cat /dist/"$PKG".deps) $EXTRA >/dev/null
fi
tar -C / -xzf /dist/"$PKG".tar.gz
G="$GUACD_PREFIX/sbin/guacd"
"$G" -v
# 各目標同時跑、共用主機網路 → 埠要錯開（verify.sh 給），不然只有第一個綁得到
PORT="${GUACD_PORT:-4822}"
# 跟 systemd 單元一樣用 UTF-8 locale 跑：guacd 用 wcwidth() 算一個字佔幾格，
# 非 UTF-8 的 locale 會把中文當成一格寬、縮小塞進去（2026-09-25 實測）
LANG=C.UTF-8 "$G" -b 127.0.0.1 -l "$PORT" -L info -f > /tmp/guacd.log 2>&1 &
sleep 1
for proto in rdp vnc ssh; do
  exec 3<>/dev/tcp/127.0.0.1/$PORT
  printf '6.select,%d.%s;' "${#proto}" "$proto" >&3
  REPLY=$(timeout 5 head -c 200 <&3 || true)
  exec 3>&-
  case "$REPLY" in *args*) echo "plugin $proto: ok" ;;
    *) echo "plugin $proto: FAIL"; tail -5 /tmp/guacd.log; exit 1 ;; esac
done
check() {   # check <協定> <結果行>：要有畫面、沒有錯誤；會打字的協定要打得出去
  case "$2" in *"err=None"*) ;; *) echo "$1 失敗"; tail -20 /tmp/guacd.log; exit 1 ;; esac
  case "$2" in *"images=0 "*) echo "$1 連上了但沒有畫面"; exit 1 ;; esac
  # 有畫圖指令不等於畫出東西：合成後全黑（例如只合成了 0 號圖層）一樣算失敗
  px=$(printf '%s' "$2" | sed -n 's/.*painted_px=\([0-9]*\).*/\1/p')
  [ "${px:-0}" -ge 200 ] || { echo "$1 畫面合成後幾乎全黑（非黑像素 ${px:-0}）"; exit 1; }
  if [ "$1" != vnc ]; then case "$2" in *"typed=True"*) ;; *) echo "$1 沒有打字"; exit 1 ;; esac; fi
}
if [ -n "${RDP_TARGET:-}" ]; then
  IFS=: read -r H P U W <<< "$RDP_TARGET"
  R=$(flock /dist/.rdp.lock python3 /src/guacli.py "$PORT" /dist/"$PKG".rdp.png rdp "$H" "$P" "$U" "$W" | tail -1)
  # 全黑只剩游標＝測試靶的 xterm 還沒起來（xrdp 第一次登入要啟動 X 工作階段，機器忙時超過收集時間）：
  # guacd 有畫出游標、畫面是對的，只是靶還沒準備好。隔 10 秒再連一次（接上已啟動的工作階段），
  # 第一次的數據留在日誌裡。2026-10-22 ubuntu:26.10 在後端全套測試同跑時誤判過一次，單獨重跑三次都正常。
  px=$(printf '%s' "$R" | sed -n 's/.*painted_px=\([0-9]*\).*/\1/p')
  if [ "${px:-0}" -lt 200 ] && printf '%s' "$R" | grep -q "err=None"; then
    echo "rdp（第一次，靶可能還沒準備好）: $R"
    sleep 10
    R=$(flock /dist/.rdp.lock python3 /src/guacli.py "$PORT" /dist/"$PKG".rdp.png rdp "$H" "$P" "$U" "$W" | tail -1)
  fi
  echo "rdp: $R"; check rdp "$R"

  # VNC：同一個容器裡起最小 RFB 測試靶（e2e/fixtures/vnc-target.py，接受任何密碼）
  VPORT=$((PORT + 1000))
  python3 /vnc-target.py --host 127.0.0.1 --port "$VPORT" > /tmp/vnc.log 2>&1 &
  sleep 1
  R=$(python3 /src/guacli.py "$PORT" /dist/"$PKG".vnc.png vnc 127.0.0.1 "$VPORT" "" any | tail -1)
  echo "vnc: $R"; check vnc "$R"

  # SSH：同一個容器裡起 sshd（只綁 127.0.0.1、拋棄式帳號）
  SPORT=$((PORT + 2000))
  useradd -m -s /bin/bash guactest && echo 'guactest:Guac-Test-123' | chpasswd
  mkdir -p /run/sshd && ssh-keygen -A >/dev/null 2>&1
  /usr/sbin/sshd -p "$SPORT" -o ListenAddress=127.0.0.1 -o PasswordAuthentication=yes -o KbdInteractiveAuthentication=yes
  sleep 1
  R=$(python3 /src/guacli.py "$PORT" /dist/"$PKG".ssh.png ssh 127.0.0.1 "$SPORT" guactest Guac-Test-123 | tail -1)
  echo "ssh: $R"; check ssh "$R"
fi
if grep -q "does not use UTF-8" /tmp/guacd.log; then echo "guacd 不在 UTF-8 locale 下（中文會畫錯）"; exit 1; fi
echo "VERIFIED $PKG"
