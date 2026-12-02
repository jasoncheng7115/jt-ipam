# DrayTek Vigor / VigorACS 模擬測試靶

手邊沒有 Vigor 實機與 VigorACS 時，用來跑 jt-ipam 的端到端流程（警語確認、主機金鑰取得與核對、逐資料集狀態、
站對站 VPN 通道、ACS 清冊）。**這不是實機，也不代表任何型號已通過驗證**：回應就是原廠手冊與 ACS REST FAQ 上的範例
（`backend/tests/fixtures/draytek/`），實機輸出可能不同。

```bash
backend/.venv/bin/python scripts/draytek-test-target/fake_vigor.py --ssh-port 2722 --acs-port 8799 --password <密碼>
```

- SSH：互動式 CLI（提示符 `DrayTek> `、回顯指令、`ip arp status` 會出一次分頁提示）。只回應 jt-ipam 允許清單裡的查詢，
  其他指令回 `% Unknown command`。`port status` 手冊沒有範例，故意回一個認不得的版型（jt-ipam 應標「格式未知」）。
- ACS：HTTP，`/RestfulWebService/rest/devices`、`/devices/offlineDevice`、`/cpes/parameterValues`，Basic Auth。
- 主機金鑰每次啟動重新產生（印在啟動訊息），不寫進磁碟。
- 被測後端的 `OUTBOUND_ALLOW_CIDRS` 要放行 127.0.0.1。

e2e：`frontend/e2e/draytek.spec.ts`，環境變數 `E2E_DRAYTEK_HOST`、`E2E_DRAYTEK_PORT`、`E2E_DRAYTEK_USER`、
`E2E_DRAYTEK_PASS`、`E2E_DRAYTEK_ACS_URL`。
