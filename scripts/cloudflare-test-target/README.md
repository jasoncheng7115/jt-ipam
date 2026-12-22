# Cloudflare API 模擬測試靶

沒有 Cloudflare 帳號時，用來跑 jt-ipam 的端到端流程（公開 DNS 拉取與異動、Tunnel、Access 登入、加密與憑證、對外開放服務、拓樸圖、異常偵測）。
**這不是 Cloudflare**：回應格式照官方 OpenAPI 文件，內容是文件用網域（example.com）與位址，真的帳號行為可能不同。

```bash
python3 scripts/cloudflare-test-target/fake_cloudflare.py --port 8788 --token <token>
```

- jt-ipam 的 API URL 填 `http://127.0.0.1:8788/client/v4`，API token 填同一個字串。
- 被測後端的 `OUTBOUND_ALLOW_CIDRS` 要放行 127.0.0.1。
- 模擬 token 缺權限：`--deny dns`、`--deny tunnel`、`--deny access`、`--deny certs`、`--deny audit`（可重複）。
- 要改內容：`--token x --dump > data.json`，再用 `--data data.json` 啟動；每次請求重新讀檔，測試途中可以改。
- 內建範例刻意放了要被抓到的問題：指到內部位址的紀錄、來源站位址外洩、沒有 SPF 與 DMARC 的網域、
  離線的 Tunnel、指到已刪除 Tunnel 的名稱、SSL 模式 Flexible、憑證沒有涵蓋的兩層子網域（app.dev.example.com）、
  對所有人略過登入的 Access 應用程式（Git）、有 Access 但沒有經過代理的名稱（vpn.example.com）、不用登入的 SSH（ssh.example.com）。

e2e：`frontend/e2e/cloudflare.spec.ts`，環境變數 `E2E_CLOUDFLARE_URL`、`E2E_CLOUDFLARE_TOKEN`；沒給就跳過需要測試靶的部分。
要連「DNS 異動」一起測，測試靶用 `--data` 啟動，並把同一個檔案的路徑給 `E2E_CLOUDFLARE_DATA`（測試會改它，結束時改回來）。
