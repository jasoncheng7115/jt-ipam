# jt-ipam 安裝與運維 SOP

> English: [INSTALL.md](INSTALL.md) · 日本語：[INSTALL_ja.md](INSTALL_ja.md)

針對 **Proxmox LXC、裸機、虛擬機**，作業系統為 Debian 12/13、Ubuntu 22.04/24.04/26.04 或 RHEL / Rocky Linux / AlmaLinux 9、10（x86_64，見[支援的發行版本](#支援的發行版本)）。**主力且建議**的安裝方式是
**systemd + apt**（RHEL 系是 **dnf**）直裝（不使用 Docker）。另有 Docker Compose 路徑，但**屬選用 / 次要、並非優先模式**，見下方 §2.8。

> 安全為 day-one 需求：所有環境強制 HTTPS；憑證可走 nginx 反代或
> uvicorn 直接吃自簽。SSL 沒設好 backend **不會啟動**（A02）。

---

## 1. 系統需求

| 項目 | 最低 | 建議 | 備註 |
|---|---|---|---|
| OS | Debian 12/13、Ubuntu 22.04/24.04/26.04、RHEL / Rocky Linux / AlmaLinux 9、10（x86_64） | **Ubuntu 24.04 LTS** | 只支援這些，見下方；24.04 內建 Python 3.12 + PG 16，省事 |
| CPU | 2 vCPU | 4 vCPU | 升級時要 build 前端（約 1 分鐘）；RDP 主控台（guacd）與本機掃描代理（nmap）吃 CPU。embedding 是 LLM 伺服器算的，不在這台 |
| RAM | 4 GB | 8 GB | 4 個 worker 時平常約用 1.8 GB；升級時 build 前端峰值約 1.6 GB。4 GB 或 2 核的機器後端只開 2 個 worker，記憶體不夠時 build 期間會暫停後端（加 2 GB swap 就不會）。每條 RDP 主控台約佔數百 MB。LLM 伺服器裝在同一台要再加 8 GB 以上 |
| Disk | 20 GB | 50 GB | 安裝本身約 2 GB（Python 套件、node_modules、快取）加作業系統；資料庫、稽核記錄、IP 異動記錄與備份會隨網路規模成長；journald 的日誌有上限 |
| Python | 3.11 | 3.12 | 24.04 預設就是 3.12；RHEL 系用 `python3.12`（EL9）或系統的 `python3`（EL10） |
| PostgreSQL | 16 + pgvector | 無 | 22.04 需 PGDG repo（腳本會自動加）；RHEL 系用發行版自己的 16（EL9 是 `postgresql:16` 模組串流）與 AppStream 的 pgvector |
| Redis | 7 | 無 | 24.04 預設 7.0.15；RHEL 系用 Valkey 8（與 Redis 相容；RHEL 10 已經沒有 Redis） |
| Node | 22 LTS | 無 | 只用來建置前端；`jt-ipam.sh` 安裝時會裝 NodeSource 22（只有 Ubuntu 26.04 內建 22），升級時會把較舊的 Node 換成 22。RHEL 系用發行版自己的 Node 22（EL9 是 `nodejs:22` 模組串流） |
| guacd | jt-ipam 為該 OS 編的版本 | 無 | **必要**：RDP/VNC 主控台的連線引擎，`jt-ipam.sh` 會裝（見下方 guacd 一節）；舊引擎 aardwolf 改為選用 |
| Recog | 最新發佈版 | 無 | **選用**：IP 探測用來認出設備與 OS 版本的指紋庫；`jt-ipam.sh` 會下載、每週檢查新版（見下方 Recog 一節） |
| 裝置型號庫 | 隨附，每週更新 | 無 | **選用**：設備的 U 數、連接埠、電源等規格（NetBox 社群的公開資料；見下方「裝置型號庫」一節） |
| Sunshine Gateway | moonlight-web-stream 3.1.0 | 無 | **選用**：在瀏覽器操作裝有 Sunshine 的 PC（含遊戲控制器）；`jt-ipam.sh` 會下載並核對，預設不開放（見下方 Sunshine 一節） |
| 中文字型 | `fonts-noto-cjk`（RHEL 系：`google-noto-sans-cjk-ttc-fonts` / `google-noto-sans-cjk-fonts`） | 無 | **PDF 報告需要**：後端產生 PDF 時內嵌的中文/日文字型（下載約 60 MB）。`jt-ipam.sh` 安裝與升級時都會裝；升級時連不到 apt 鏡像只會警告，PDF 匯出會說明缺字型（DOCX/ODT 照常可用），之後用 `sudo apt install fonts-noto-cjk` 補上 |
| SNMP 用戶端工具 | `snmp`（net-snmp；RHEL 系：`net-snmp-utils`） | 無 | **選用**：本機掃描代理做 SNMP 收集（收集者「伺服器」）要用的 `snmpget`/`snmpbulkwalk`。`jt-ipam.sh` 安裝與升級時都會裝（升級裝不起來只會警告）；遠端掃描代理由它的安裝腳本安裝（apt 是 `snmp`、dnf 是 `net-snmp-utils`、apk 是 `net-snmp-tools`）。沒裝時那台代理就只是沒有 SNMP 能力 |

### 支援的發行版本

| 發行版 | 版本 | 架構 |
|---|---|---|
| Debian | 12（bookworm）、13（trixie） | x86_64（amd64） |
| Ubuntu | 22.04 LTS、24.04 LTS、26.04 LTS | x86_64（amd64） |
| RHEL、Rocky Linux、AlmaLinux | 9、10 | x86_64（amd64） |

為什麼剛好是這些：RDP 與 VNC 主控台的引擎 guacd 是**必要元件**，而各發行版都沒有可用的 guacd（Debian 已移除，
Ubuntu 只有帶著可遠端執行程式碼漏洞的 1.3.0，RHEL 系根本沒有）。jt-ipam 替上面每個版本各編一份；其他版本 `install` 會停下來，
`upgrade` 會警告。安裝腳本依 `/etc/os-release` 找對應的預編檔：Debian / Ubuntu 看 `ID` ＋ `VERSION_ID`，RHEL 系只看主版號
（`el9`、`el10`：同一個主版號的 RHEL、Rocky Linux、AlmaLinux 彼此二進位相容，共用一份）。所以：

- 上列版本的 **Proxmox LXC 範本、虛擬機、裸機**都可以，Proxmox VE 主機本身也可以（它就是 Debian）。
- **衍生發行版**（Linux Mint、Pop!_OS、Zorin…）、**其他版本**（例如 Debian 11、Ubuntu 20.04、RHEL 8、沒有預編檔的非 LTS 版）、
  **Fedora** 與 **ARM 機器**（樹莓派、Ampere）不支援。Oracle Linux 與 CentOS Stream 9 / 10 會用 RHEL 的預編檔，但我們沒有測試。
- **作業系統出新版時**，每次發版都會檢查（`scripts/guacd/check-new-os.sh`），編好、驗證過才加入。
  jt-ipam 主機在新版出現在這張表之前，**不要**升級作業系統的大版本。
- 進階：其他 Debian/Ubuntu 版本可以用 `scripts/guacd/build.sh`（需要 Docker）自己編，再用
  `jt-ipam.sh install --guacd-tarball <檔案>` 安裝；這種組合我們沒有測試。

### RHEL / Rocky Linux / AlmaLinux

安裝與升級的指令都一樣（`jt-ipam.sh install`、`jt-ipam.sh upgrade`）。腳本在 RHEL 系上做的不一樣的地方：

| 項目 | Debian / Ubuntu | RHEL 系（EL9、EL10） |
|---|---|---|
| 套件 | apt | dnf；會開啟 **EPEL**（`epel-release`），因為 guacd 需要其中的 `libvncserver` 與 `libssh2`。不需要 CRB |
| PostgreSQL | `postgresql-N` ＋ `postgresql-N-pgvector` | `postgresql-server` 16（EL9 用 `postgresql:16` 模組串流）＋ `pgvector`；用 `postgresql-setup --initdb` 建立資料庫叢集，並把 `pg_hba.conf` 裡 127.0.0.1 / ::1 的兩行 `ident` 改成 `scram-sha-256`（原檔留一份 `pg_hba.conf.pre-jt-ipam`） |
| Redis | `redis-server` | `valkey`（與 Redis 相容；`/etc/valkey/valkey.conf`、`valkey.service`） |
| nginx 目錄 | `sites-available` / `sites-enabled` | 建立同樣的目錄，由 `/etc/nginx/conf.d/jt-ipam-sites.conf` 引入，站台設定檔在各系統的路徑都一樣 |
| SELinux | 無 | 維持 enforcing。腳本會打開 `httpd_can_network_connect`（nginx 要轉給後端）、把 `/opt/jt-ipam/frontend/dist` 標成 `httpd_sys_content_t`（每次建置前端後重標），並把 8088 埠加進 `http_port_t`（Graylog DSV 走純 HTTP）。前兩項 `jt-ipam.sh doctor` 會檢查 |
| 防火牆 | 預設沒有 | firewalld 有在跑時，開放 HTTPS 與 HTTP（`--tls-mode nginx`）或後端埠（direct 模式）。8088 埠不會打開：有用 Graylog DSV 純 HTTP 的話要自己開 |
| FreeRDP 主控台引擎 | 選用（`--with-freerdp`） | **無法使用**（需要 ffmpeg，這些系統沒有提供）；RDP 用預設引擎 guacd |

RHEL 本身需要有效的訂閱（BaseOS / AppStream）。RHEL 10、Rocky Linux 10、AlmaLinux 10 需要支援 x86-64-v3 的 CPU
（AlmaLinux 另有給舊 CPU 用的 x86-64-v2 版；jt-ipam 的 EL10 guacd 兩種都能跑）。

**虛擬化備註**：在 Proxmox VM / LXC 上跑時，剛開機 / 重開後 1-2 分鐘內 load avg 可能飆高（hypervisor 上其他 VM 在搶 CPU，看 `mpstat` 的 `%steal`）；這不是 VM 本身忙，可以直接跑 install。

---

## 2. 一鍵安裝

### 2.1 預備：apt 系統更新 + reboot（強烈建議）

新機器先把 OS 全更新一次再裝，避免新舊核心 + libc 不一致：

```bash
sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get -y -qq upgrade
sudo systemctl reboot
```

RHEL / Rocky Linux / AlmaLinux：

```bash
sudo dnf -y upgrade
sudo systemctl reboot
```

### 2.2 一鍵安裝

最快：一鍵 bootstrap（自動 clone 到 /opt/jt-ipam 後執行統一部署腳本，可附帶安裝參數）：

```bash
# 前置：最小化系統可能沒有 curl（一行式安裝需要它）
sudo apt-get update && sudo apt-get install -y curl      # RHEL 系已經有 curl
curl -fsSL https://raw.githubusercontent.com/jasoncheng7115/jt-ipam/main/scripts/bootstrap.sh \
  | sudo bash -s -- --tls-mode nginx --public-fqdn ipam.example.com
```

或手動 clone 後跑統一部署腳本 `scripts/jt-ipam.sh`：

```bash
git clone https://github.com/jasoncheng7115/jt-ipam.git /opt/jt-ipam
cd /opt/jt-ipam

# 三種 TLS 模式擇一：
#
#   nginx         ：nginx 終結 HTTPS，後端 loopback；缺憑證時自動產自簽 bootstrap
#   self-signed   ：uvicorn direct 內建自簽（不裝 nginx；最快上線）
#   direct        ：uvicorn direct，憑證自備（缺則 fallback 產自簽）

# (A) nginx + 暫用自簽（之後 cp 正式憑證即可），推薦生產環境
sudo ./scripts/jt-ipam.sh install --tls-mode nginx --public-fqdn ipam.example.com

# (B) uvicorn direct 自簽（內網/開發環境最快）
sudo ./scripts/jt-ipam.sh install --tls-mode self-signed --public-fqdn ipam.local
```

> `scripts/install-debian.sh` 仍保留為相容 shim（會轉呼叫 `jt-ipam.sh install`），舊指令不會壞。

腳本會：

1. 安裝 PostgreSQL 16 + pgvector + Redis 7（Ubuntu 22.04 自動加 PGDG repo；Ubuntu 24.04 直接走官方源）
2. 建立 `jtipam` 系統使用者、`/opt/jt-ipam/backend/.venv`、安裝 Python deps
3. 建立 DB role/database `jt_ipam`，套 alembic migrations
4. 產生 `SECRET_KEY` / `ENCRYPTION_KEY` / `AUDIT_CHAIN_GENESIS` 寫入 `/etc/jt-ipam/backend.env`（0640）
5. 在 `/etc/jt-ipam/tls/` 產自簽憑證 ECDSA P-384 / 5 年；SAN 自動含 `localhost / FQDN / 短 hostname / 127.0.0.1 / ::1 / 主機 IP`
6. pnpm install + 前端 vite build
7. 安裝 `jt-ipam-backend.service` + `jt-ipam-sync.timer`（每 5 分鐘）+ `jt-ipam-ai-audit.timer`（每 5 分鐘檢查排程 AI 巡檢是否到時間；沒打開就什麼都不做）+ `jt-ipam-backup.timer`（每天 03:30）
8. nginx 模式才裝 nginx site 並 reload

### 2.3 Bootstrap 第一個 admin

```bash
# 隨機產一個強密碼，從 stdin 讀（不留 shell history）
ADMIN_PW=$(openssl rand -base64 24)
sudo -u jtipam env $(grep -v '^#' /etc/jt-ipam/backend.env | xargs) \
    /opt/jt-ipam/backend/.venv/bin/python -m app.cli.bootstrap create-admin \
    --username admin --email admin@your.domain --password-stdin <<<"$ADMIN_PW"
echo "ADMIN_PASSWORD=$ADMIN_PW"   # 自己保管好
```

開啟瀏覽器到 `https://<your-fqdn>/` 即可登入。瀏覽器會警告自簽憑證，按進階繼續即可。

### 2.4 端對端 sanity check

```bash
# healthz
curl -kfsS https://127.0.0.1/healthz                       # 應回 ok

# login + chain verify（驗 A08）
TOKEN=$(curl -kfsS -X POST https://127.0.0.1/api/v1/auth/login \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"admin\",\"password\":\"$ADMIN_PW\"}" | jq -r .access_token)
curl -kfsS -X POST https://127.0.0.1/api/v1/audit/verify \
    -H "Authorization: Bearer $TOKEN" | jq .
# 應該看到 {"ok": true, "broken_at_id": null, "checked": N}

# systemd 安全分數
systemd-analyze security jt-ipam-backend | tail -3
# 目標：≤ 3.5；目前實測 1.3
```

### 2.5 換成正式 TLS 憑證（nginx 模式）

安裝時用自簽撐起來，正式憑證到手後**只要 cp 過去 reload nginx**：

```bash
# 把廠商給的 cert + key cp 到固定位置（保留原本權限 root:jtipam）
sudo install -m 0644 -o root -g jtipam /path/to/your-cert.pem  /etc/jt-ipam/tls/server.crt
sudo install -m 0640 -o root -g jtipam /path/to/your-key.pem   /etc/jt-ipam/tls/server.key

# 如果你拿到的是 fullchain（含中繼憑證）+ key，建議用 fullchain
sudo install -m 0644 -o root -g jtipam /path/to/fullchain.pem  /etc/jt-ipam/tls/server.crt

# 驗證 + reload
sudo nginx -t && sudo systemctl reload nginx

# 確認新憑證生效
openssl s_client -connect ipam.example.com:443 -servername ipam.example.com </dev/null 2>/dev/null \
    | openssl x509 -noout -issuer -subject -dates
```

之後要再換，重複上面三步即可，不需重跑 install。

走 Let's Encrypt 路線：

```bash
sudo apt install -y certbot python3-certbot-nginx
# certbot 會自動改 ssl_certificate 指到 /etc/letsencrypt/live/...
sudo certbot --nginx -d ipam.example.com
```

### 2.6 換成正式 TLS 憑證（uvicorn direct / self-signed 模式）

`BACKEND_TLS_MODE=direct`(或 `self-signed`)時是 **uvicorn 自己掛 TLS**，沒有 nginx。憑證路徑跟 nginx 模式相同，差別只在換完要**重啟 backend**(不是 reload nginx)：

```bash
# cp 正式(或自管)憑證 + key 到固定位置
sudo install -m 0644 -o root -g jtipam /path/to/fullchain.pem /etc/jt-ipam/tls/server.crt
sudo install -m 0640 -o root -g jtipam /path/to/your-key.pem  /etc/jt-ipam/tls/server.key

# 重啟服務套用（uvicorn 啟動時讀 --ssl-certfile/--ssl-keyfile）
sudo systemctl restart jt-ipam-backend

# 確認新憑證生效（埠號見下方「監聽在哪個埠」）
openssl s_client -connect ipam.example.com:8443 -servername ipam.example.com </dev/null 2>/dev/null \
    | openssl x509 -noout -issuer -subject -dates
```

> 想自己重新產自簽憑證：`sudo bash /opt/jt-ipam/scripts/generate-self-signed-cert.sh` 後 `systemctl restart jt-ipam-backend`。

#### 監聽在哪個埠？（**預設是 8443，不是 443**）

`self-signed` / `direct` 模式由 uvicorn 自己掛 TLS，**預設監聽 8443**，網址是
`https://<你的網域>:8443/`。裝完發現「443 沒有起來」多半就是這個原因，不是安裝失敗。
實際值寫在 `/etc/jt-ipam/backend.env` 的 `BACKEND_BIND_PORT`。

想直接用 443（不加 nginx）：

```bash
# 安裝時指定（推薦：安裝腳本會一併授予綁定特權埠所需的 capability）
sudo ./scripts/jt-ipam.sh install --tls-mode self-signed --public-fqdn ipam.example.com --bind-port 443

# 已經裝好了才要改：
sudo sed -i 's/^BACKEND_BIND_PORT=.*/BACKEND_BIND_PORT=443/' /etc/jt-ipam/backend.env
sudo sed -i 's#^APP_PUBLIC_URL=.*#APP_PUBLIC_URL=https://ipam.example.com#' /etc/jt-ipam/backend.env
sudo install -d /etc/systemd/system/jt-ipam-backend.service.d
sudo tee /etc/systemd/system/jt-ipam-backend.service.d/20-bind-privileged-port.conf >/dev/null <<'EOF'
[Service]
AmbientCapabilities=CAP_NET_RAW CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_RAW CAP_NET_BIND_SERVICE
EOF
sudo systemctl daemon-reload && sudo systemctl restart jt-ipam-backend
```

> 服務不是以 root 執行，所以綁 1024 以下的埠**一定要** `CAP_NET_BIND_SERVICE`；少了它服務會起來後立刻死掉，
> 錯誤訊息是 `Permission denied`，看起來很像憑證問題，其實是埠的問題。

#### 自簽模式要不要另外裝 nginx？

**不需要。** `self-signed` / `direct` 模式已經是完整可用的 HTTPS 服務，不必裝 web server。
會想加 nginx 通常是這三種情形：要用 443 又不想給服務特權、要與同一台上的其他站共用 443、
或想要反向代理層的嚴格安全標頭（見 2.7）。要加的話**改走 nginx 模式**，不要在自簽的後端前面再包一層 TLS：

```bash
sudo apt install -y nginx

# 1) 後端改回 loopback + 明文（TLS 交給 nginx）
sudo sed -i 's/^BACKEND_TLS_MODE=.*/BACKEND_TLS_MODE=nginx/' /etc/jt-ipam/backend.env
sudo sed -i 's/^BACKEND_BIND_PORT=.*/BACKEND_BIND_PORT=8000/' /etc/jt-ipam/backend.env
sudo sed -i 's#^APP_PUBLIC_URL=.*#APP_PUBLIC_URL=https://ipam.example.com#' /etc/jt-ipam/backend.env

# 2) 裝 nginx site（把範本的 server_name 換成你的網域）
sudo install -d -m 0755 /etc/nginx/snippets
sudo install -m 0644 /opt/jt-ipam/deploy/nginx/jt-ipam-proxy.conf /etc/nginx/snippets/jt-ipam-proxy.conf
sudo sed 's/ipam\.example\.com/ipam.example.com/g' /opt/jt-ipam/deploy/nginx/jt-ipam.conf \
    | sudo tee /etc/nginx/sites-available/jt-ipam >/dev/null
sudo ln -sf /etc/nginx/sites-available/jt-ipam /etc/nginx/sites-enabled/jt-ipam
sudo rm -f /etc/nginx/sites-enabled/default

# 3) 憑證放在 nginx 讀得到的位置（沿用原本的自簽也可以）
#    範本讀的是 /etc/jt-ipam/tls/server.crt / server.key

sudo nginx -t && sudo systemctl restart jt-ipam-backend && sudo systemctl reload nginx
```

> nginx 範本已內含 WebSocket 升級設定（SSH/SFTP/RDP/VNC/noVNC/BMC 主控台需要）。
> **自己寫 nginx 設定的話，這段一定要照抄**：少了升級標頭，主控台會連不上，
> 而畫面上只會看到一個沒頭沒尾的 404。

### 2.7 正式環境標準：高安全性 nginx 反向代理

任何對外或正式環境，**標準做法都是讓 jt-ipam 跑在內建的高安全性 nginx 反向代理之後**（`--tls-mode nginx`，
參考設定 `deploy/nginx/jt-ipam.conf`）。由 nginx 終結 TLS、後端只綁在 loopback，代理層強制套上嚴格的安全基線，
應用伺服器絕不直接對外曝露：

- **TLS**：僅 TLS 1.2/1.3、現代化加密套件、OCSP stapling、關閉 session tickets。
- **HSTS**：`max-age` 2 年 + `includeSubDomains` + `preload`。
- **CSP**：`default-src 'self'`、`script-src 'self'`、`connect-src 'self'`、`frame-src 'self'`、
  `frame-ancestors 'none'`、`base-uri 'self'`、`form-action 'self'`；不含任何第三方 script/frame 來源。
- **標頭**：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy`、
  `Permissions-Policy`（關閉定位/麥克風/相機/付款/USB）、`Cross-Origin-Opener-Policy` 與
  `Cross-Origin-Resource-Policy: same-origin`。
- **不洩漏版本指紋**：`server_tokens off`，並隱藏上游（uvicorn）的 `Server`/`X-Powered-By` 標頭。
- 後端只監聽 `127.0.0.1`，nginx 是唯一對外監聽者。

> **請勿**把 uvicorn 直接對外。`--tls-mode self-signed`/`direct` 只適用於內部/開發。

> ### ⚠️ 自己在前面再擋一層反向代理時（Mode C）＝必要設定
> 上述安全標頭是由「**在公開邊緣終結 TLS 的那台 nginx**」送出的。如果你用另一台反向代理（例如公司邊緣 nginx/
> 負載平衡器）擋在 jt-ipam 前面，**那台代理必須自己也設這些安全標頭**：它們不會自動跨多一跳存活，否則對外網站就會
> **完全沒有** CSP/HSTS/Permissions-Policy。這是部署的**必要**步驟，不是選用。
>
> 把內建的硬化外部代理設定套到那台邊緣機：
> [`deploy/nginx/jt-ipam-external-proxy.conf`](https://github.com/jasoncheng7115/jt-ipam/blob/main/deploy/nginx/jt-ipam-external-proxy.conf)
> ＋ [`jt-ipam-external-proxy-snippet.conf`](https://github.com/jasoncheng7115/jt-ipam/blob/main/deploy/nginx/jt-ipam-external-proxy-snippet.conf)
> （含 HSTS preload、收緊的 CSP、X-Frame-Options DENY、nosniff、Referrer-Policy、Permissions-Policy、COOP＋CORP、
> `server_tokens off`，並用 `proxy_hide_header` 擋掉上游重複的標頭，讓每個標頭只出現一次）。

**請從「使用者實際連的對外網址」驗證**（也就是要穿過你的邊緣代理，而不只是本機）：

```bash
curl -skI https://ipam.example.com/ \
  | grep -iE 'strict-transport|content-security|x-frame|x-content|referrer|permissions|cross-origin|^server'
# 應看到：HSTS、Content-Security-Policy（frame-src 'self'）、X-Frame-Options、X-Content-Type-Options、
# Referrer-Policy、Permissions-Policy、COOP、CORP：每個各一份，且 Server: nginx（無版本）。
```

**主控台與 SFTP 經過你的邊緣代理。** 每個主控台（包含 SFTP）都是一條長時間的 WebSocket，路徑是
`/api/v1/addresses/<id>/(ssh|sftp|rdp|vnc|novnc|bmc|rustdesk)/ws`。SFTP 的檔案在這條 WebSocket 上以 256 KB 為單位傳送，
所以 nginx 的 `client_max_body_size` 這類 HTTP 內容大小上限**管不到**檔案大小。會讓大檔傳輸失敗的是路徑上：

- 沒有替這組路徑轉發 WebSocket 升級（主控台會完全連不上）；
- 限制單一 WebSocket 訊息大小（有些 WAF 會；請至少放寬到 1 MB。相容 RustDesk 的網頁連線會整張傳送畫面的關鍵影格，請放寬到 16 MB）；
- 限制單一 WebSocket 連線的傳輸量或時間，或閒置不到 30 秒就切斷（jt-ipam 每 20 秒送一次保活）。

不必自己去讀各層的設定：在**管理 → 系統設定**的「SFTP 單檔上下傳上限」，只要把上限調高到預設值以上，就會由你的瀏覽器
實際傳一次，經過每一層（邊緣代理、IPAM 的 nginx、後端），並講出是哪一種限制擋住；也會依量到的速度，估算傳一個上限大小的檔案要多久。

### 2.8 選用：Docker Compose（非本專案優先使用模式）

> ⚠️ **Docker Compose 是次要 / 選用的部署路徑，並非本專案優先或主力的部署模式。** 受支援且建議的安裝方式是
> **systemd + apt**（上面各節）。Compose 適合快速試用或本來就以容器為主的環境；systemd 路徑測試最完整。

檔案在 [`deploy/docker/`](https://github.com/jasoncheng7115/jt-ipam/tree/main/deploy/docker)。一組 compose 會起：
`postgres`（pgvector）、`redis`、`backend`（FastAPI/uvicorn）、`sync`（背景同步迴圈，取代 systemd timer）、
`web`（nginx：服務前端 + 反代 `/api`，首次啟動自動產自簽 HTTPS 憑證）。

前置需求：**git** 與 **Docker Engine（含 `docker compose` v2 外掛）**。建議用官方腳本 `get.docker.com` 安裝
（同時裝好引擎與 compose 外掛）；**不要用 `apt install docker.io`**，那個版本沒有 `docker compose` 子指令。
非 Debian 系發行版請用各自的套件管理員裝 git。

```bash
# 前置：先裝 curl/git，再裝 Docker Engine（含 compose 外掛）
sudo apt-get update && sudo apt-get install -y curl git
curl -fsSL https://get.docker.com | sudo sh
docker compose version         # 應印出 v2.x

# 先 git clone 取得專案：gen-env.sh / docker-compose.yml 都在 repo 的 deploy/docker/ 內
git clone https://github.com/jasoncheng7115/jt-ipam.git
cd jt-ipam/deploy/docker
./gen-env.sh                   # 產生 .env 並填入隨機密鑰（只需一次）
docker compose up -d --build   # 建置映像並啟動
# 開瀏覽器到 https://localhost（首次自簽憑證，瀏覽器跳警告自行信任）
```

- **第一個管理員：** `gen-env.sh` 會自動產生一組隨機 `admin` 密碼（印在它的輸出、並存進 `.env` 的
  `JT_IPAM_ADMIN_PASSWORD`，檔案 0600），backend 首次啟動就用它建立 admin，登入後請立即更換。想自己指定就在
  第一次 `up` 前改 `.env` 的 `JT_IPAM_ADMIN_PASSWORD`；或留空、之後用
  `docker compose exec backend python -m app.cli.bootstrap create-admin --username admin --email admin@example.com --password-stdin` 建立。
- **正式憑證：** 把 `server.crt` / `server.key` 放到 `deploy/docker/certs/` 即蓋過自簽。
- **連接埠 / 網域：** 改 `.env` 的 `HTTP_PORT` / `HTTPS_PORT` / `JT_IPAM_SERVER_NAME`，並把 `APP_PUBLIC_URL` / `CORS_ORIGINS` 一起改成相符的 `https://...`。

**升版只要一個指令：**

```bash
./update.sh    # git pull  →  docker compose build  →  docker compose up -d
```

backend 容器啟動時會**自動**跑資料庫遷移（entrypoint 執行 `alembic upgrade head`），不需另外手動跑 migration。

**內網/無外網主機**（外網 build、內網 run）：在有外網的主機把映像 build 好、帶進內網載入；安裝與升級同一套流程。

```bash
# 在有外網的主機：先取得原始碼，再 build + 打包
git clone https://github.com/jasoncheng7115/jt-ipam.git
cd jt-ipam/deploy/docker
./offline-export.sh                    # → jt-ipam-images-<sha>.tar.gz（app + postgres/redis 映像）
                                       #（之後要升級：先 git pull 取新版，再重跑 offline-export.sh）

# 把壓縮檔 + 整個 jt-ipam repo 資料夾複製到內網主機，在 deploy/docker/ 下執行：
./gen-env.sh                           # 僅首次安裝（需 openssl，免外網）
./offline-import.sh jt-ipam-images-<sha>.tar.gz   # docker load + up -d --no-build --pull never
```

要升級內網主機：在外網主機 `git pull` 後重跑 `./offline-export.sh`，把新的壓縮檔複製過去，再跑一次
`./offline-import.sh <新壓縮檔>`（`.env` 不動）。

**RHEL / Rocky Linux / AlmaLinux 的內網主機**：映像一樣通用。主機上沒有 Docker 的話，`offline-export.sh` 加上
`--rhel 9`（或 `--rhel 10`），會另外產生 `jt-ipam-docker-rpms-el9.tar.gz`，內含 Docker CE 套件（已驗簽章）與 `INSTALL.txt`
（`rpm --import docker.gpg && dnf install ./*.rpm`；container-selinux 等相依套件從作業系統光碟或內部套件庫來）。裝了 compose
提供者的 Podman 也可以。SELinux 維持 enforcing（憑證資料夾用 `:z` 掛載）；firewalld 要自己開 HTTPS / HTTP。
細節見 [`deploy/docker/README_zh-TW.md`](https://github.com/jasoncheng7115/jt-ipam/blob/main/deploy/docker/README_zh-TW.md)。

> Compose 版未內含：Graylog DSV 的明文 8088 埠、以及 GeoIP / OUI 排程更新。完整說明見
> [`deploy/docker/README.md`](https://github.com/jasoncheng7115/jt-ipam/blob/main/deploy/docker/README_zh-TW.md)。

---

## 3. 環境變數

主要設定檔：`/etc/jt-ipam/backend.env`（root:jtipam 0640）

| 變數 | 必填 | 說明 |
|---|---|---|
| `SECRET_KEY` |  | JWT 簽章；安裝腳本自動產 64-byte hex |
| `ENCRYPTION_KEY` |  | AES-256-GCM key（DNS/SNMP/API 憑證加密）|
| `AUDIT_CHAIN_GENESIS` |  | SHA-256 鏈起始；**永不可改**（A08）|
| `POSTGRES_*` |  | DB 連線 |
| `REDIS_PASSWORD` |  | rate limiter / cache |
| `BACKEND_TLS_MODE` |  | `nginx` 或 `direct` |
| `APP_PUBLIC_URL` |  | 前端 base URL |
| `API_PUBLIC_URL` |  | OIDC/SAML callback 用 |
| `CORS_ORIGINS` |  | 多個用逗號分隔 |
| `OUTBOUND_ALLOW_CIDRS` | 無 | safe_http SSRF allowlist；空白 = 只允公網 |
| `FDB_CURRENT_MAX_AGE_HOURS` | 24 | FDB 條目多久沒被看到就只算歷史（不再參與「目前接在哪個埠」的判斷）|
| `FDB_RETENTION_DAYS` | 365 | FDB 歷史保留天數；0＝永久。這張表的價值是「以前接在哪個埠」，所以預設比 ARP 長很多 |
| `ARP_RETENTION_DAYS` | 30 | ARP 條目保留天數；0＝停用回收 |
| `OIDC_*` | 無 | 啟用 OIDC SSO |
| `SAML_*` | 無 | 啟用 SAML SSO |
| `LDAP_*` | 無 | LDAP/AD 認證 |
| `OLLAMA_ENABLED` | 無 | 開啟 AI 語意搜尋 + chat |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | LLM Server 位址 |
| `OLLAMA_CHAT_MODEL` | `gemma4:26b` | 對話模型 |
| `OLLAMA_EMBEDDING_MODEL` | `granite-embedding:278m` | 嵌入模型，**維度必須等於 `EMBEDDING_DIM`** |
| `EMBEDDING_DIM` | `768` | 資料庫 `vector(N)` 欄位的維度；改這個要一併改 migration |

完整列表見 `app/core/config.py` Settings class。

---

## 4. 整合設定（裝完後）

所有整合都在管理介面的「管理 → 外部系統整合」裡新增（例如 `/firewall`、`/wazuh`、`/librenms`、`/dns`），已設定的整合在選單名稱後面會有標示。
新增後預設每 5 分鐘由 `jt-ipam-sync.timer` 自動同步。

### OPNsense 防火牆

1. OPNsense → System → Access → Users → 加 service user → 拿 API key/secret
2. jt-ipam → 防火牆 → 新增 → 填 `https://opnsense:443`、key、secret
3. 加 alias mapping（selector JSON 例：`{"type":"section","section_id":"<uuid>"}`）

### pfSense 防火牆

pfSense 無內建 REST API，需安裝第三方 **pfSense-pkg-RESTAPI** 套件（pfrest.org）：

1. pfSense → System → Package Manager → 安裝 **pfSense-pkg-RESTAPI**
2. System → REST API → Settings → 把 **API Key** 加進認證方式（auth methods；預設只有 BasicAuth）
3. System → REST API → Keys → 建立一把 key
4. jt-ipam → 整合 pfSense → 新增 → 填 `https://pfsense`、API key；憑證自簽請關閉 Verify TLS
5. 同步 DHCP / ARP / 別名 / 規則 / NAT（base path `/api/v2`、`X-API-Key` 認證）。pfSense 有獨立設定頁（不與 OPNsense 共用）

### Wazuh

1. Wazuh manager → API user（預設 `wazuh-wui` 或自建）
2. jt-ipam → Wazuh → 新增 → 填 `https://wazuh:55000`、user、password
3. 點同步；之後 missing-agent 頁會自動列出沒裝 agent 的 IP

### LibreNMS

1. LibreNMS → API → 產 token
2. jt-ipam → LibreNMS → 新增 → 填 URL、token

### OIDC（Keycloak/Azure AD/Google）

直接在 `/etc/jt-ipam/backend.env` 加：

```
OIDC_ENABLED=true
OIDC_ISSUER=https://accounts.google.com
OIDC_CLIENT_ID=xxx
OIDC_CLIENT_SECRET=yyy
OIDC_REDIRECT_URI=https://ipam.example.com/api/v1/auth/oidc/callback
OIDC_ADMIN_GROUPS=jt-ipam-admins
```

`systemctl restart jt-ipam-backend`。Login 頁會出現「OIDC 單一登入」按鈕。

### SAML（AD FS / Shibboleth）

```
SAML_ENABLED=true
SAML_IDP_METADATA_URL=https://idp.example.com/FederationMetadata.xml
SAML_ADMIN_GROUPS=jt-ipam-admins
```

或離線環境用 `SAML_IDP_METADATA_XML="<EntityDescriptor>...</EntityDescriptor>"`。
重啟後 IdP 註冊 SP metadata：`curl https://ipam.example.com/api/v1/auth/saml/metadata`。

---

## 5. 備份與還原

### Recog 指紋庫（選用）

IP 探測會把主機自己回的文字（SSH banner、HTTP `Server` 標頭、網頁標題、TLS 憑證、SMB 回報的 OS）拿去比對
[Recog](https://github.com/rapid7/recog)（Rapid7，BSD-2-Clause），認出設備（廠商的出廠預設憑證、管理介面）與精確的
OS 版本。沒有安裝時探測照常運作，只是認得比較少。

- `jt-ipam.sh install` 與 `upgrade` 會下載最新版（需要對外 HTTPS 連到 `api.github.com`、`github.com`、
  `release-assets.githubusercontent.com`），下載失敗只會警告。
- `jt-ipam-recog-refresh.timer` 每週一檢查一次新版（Recog 約每 1～6 週發佈一版），有新版才下載。
  「版本資訊」頁顯示已安裝的版本、上次檢查時間，並有「立即檢查更新」按鈕；系統診斷在沒安裝、或三週沒有更新成功時
  會提出警告。
- 離線主機：從 [發佈頁](https://github.com/rapid7/recog/releases) 下載 `recog-content-<版本>.zip`，再執行
  `sudo /opt/jt-ipam/scripts/jt-ipam.sh upgrade --recog-zip <檔案>`（或 `install --recog-zip <檔案>`）。

### 裝置型號庫（選用）

設備的高度、連接埠與電源來自 [NetBox 社群的型號庫](https://github.com/netbox-community/devicetype-library)（CC0，公眾領域），在「裝置 → 型號」頁使用。
它沒有的常見型號由 [jt-ipam 專案](https://github.com/jasoncheng7115/jt-ipam)補上。兩個來源都在 GitHub，每週檢查時各自更新；其中一個連不到，不影響另一個。

- 所有擬真圖與線稿均為 jt-ipam 專案自有繪製。設備圖參考公開的產品規格與產品照片繪製，是示意圖，不是原廠圖片，也不含廠商商標。產品名稱與商標屬於各自的所有者，這裡只用來辨識機型。
- 每次更新都會先自動審核，不需要人工確認。高度、連接埠數、電源、插座、重量或功率變得不合理，或會改掉 jt-ipam 查證過的規格時，保留原本的資料，並列在「型號」頁上方。
- jt-ipam 自己補的型號與更正也以 CC0 釋出，可以自由取用。
- `jt-ipam.sh install` 與 `upgrade` 會匯入隨附的一份，不需要網路。
- `jt-ipam-device-library-refresh.timer` 每週二檢查一次，只下載有變動的型號（需要對外 HTTPS 連到 `api.github.com` 與
  `raw.githubusercontent.com`）。GitHub 對匿名請求每個對外位址每小時限 60 次，遇到上限會在一小時後重試。
  「型號」頁可以關掉自動更新或立即更新；系統診斷在沒安裝、或太久沒更新成功時會提出警告。
- 離線主機：在另一台連得到網路的 jt-ipam 匯出，複製過去再匯入。舊版匯出的檔案新版收得進來；新版匯出的檔案舊版不收，請先升級離線主機。

```bash
sudo -u jtipam bash -c 'cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.device_library export /tmp/device-library.json.gz'
sudo -u jtipam bash -c 'cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.device_library update --file /tmp/device-library.json.gz'
```

### 外部 DNS 解析（選用）

「對外開放服務」的 FQDN 頁籤可以顯示每個名稱從網際網路上查到什麼。到「管理 → 系統設定」的「DNS 解析器」卡片設定：
一台以上的解析器（例如 1.1.1.1）、要查的對外網域，以及選填的我方公網網段。只有對外網域底下的名稱會送出去查。
伺服器要能對外連到解析器的 UDP 與 TCP 53 埠；打開「同時直接問權威伺服器」時，也要能連到各網域的權威伺服器。不需要額外套件。

### LLM / AI（選用）

AI 對話與語意搜尋預設走**自架的 Ollama**，資料不出自己的網路。安裝腳本不會幫你裝 LLM Server，它通常跑在另一台有顯示卡的機器上。

```bash
# 在 LLM Server 上（範例）
ollama pull gemma4:26b                 # 對話模型
ollama pull granite-embedding:278m     # 嵌入模型（768 維、多語系）
```

然後在 **管理 → LLM / AI** 填上位址與兩個模型，按一次「**檢查維度**」確認相符，再按「**重建索引**」把既有資料補上向量。

> **從舊版升級的人請特別看這段。** 升級**不會**自動修好語意搜尋，有三件事只能手動：
> 1. 出廠預設換成 `granite-embedding:278m`，但**只在你沒有在設定頁存過嵌入模型時才生效**；存過的話資料庫裡的值優先，仍是舊的。
> 2. 新模型要自己在 LLM Server 上 `ollama pull`。
> 3. 既有資料的向量要按「重建索引」才會補上。
>
> 設定頁在載入時會自動驗一次維度，不符會直接顯示出來，這正是舊版最要命的地方：維度不合完全沒有錯誤訊息，只表現為「語意搜尋永遠沒有結果」。

> ⚠️ **嵌入模型的輸出維度必須等於 `EMBEDDING_DIM`（預設 768）**，那是資料庫 `vector(N)` 欄位的維度。維度不合時**不會有錯誤訊息**，唯一的症狀是「語意搜尋永遠沒有結果」，因為每一筆索引寫入都失敗了。換模型之後請按設定頁的「**檢查維度**」驗一次，它會直接告訴你模型回幾維、欄位要幾維。
>
> 另外，**只支援英文的嵌入模型（如 `nomic-embed-text`）會把不同的中文描述壓成同一個向量**，維度看起來對、搜尋也有結果，但排序是亂的。要換模型的話，挑多語系的，並拿自己實際在用的描述比對一下不同描述是否得到不同結果。

想改接外部服務（ChatGPT、vLLM、LM Studio、OpenRouter 等 OpenAI 相容端點）也可以，設定頁選「OpenAI 相容」並填入 API 金鑰（AES-GCM 加密存放）。**這代表網段、主機名稱與拓樸會送到該服務**；要求資料不出網的話請維持自架的 Ollama。

### 自動備份

安裝腳本會裝好並啟用每日備份（`jt-ipam-backup.timer`），升級時也會更新備份腳本。不是用安裝腳本裝的，可以手動加上：

```bash
sudo cp /opt/jt-ipam/scripts/jt-ipam-backup.sh /usr/local/bin/
sudo install -m 0644 /opt/jt-ipam/deploy/systemd/jt-ipam-backup.{service,timer} \
    /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jt-ipam-backup.timer
```

預設每天 03:30 跑，把 `pg_dump -Fc` + `/etc/jt-ipam/backend.env` + TLS 憑證
打包到 `/var/backups/jt-ipam/`，保留 14 天。

每次執行（成功或失敗）都會寫 `/var/backups/jt-ipam/last-run`：結果、時間、最後一次成功的時間、失敗原因。「系統診斷」頁的「每日備份」與 `sudo /opt/jt-ipam/scripts/jt-ipam.sh doctor` 都看這個檔；備份失敗或超過 48 小時沒有成功時診斷會標紅，並發系統告警給管理員。最常見的失敗原因是資料庫裡有一張不是 jt-ipam 角色擁有的資料表（例如手動留下的複本），pg_dump 讀不到就整份中止；診斷頁會直接列出要執行的指令。

### 備份加密

備份目錄裡有資料庫 dump，**也有** `backend.env`（解密 dump 裡那些機密用的金鑰）。在 **管理 → 系統設定 → 每日備份加密** 設定備份密碼（至少 12 個字元）之後，每天的備份會整包加密成一個檔案 `/var/backups/jt-ipam/jt-ipam-<日期>.jtbak`（scrypt 導出金鑰、AES-256-GCM 以 1 MiB 為單位分塊加密；截斷、調換或修改都解不開），明文目錄刪除。`last-run` 會記 `encrypted=1`；沒設定密碼時系統診斷頁與 `doctor` 會提醒。

密碼請存在這台主機以外的地方（例如密碼管理器）：忘記就解不開備份。更換密碼後，之前的備份仍要用當時的密碼解。解密工具只需要 Python 3 與 `cryptography`（`apt install python3-cryptography`），還沒重裝 jt-ipam 的新機器也能用；裝有 jt-ipam 的主機已經有這個套件，不必另外安裝：

```bash
python3 /opt/jt-ipam/backend/app/services/backup_crypt.py decrypt \
    /var/backups/jt-ipam/jt-ipam-2026-10-09.jtbak --out /root/jt-ipam-restore
# → /root/jt-ipam-restore/2026-10-09/（dump、backend.env、tls.tar.gz、uploads.tar.gz）
```

### 異地備份

把 `/var/backups/jt-ipam/` rsync 到 NAS / S3 / 另一台機器：

```bash
# 例：每天 04:00 推到 NAS
0 4 * * * rsync -a /var/backups/jt-ipam/ jtipam@nas.local:/backups/jt-ipam/
```

### 還原

```bash
# 0. 停服務
sudo systemctl stop jt-ipam-backend jt-ipam-sync.timer jt-ipam-ai-audit.timer

# 0b. 加密的備份（.jtbak）：先解密（會問備份密碼）
python3 /opt/jt-ipam/backend/app/services/backup_crypt.py decrypt \
    /var/backups/jt-ipam/jt-ipam-2026-05-10.jtbak --out /root/jt-ipam-restore
# 下面的 /var/backups/jt-ipam/2026-05-10/ 改用 /root/jt-ipam-restore/2026-05-10/

# 1. 重建空 DB
sudo -u postgres dropdb jt_ipam
sudo -u postgres createdb -O jt_ipam jt_ipam
sudo -u postgres psql -d jt_ipam -c '
    CREATE EXTENSION IF NOT EXISTS pgcrypto;
    CREATE EXTENSION IF NOT EXISTS citext;
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE EXTENSION IF NOT EXISTS btree_gist;
    CREATE EXTENSION IF NOT EXISTS vector;
'

# 2. 還原 dump（注意：必須用相同 ENCRYPTION_KEY 才能解密 DNS/API 憑證等敏感欄）
sudo -u postgres pg_restore -d jt_ipam \
    /var/backups/jt-ipam/2026-05-10/jt-ipam-2026-05-10.dump

# 3. 還原設定檔（如果還在）
sudo cp /var/backups/jt-ipam/2026-05-10/backend.env /etc/jt-ipam/

# 4. 把稽核表交回不能登入的擁有者（應用程式帳號只能讀取與新增），再啟動
sudo bash /opt/jt-ipam/scripts/jt-ipam.sh harden-audit
sudo systemctl start jt-ipam-backend jt-ipam-sync.timer jt-ipam-ai-audit.timer

# 5. 驗 chain（任何 row 被竄改會立刻看到）
curl -X POST https://ipam.example.com/api/v1/audit/verify \
    -H "Authorization: Bearer <admin token>"
```

>  備份檔內含敏感資料（DB 含加密的 API 憑證；env 含 SECRET_KEY/ENCRYPTION_KEY）。
> 請設定備份加密密碼（見上方），以 `0600` 權限儲存，並做加密傳輸（rsync over ssh / s3 server-side encryption）。

---

## 6. 升級

統一腳本一鍵升級（內含 git pull → 備份 → pip → 停止寫入 → 基準清冊 → alembic → 逐筆核對 → build → restart）：

```bash
sudo bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade
# 已自行 git pull、不想再拉：  sudo bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade --no-pull
```

> **網路有管制的站台**：升級需要對外 HTTPS 連到 `github.com`、`pypi.org`、`files.pythonhosted.org`。網頁介面的套件來自
> `registry.npmjs.org`；不開放也可以，會改用 `release-assets.githubusercontent.com` 上同一版建置好的檔案，或用
> `--frontend-tarball` 指定手上的檔案。走代理時執行 `sudo HTTPS_PROXY=http://<代理>:<埠> bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade`。

**誰擁有什麼。**程式目錄屬於 root，服務帳號（`jtipam`）只能讀；它只寫 `/var/lib/jt-ipam` 與 `/var/log/jt-ipam`。下載套件、建置網頁介面由專用的
`jtipam-build` 帳號在 `/var/lib/jt-ipam-build` 進行，完成後再由 root 放進去。舊站台升級時會自動轉換。要自己在那裡用 git：`sudo git -C /opt/jt-ipam …`。

後端部分的手動步驟（網頁介面建議交給腳本）：

```bash
cd /opt/jt-ipam
sudo git pull
sudo systemctl stop jt-ipam-backend
sudo /opt/jt-ipam/backend/.venv/bin/pip install -e backend
sudo -u jtipam bash -c 'cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.upgrade_verify snapshot --out /var/lib/jt-ipam/upgrade-checks/manual/before.json'
sudo -u jtipam /opt/jt-ipam/backend/.venv/bin/alembic -c backend/alembic.ini upgrade head
sudo -u jtipam bash -c 'cd /opt/jt-ipam/backend; set -a; . /etc/jt-ipam/backend.env; set +a; .venv/bin/python -m app.cli.upgrade_verify compare --before /var/lib/jt-ipam/upgrade-checks/manual/before.json --report /var/lib/jt-ipam/upgrade-checks/manual/report.json'
sudo systemctl start jt-ipam-backend
```

**資料核對。**原地升級不能遺失既有資料。遷移前腳本會先停止寫入（後端與 jt-ipam 的排程），把每一筆機房、機櫃、裝置位置、電力、佈線、裝置與 IP 的關聯、權限都記下來；遷移後**逐筆、逐欄**比對（不是只比筆數；平面圖檔比內容摘要）。升級前就存在的資料問題分開列出，只有新出現的才算失敗。只要有缺或有變，腳本就停下來，印出怎麼還原剛才的備份，並**讓後端與排程維持停止**，避免在受損的資料上繼續寫入。清冊與報告（`/var/lib/jt-ipam/upgrade-checks/<時間>/`）含站台資料，只有服務帳號讀得到（0600）。

---

## 7. 監控與告警

### Journal 觀察

```bash
journalctl -u jt-ipam-backend -f          # backend
journalctl -u jt-ipam-sync -n 200          # 定期同步
journalctl -u jt-ipam-ai-audit -n 200      # 排程 AI 巡檢
journalctl -u jt-ipam-backup -n 50         # 備份
```

### healthcheck

`https://<your-fqdn>/api/v1/healthz` 回 200 = OK。

### 推到 SIEM/Slack

backend 已支援 webhook subscription：admin → 設定 → notifications 加
webhook URL。也可在 `BACKEND_*` env 加 Graylog GELF endpoint，全 audit
log 同步外送。

---

## 8. 移除

統一腳本移除（預設只停服務、移除 systemd units/timers + nginx site，**保留 DB / 設定 / 原始碼**）：

```bash
sudo bash /opt/jt-ipam/scripts/jt-ipam.sh uninstall
# 連 DB / 設定 / 上傳檔 / 系統 user 一起刪（會要求確認；--yes 跳過確認）：
sudo bash /opt/jt-ipam/scripts/jt-ipam.sh uninstall --purge
```

> `uninstall` 永不刪除 `/opt/jt-ipam` 原始碼。

等同的手動步驟：

```bash
sudo systemctl disable --now jt-ipam-backend jt-ipam-sync.timer jt-ipam-ai-audit.timer jt-ipam-backup.timer
sudo rm /etc/systemd/system/jt-ipam-{backend,sync,backup}.{service,timer}
sudo rm -rf /etc/jt-ipam /var/log/jt-ipam /var/lib/jt-ipam
sudo -u postgres dropdb jt_ipam
sudo -u postgres dropuser jt_ipam
sudo userdel -r jtipam
```

備份（`/var/backups/jt-ipam/`）需自行決定是否保留。

---

## 9. 常見問題

**Q: 我用 `--tls-mode self-signed` 裝好了，還需要另外裝 nginx 或 apache 嗎？**
A: **不需要。** 這個模式是 uvicorn 自己掛 TLS，裝完就是一個完整的 HTTPS 服務，
不必再裝任何 web server。網址是 `https://<你的網域>:8443/`（**預設 8443，不是 443**）。
確認方式：

```bash
sudo systemctl status jt-ipam-backend        # 應為 active (running)
sudo ss -ltnp | grep 8443                    # 應看到 uvicorn 在聽
curl -kI https://127.0.0.1:8443/             # 應回 HTTP/1.1 200
```

要改用 443、或之後想加 nginx，見 2.6「監聽在哪個埠」與「自簽模式要不要另外裝 nginx」。

**Q: 安裝中斷在 `extension "vector" is not available`，但我確實裝了 postgresql-16-pgvector？**
A: 這台通常**本來就有一個 PostgreSQL 叢集在跑**（例如原本裝過 SonarQube、GitLab 等）。
jt-ipam 連的是 `127.0.0.1:5432`，也就是**那個既有叢集**；pgvector 必須裝在**它的版本**上，
裝到別的版本沒有用。查它的版本再補對應套件：

```bash
sudo -u postgres psql -tAc 'SHOW server_version_num'   # 例如 180004 → 主版本 18
sudo apt install -y postgresql-18-pgvector
sudo -u postgres psql -d jt_ipam -c 'CREATE EXTENSION IF NOT EXISTS vector;'
```

> v0.5.161 起安裝腳本會自動偵測既有叢集的版本並裝對應的 pgvector，也不會再另外拉一個
> server 套件（那會多建一個叢集）；擴充功能建立失敗會當場停下並說明，不再拖到 alembic 才爆。

**Q: 安裝停在 `/usr/local/bin/pnpm: 沒有此一檔案或目錄`？**
A: pnpm 沒有安裝成功，而舊版腳本把 npm 的錯誤訊息丟掉了。手動裝好再重跑安裝即可
（安裝腳本可重複執行，已完成的步驟會跳過）：

```bash
sudo npm install -g pnpm@9      # 或：curl -fsSL https://get.pnpm.io/install.sh | sh -
sudo ./scripts/jt-ipam.sh install --tls-mode self-signed --public-fqdn ipam.example.com
```

> v0.5.161 起腳本會保留 npm 的原始錯誤、依序嘗試三種安裝方式，並在確認 `pnpm --version`
> 跑得起來之後才繼續。

**Q: 安裝說「完成」，但服務其實沒起來？**
A: v0.5.161 起，安裝結束前會逐項自我檢查（設定檔、前端 dist、服務狀態、監聽埠、
nginx 模式下的 nginx），缺什麼會直接列出來。舊版沒有這道檢查，請手動確認：

```bash
ls -l /etc/jt-ipam/backend.env                 # 設定檔在不在
ls -l /opt/jt-ipam/frontend/dist/index.html    # 前端有沒有建出來
sudo systemctl status jt-ipam-backend
sudo journalctl -u jt-ipam-backend -n 50 --no-pager
```

**Q: backend 起不來，journal 顯示 "ENCRYPTION_KEY: invalid format"？**
A: ENCRYPTION_KEY 必須是 32-byte 的 base64（44 字元結尾 `=`）。安裝腳本有產；
若手動設定，用 `python -c 'import base64,os; print(base64.b64encode(os.urandom(32)).decode())'`。

**Q: backend OOM？**
A: argon2id 預設 64 MiB / 4 parallelism；若 RAM 緊（< 2GB），可降 `ARGON2_MEMORY_COST_KIB=32768`。

**Q: nginx 502？**
A: backend bind 預設 `127.0.0.1:8000`；確認 systemctl status jt-ipam-backend
是 active，且 nginx site 的 upstream 也指 `127.0.0.1:8000`。

**Q: pgvector 找不到？**
A: Ubuntu 22.04 沒內建；安裝腳本會自動加 PGDG repo + 對應版本的 `postgresql-N-pgvector`。
手動補：先用 `sudo -u postgres psql -tAc 'SHOW server_version_num'` 查出**實際在跑的**主版本，
再 `sudo apt install postgresql-<主版本>-pgvector`，最後 `CREATE EXTENSION vector;`。
（裝錯版本是最常見的原因，見上面「extension "vector" is not available」那一題。）

**Q: `/api/v1/audit/verify` 回 `{"ok": false}` chain 斷裂？**
A: 已知歷史 bug：v0.3.0 之前 nginx 把它的 `$request_id`（32-hex 無 hyphen）
透傳給 backend，backend 寫進 audit canonical 但 PG 讀回後是 hyphenated UUID，
verify 時對不上。0.3.1+ middleware 已標準化（見 `app/core/middleware.py`
`RequestIDMiddleware`）。如果你舊鏈已斷且資料還沒上 production：
```bash
# 重置 chain（會清掉所有 audit_logs；只能對未上線環境做）
sudo -u postgres psql -d jt_ipam -c "TRUNCATE audit_logs RESTART IDENTITY;"
sudo systemctl restart jt-ipam-backend
```

**Q: 安裝腳本說 `nginx: $request_id` warning `ssl_stapling ignored, issuer certificate not found`？**
A: 自簽憑證沒有 issuer 鏈所以 OCSP stapling 用不到，無害。換成正式憑證或 Let's Encrypt 後會消失。

**Q: `nginx -t` 警告 `the "listen ... http2" directive is deprecated`？**
A: 無害，只要最後是 `test is successful`，設定就有效。nginx 1.25.1 起，HTTP/2 改用獨立一行 `http2 on;`，更舊的 nginx（Debian 12、Ubuntu 24.04）不認得。安裝與升級會依主機上的 nginx 版本自動選寫法。

**Q: 整合測試需要 `JTIPAM_TEST_DATABASE_URL`，正式部署也要嗎？**
A: 不用。正式部署只需要 `backend.env` 裡的 `POSTGRES_*`。`JTIPAM_TEST_DATABASE_URL` 只是給 pytest 用的另一個 DB（避免污染 prod 資料）。

**Q: 安裝完後預設 IP 訪問會看到 "Welcome to nginx" 而不是 jt-ipam？**
A: 已知問題（0.3.1 以前）：apt 裝完 nginx 預設啟用 `default` site，會搶 IP-only 訪問。0.3.1+ 的 `install-debian.sh` 會：(1) 自動 `rm /etc/nginx/sites-enabled/default`，(2) jt-ipam site 加 `listen ... default_server`，這樣 IP / FQDN / 任何 hostname 都會走 jt-ipam。舊機可手動：
```bash
sudo rm /etc/nginx/sites-enabled/default
sudo sed -i 's|listen 80;|listen 80 default_server;|; s|listen 443 ssl http2;|listen 443 ssl http2 default_server;|; s|listen 443 ssl;|listen 443 ssl default_server;|' /etc/nginx/sites-available/jt-ipam
sudo nginx -t && sudo systemctl reload nginx
```

**Q: 預設 admin 帳密是什麼？忘了怎麼辦？**
A: **沒有預設帳密**。安裝完後必須手動 bootstrap（見 §2.3）；密碼由 `openssl rand` 隨機產，**只在 bootstrap 當下印一次**，要自己存好。忘了或要換：
```bash
# 方案 A：再開一個 admin（如果原 admin 還能用，先讓另一個 admin 從 UI /users 改密）
ADMIN_PW=$(openssl rand -base64 24)
sudo -u jtipam env $(grep -v '^#' /etc/jt-ipam/backend.env | xargs) \
    /opt/jt-ipam/backend/.venv/bin/python -m app.cli.bootstrap create-admin \
    --username admin2 --email admin2@your.domain --password-stdin <<<"$ADMIN_PW"
echo "$ADMIN_PW"

# 方案 B：原 admin 已鎖死 / 失聯，直接改 DB 把它解鎖並重設密碼
sudo -u jtipam env $(grep -v '^#' /etc/jt-ipam/backend.env | xargs) \
    /opt/jt-ipam/backend/.venv/bin/python -c '
import asyncio, sys
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.user import User
from sqlalchemy import select

async def main(username, new_pwd):
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.username == username))).scalar_one()
        u.password_hash = hash_password(new_pwd)
        u.locked_until = None
        u.failed_login_count = 0
        u.is_active = True
        u.is_admin = True
        await s.commit()
        print(f"reset {u.username}")

asyncio.run(main(sys.argv[1], sys.argv[2]))
' admin "MyNewPassword2026!"
```

**Q: 出現 `Node.js install failed or too old (need >= 22)`，或升級時印出「Node.js 22 could not be installed」的警告框？**
A: Node.js 22 LTS 只用來建置前端（Node 20 已在 2026-04-30 停止支援）。`jt-ipam.sh` 在安裝與升級時都會從
NodeSource（`setup_22.x`）裝好，平常不用做任何事。主機裝不起來時（連不到 deb.nodesource.com、走代理、apt 衝突），
`install` 會停下來；`upgrade` 則沿用既有的 Node 20 以上版本建置、照常完成，最後印出那個警告框，此時 pnpm 也會印
`Unsupported engine: wanted: {"node":">=22"}`，`doctor` 會持續提醒 Node 太舊。手動裝好後重跑同一個指令：
```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash -
sudo apt install -y nodejs
node -v      # v22.x
sudo bash /opt/jt-ipam/scripts/jt-ipam.sh upgrade      # 或 install
```
apt 回報和發行版自己的套件衝突（`trying to overwrite ... libnode-dev`）時，先移除：
`sudo apt-get purge -y nodejs libnode-dev`。有用 nvm 的話，執行 `sudo` 的那個使用者若有 nvm 的 Node 22 會直接沿用；
較舊的 nvm Node 不會被採用。

## RDP 主控台的連線引擎

瀏覽器 RDP 主控台可以在「管理 → 系統設定」選用三個引擎之一：

- **guacd**（預設、必要）：見下一節。相容性最好，也不需要虛擬顯示。
- **aardwolf**（選用）：純 Python 用戶端，現在只是 guacd 停掉時的備用引擎。它的預編套件只到
  Python 3.13，在 3.14 上會當掉（GitHub issue #42），所以能裝才裝、沒有任何東西依賴它。
- **FreeRDP**：相容性比 aardwolf 好。Linux 上的 RDP 伺服器（xrdp，以及 Ubuntu 24 內建的
  GNOME「遠端登入」）會拒絕 aardwolf 的 NTLM 認證，因為那個函式庫沒有送出這些伺服器
  要求的訊息完整性碼；FreeRDP 則通得過。

FreeRDP 需要的套件**預設不安裝**，多數站台不會切換：

```
sudo apt-get install -y freerdp2-x11 xvfb xclip ffmpeg
```

或在安裝時加上 `jt-ipam.sh install --with-freerdp`。站台若已經選用 FreeRDP 引擎，
升級時會自動補上這些套件。`jt-ipam.sh doctor` 會報出目前用的是哪個引擎、套件在不在，
設定頁也會顯示同樣的資訊與該執行的指令。

ffmpeg 是用來抓畫面的，不是拿來做影片：我們量過其他抓法每張要 334 毫秒，
會把主控台壓在每秒 3 張以下。

## guacd 主控台引擎（RDP/VNC 的預設）

guacd 是 [Apache Guacamole](https://guacamole.apache.org/) 的伺服器端，是 **RDP 與 VNC 主控台的預設引擎**，
也是**必要元件**（0.6.49 起；已安裝的站台升級後也會改過來），SSH 也可以在「管理 → 系統設定」改用它。
`install` 會裝上，裝不起來就停下來；`upgrade` 沒裝就裝上。guacd 停掉時，RDP 與 VNC 會退回選用的內建引擎
（aardwolf，有裝的話），`doctor`、「管理 → 系統診斷」與「版本資訊 → 必要相依」都會列出問題。

為什麼要另外安裝：Debian 已經不提供 guacd，Ubuntu 只有帶著可遠端執行程式碼漏洞的 1.3.0。
所以 jt-ipam 替每個支援中的 OS 版本各編一份（Debian 12/13、Ubuntu 22.04/24.04/26.04）。
預編檔連結的是 OS 自己的函式庫，FreeRDP、libvncclient 等的安全更新照樣由 apt 提供。

```
sudo /opt/jt-ipam/scripts/jt-ipam.sh install                     # 會一併裝 guacd
sudo /opt/jt-ipam/scripts/jt-ipam.sh upgrade                     # 沒裝就裝上、裝了就更新
sudo /opt/jt-ipam/scripts/jt-ipam.sh upgrade --guacd-tarball ./jt-ipam-guacd-...-ubuntu24.04-amd64.tar.gz
                                                                 # 離線：同一目錄要有對應的 .deps 檔
```

- 以 `jt-ipam-guacd` systemd 服務執行，**只綁 127.0.0.1:4822**。guacd 本身沒有任何驗證，
  絕不可以開在其他介面上。服務以沒有任何權限的動態使用者執行。
- 每次 `upgrade` 都會換成與該版 jt-ipam 對應的預編檔。下載的檔案會用 `scripts/guacd/SHA256SUMS` 核對。
- 帳密由伺服器交給 guacd，不會經過瀏覽器。SSH 主機金鑰一樣首次確認後釘選，guacd 必須對得上釘選的金鑰。
- SSH 走 guacd 時，終端機在伺服器端畫出來。複製、貼上用 Ctrl+Shift+C/Ctrl+Shift+V
  （Mac 用 ⌘C/⌘V），中文、日文輸入法都可以用。
- `jt-ipam.sh doctor` 與「管理 → 系統診斷」會顯示 guacd 有沒有在跑，以及選了它的協定是否都有支援。

授權：guacd 是 Apache-2.0。每個預編檔都附 LICENSE、NOTICE，以及寫明確切原始碼與編譯腳本的 SOURCE 檔。
這些是 jt-ipam 編譯的版本，不是 Apache 官方發行版。

## 轉送節點（選用）

RDP、VNC、Sunshine 遠端桌面的畫面預設都經過 jt-ipam 主機。同時連線多、主機負擔重，或某個機房離 jt-ipam 很遠時，
可以在別台主機裝**轉送節點**，瀏覽器就直接連到那台節點。沒有節點時不需要做任何設定，行為跟以前一樣。

- 帳號、權限、稽核與設定都還在 jt-ipam。節點用一次性的票證向 jt-ipam 換取那一次連線要的內容，不保存密碼。
- SSH、SFTP、BMC 等主控台，以及經由跳板主機或掃描代理的連線，不使用轉送節點。
- Sunshine 的配對、狀態查詢與結束程式仍然由 jt-ipam 主機做，所以 **jt-ipam 主機與節點都要連得到那台 PC**。

### 需要準備的東西

| 項目 | 說明 |
|---|---|
| 一台 Linux 主機 | Debian 12 / 13、Ubuntu 22.04 / 24.04 / 26.04、RHEL / Rocky / AlmaLinux 9 與 10；要有 systemd，**不能是 jt-ipam 主機本身** |
| 一個名稱 | 使用者的瀏覽器解析得到，例如 `relay1.example.com` |
| 一張憑證 | 涵蓋這個名稱、瀏覽器信任的憑證。可以用「管理 → 憑證派送」裡的（續約後節點自動換上），或放在節點主機上的檔案 |

| 方向 | 埠 |
|---|---|
| 瀏覽器 → 節點 | 節點的 HTTPS 埠（預設 443，或網址上寫的埠） |
| 節點 → jt-ipam | jt-ipam 的 HTTPS |
| 節點 → 目標主機 | RDP 3389、VNC 5900 起，Sunshine 見下面的「[網路](#網路)」 |

jt-ipam 不會主動連線到節點。

### 安裝與啟用

1. 「管理 → 轉送節點」按「新增」，填入瀏覽器連線用的網址（例如 `https://relay1.example.com`）並選憑證。
2. 儲存之後畫面會出現安裝指令，到節點主機以 root 執行。登記碼 30 分鐘內有效，只能用一次。
3. 回到清單按「檢查」，再按「從這個瀏覽器測試」。
4. 全部通過之後按「啟用」，之後的新連線就會由節點處理。連線畫面的工具列會寫「經由轉送節點」。

可以裝不只一台。指定了區段或子網路的節點優先，再看優先順序，再選負擔最輕的。
同一頁可以決定負責的節點都不能用時要改由 jt-ipam 主機處理（預設），還是拒絕連線。

### 節點主機上的設定

設定在 `/etc/jt-ipam-relay.env`，改過之後執行 `sudo systemctl restart jt-ipam-relay-node`：

| 設定 | 說明 |
|---|---|
| `JT_IPAM_RELAY_LISTEN` | 監聽的位址與埠，預設 `:443`（或網址上的埠） |
| `JT_IPAM_RELAY_ALLOW` | 這台節點只能連到這些網段，用逗號分隔；空白代表照 jt-ipam 給的連。jt-ipam 改不了這一項 |
| `JT_IPAM_RELAY_CERT`、`JT_IPAM_RELAY_CERT_KEY` | 使用主機上的憑證檔案時的路徑。檔案更換後 5 分鐘內自動套用，不必重新啟動 |

```bash
sudo /opt/jt-ipam-relay/setup.sh update       # 立即更新（平常每 5 分鐘自動檢查，有人連線時會等他們結束）
sudo /opt/jt-ipam-relay/setup.sh uninstall    # 移除；網頁上的節點也要刪除
journalctl -u jt-ipam-relay-node -n 50 --no-pager
```

jt-ipam 升級之後節點會自己跟上，不需要到每一台主機處理。節點只安裝有 jt-ipam 簽章的版本，也不會裝回舊版。
有人連線時最多等 24 小時就會更新；guacd 或 Sunshine Gateway 下載失敗時，每小時會再試一次。

> **節點主機要像 jt-ipam 主機一樣保護。** 連線期間，節點會用到那一次的帳號密碼與 Sunshine 配對資料。
> 懷疑節點主機被入侵時，請刪除節點，更換經由它連線過的帳號密碼，並重新配對用過的 Sunshine PC。
> 在「管理 → 稽核記錄」可以查到哪些連線經過這個節點。
主機不能上網時，把安裝指令最後的 `bash` 改成
`bash -s -- --guacd-tarball <檔案> --sunshine-tarball <檔案>`，檔案的取得方式跟離線的 jt-ipam 主機相同。

### jt-ipam 的 nginx 設定

瀏覽器只能連到頁面安全設定（CSP）允許的地方，所以連線頁要由 jt-ipam 後端送出，後端才能把啟用中的節點列進去。
`jt-ipam.sh upgrade` 會自動替 nginx 設定加上標示為 `jt-ipam-console-pages` 的區塊。

**jt-ipam 前面還有你自己的反向代理時**，要自己加上同樣的區塊（在
[`deploy/nginx/jt-ipam-external-proxy.conf`](https://github.com/jasoncheng7115/jt-ipam/blob/main/deploy/nginx/jt-ipam-external-proxy.conf)
裡找 `jt-ipam-console-pages`），而且這幾種頁面不可以覆寫 `Content-Security-Policy`：`/rdp/`、`/vnc/`、`/sunshine/`、`/relay-check/`。
沒有加時，「從這個瀏覽器測試」會直接說明是這個原因；不使用轉送節點就不受影響。

## Sunshine 遠端桌面（選用，Beta）

在瀏覽器裡用 PC 做 3D 繪圖、玩遊戲或操作它的桌面，支援遊戲控制器（最多 4 個、含震動）、遊戲滑鼠與最高 120 fps。
使用者的電腦不用裝任何程式；PC 要裝 [Sunshine](https://github.com/LizardByte/Sunshine)。預設關閉。

畫面的路徑是「瀏覽器 → jt-ipam（HTTPS）→ 同一台主機上的 Sunshine Gateway → PC」，瀏覽器不會直接連到 PC。
Gateway 是 [moonlight-web-stream](https://github.com/MrCreativ3001/moonlight-web-stream) 的官方發佈檔，
`install` 與 `upgrade` 會自動下載，用 `scripts/sunshine-gateway/SHA256SUMS` 核對後安裝。裝不起來只會提示，不影響其他功能。

### 開始使用

1. 在 PC 安裝 Sunshine，確認它開機或登入後會自己執行。PC 是 Linux 時，先看下面的「[PC 是 Linux](#pc-是-linux)」。
2. 「管理 → 系統設定 → Sunshine 遠端桌面」打開「開放使用」，Gateway 要顯示「執行中」。
3. 編輯那台 PC 的 IP，打開「啟用 Sunshine 遠端桌面」，按「Sunshine 設定」，再按「開始配對」。畫面會出現 4 位數 PIN。
4. 在 PC 上打開 Sunshine 的管理頁（`https://localhost:47990`），到 PIN 頁輸入這組 PIN，裝置名稱填 `jt-ipam`。
5. 回到設定視窗，選可以開的項目、加入可以連線的人，儲存。
6. 名單裡的人就能從 IP 詳細頁或「連線管理」頁開始。

### PC 是 Linux

Linux 桌面會先問 PC 前面的人要不要分享畫面，沒有人按「允許」就連不上。在「Sunshine 設定」視窗打開「PC 是 Linux：自動設定」，
複製指令，到那台 PC 用**登入桌面的帳號**執行一次（不用 sudo，可以重複執行）：

```
curl -fsSL https://ipam.example.com/api/v1/sunshine/pc-setup.sh | bash
```

| 做什麼 | 為什麼 |
|---|---|
| KDE Plasma 不再詢問 Sunshine 要不要分享畫面 | 把 Sunshine 加進 KDE 的允許清單（`kde-authorized`），KDE 自己的遠端桌面伺服器也用這個清單 |
| `capture = kwin` 改成 `capture = portal` | Plasma 6.8 起，Flatpak 版的 Sunshine 不能再用 `kwin`。只在 Flatpak 版而且設成 `kwin` 時才改 |
| 加上看守服務 `jt-ipam-sunshine-watch` | 2026.1106 之前的 Sunshine 可能漏接桌面的回覆，然後永遠等下去（[上游已修正](https://github.com/LizardByte/Sunshine/pull/6044)）。卡住約 15 秒就重新啟動 Sunshine。已修正的版本不會被重新啟動 |
| 同一個服務在連線結束後把聲音還給這台電腦 | 連線時 Sunshine 會把聲音送到自己的虛擬裝置。連線開始時螢幕是關著的，或 Sunshine 被重新啟動過，它就不會切回來，電腦會一直沒有聲音。沒有人連線時由這個服務切回原本的裝置；連線中不會更動 |
| 設定跟著桌面啟動、重新啟動 Sunshine、測試連接埠 | 沒有要改的東西就不會重新啟動，不影響正在使用的人 |

- 執行之後，Sunshine 看畫面、操作鍵盤滑鼠都**不會再問 PC 前面的人**。連線仍然要先配對，而且要在 jt-ipam 的名單裡。
- Sunshine 只有在桌面登入之後才會執行。PC 重新開機後也要能連的話，請在 PC 上設定自動登入。
- GNOME 沒有這種允許清單，第一次要有人在螢幕前按允許並選擇記住，更新後可能會再問。
- 只看狀態、不改東西：在指令最後加 ` -s -- --check`。還原：加 ` -s -- --undo`。
- 腳本不安裝套件、不改防火牆，也不碰密碼與配對。看守服務的紀錄：`journalctl --user -u jt-ipam-sunshine-watch`。

### 網路

jt-ipam 主機要連得到 PC 的下列埠（基準埠 47989 改過時，其他埠跟著一起移動）。方向都是 jt-ipam 主機到 PC：

| 埠 | 用途 |
|---|---|
| TCP 47984 | 配對後的控制（基準埠 - 5） |
| TCP 47989 | 基準埠 |
| TCP 48010 | 建立串流（基準埠 + 21） |
| UDP 47998 | 畫面（基準埠 + 9） |
| UDP 47999 | 鍵盤、滑鼠、遊戲控制器（基準埠 + 10） |
| UDP 48000 | 聲音（基準埠 + 11） |

- 使用者的電腦只需要連到 jt-ipam 的 HTTPS，**不需要開到 PC 的任何埠**。
- Sunshine 的管理頁（TCP 47990）jt-ipam 用不到，建議維持只能從那台 PC 本機開啟。
- 目前不支援跳板主機與掃描代理中繼：jt-ipam 主機要能直接連到 PC。使用[轉送節點](#轉送節點選用)時，節點也要連得到。
- jt-ipam 前面還有別的反向代理時，要允許 WebSocket，並關掉緩衝。

### 權限

- **能不能連是獨立的**：只有 IP 的 Sunshine 設定裡列出的使用者與群組可以連，系統管理員也要列進去。能看到這個 IP、能用 RDP 或 VNC 都不代表可以連。
  名單裡的人另外要有這個子網路的檢視權限，才找得到這個 IP。
- 設定與配對：系統管理員，或對那個子網路有管理權限的人。
- 同一台 PC 同時只讓一個人連。全站同時連線數、閒置與單次最長時間、每秒畫面數上限（預設 30）在系統設定調整；每台 PC 可以再設得更低。
- 開始、結束、失敗、配對與設定變更都有稽核；按鍵與畫面內容不會記錄。

### 中斷與結束

- **暫時離開**（關掉分頁也一樣）：PC 上的程式照項目設定的時間保留（預設 30 分鐘），時間內可以接回去；時間到了由 jt-ipam 結束。
- **結束並關閉程式**：Sunshine 的工作階段與它開的程式一起結束，PC 上改過的螢幕設定（例如虛擬螢幕）會還原。PC 不會關機，也不會登出。
- 虛擬螢幕這種一定要還原的項目，把「中斷連線之後」設成「很快結束（虛擬螢幕用）」。

### 畫面不順時：看慢在哪一段

連線中點工具列上的 fps 數字，會打開「慢在哪一段」：

- 最上面直接寫慢在哪裡（PC、PC 到伺服器的網路、jt-ipam 伺服器、伺服器到這台電腦的網路、解碼、顯示、瀏覽器）與建議的處理方式。
- 時間軸顯示最近 30 或 120 秒每一段花的時間；點某一條可以看那個時間點的數字。
- 數字是「比最近最順的時候多了多少」，不是從按下按鍵到畫面改變的總時間。
- 只在瀏覽器裡計算，不會另外儲存。

### 主機資源

2026-12-23 用一台 PC 實測：1440p、60 fps、23 Mbit/s 的 H.264 連線，Gateway 用掉約 0.2 個 CPU 核心，jt-ipam 轉送約 0.1 個。
沒有人連線時 Gateway 約用 4 MB 記憶體。流量會進出 jt-ipam 主機各一次，所以每個人要算兩倍的網路流量。
不做影像轉碼，編碼由 PC 的顯示卡負責。

### 遊戲控制器

- 接上遊戲控制器後要先按一下任一按鍵，瀏覽器才會告訴網頁有遊戲控制器。
- PC 是 Windows 時要裝 ViGEmBus（Sunshine 的安裝程式與管理頁都會提示）。
- PC 是 Linux 時，執行 Sunshine 的帳號要能寫入 `/dev/uinput`；遊戲控制器種類要用到 `/dev/uhid`。

### 要知道的限制

- PC 上已經有人用原生 Moonlight 連線時，jt-ipam 會顯示忙碌，不會搶走。反過來，jt-ipam 開始之後才加入的原生 Moonlight，jt-ipam 分辨不出來，時間到或按「結束並關閉程式」會一起結束。
- 登出 jt-ipam 會中斷進行中的連線；已經中斷、程式還留著的，照原本的時間結束。
- 配對資料由 jt-ipam **加密**存在資料庫，用到時才交給 Gateway（寫在記憶體檔案系統，用完就刪），跟著每日備份與系統匯出走，換主機不必重新配對。
  從 1.0.32 升級時會自動把 Gateway 舊檔裡的配對搬過來，舊檔（沒有加密）隨後刪除。
- 在 jt-ipam 解除配對後，PC 的 Sunshine 仍列著 `jt-ipam`，要的話到 Sunshine 管理頁移除。
- 不支援麥克風、HDR 與雙向剪貼簿（可以把文字送到 PC）。

### 離線主機與檢查

```
sudo /opt/jt-ipam/scripts/jt-ipam.sh upgrade --sunshine-tarball ./moonlight-web-x86_64-unknown-linux-musl.tar.gz
sudo /opt/jt-ipam/scripts/jt-ipam.sh doctor                     # 會列出 Gateway 的狀態
journalctl -u jt-ipam-sunshine-gateway -n 50 --no-pager
```

- 檔案從 [moonlight-web-stream 發佈頁](https://github.com/MrCreativ3001/moonlight-web-stream/releases)下載，版本要跟 `scripts/sunshine-gateway/source.env` 寫的一樣。
- 以 `jt-ipam-sunshine-gateway` systemd 服務執行，**只綁 127.0.0.1:18111**，不可以開在其他介面上。

授權：moonlight-web-stream 是 GPL-3.0-or-later，未經修改、以獨立程式執行，原始碼在上面的專案頁。jt-ipam 不散布它的檔案，安裝時由你的主機從官方下載。
