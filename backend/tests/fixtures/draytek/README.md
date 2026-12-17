# DrayTek Vigor CLI samples

Every file here is copied from the **example output printed in DrayTek's own manuals**, not from a real router:

- `Vigor2927 Series User's Guide V1.6` (draytek.com, Telnet Command chapter): `sys_version.txt`, `vlan_status.txt`,
  `show_lan.txt`, `ip_arp_status.txt`, `srv_dhcp_status.txt`, `srv_nat_showall.txt`, `wan_status.txt`, `vpn_list_com.txt`
- Addresses: the manual's own private examples, with the vendor's default LAN subnet renumbered to 10.100.10.x (same width, so the column positions are unchanged); other ranges as printed.

The manual has no example for `port status`, `vpn list <n> net` or `vpn list <n> out`; there is no fixture for them,
and the parsers treat an unrecognised layout as "format unknown", never as an empty success.
When real output from a router is available, add it next to these (de-identified) and keep both.

## 實機輸出（real_*）
客戶 2026-12-15 在 Vigor2962（韌體 4.4.6.4）上用 SSH 執行後截圖、照截圖逐字轉成文字（終端機折行已接回）：
`real_2962_port_status.txt`、`real_2962_show_lan.txt`、`real_2962_vlan_status.txt`、`real_2962_srv_dhcp_status.txt`（當時沒有動態租約）。跟手冊範例的差別：
`port status` 是「`% port N : link UP, speed= 1G bps, duplex= FULL`」逐行格式（手冊沒有範例）；
`show lan` 表頭是大寫的 `Status IP Mask DHCP Start IP Pool Gateway`，列與列之間有空行。

客戶同日在 Vigor2952（韌體 3.9.8.9）上的輸出：`real_2952_*.txt`（show lan 只轉錄了 LAN1–4 與 Route 列）。
`port status` 又不一樣：速度單位是 `Mbps`、多一欄 `FlowControl=`，WAN 埠寫成 `% WAN1 : link …`（沒有 port 字樣）。

客戶 2026-12-16 兩台的 NAT 輸出：`real_2952_srv_nat_showall.txt`、`real_2952_srv_nat_portmap_table.txt`、
`real_2962_srv_nat_showall.txt`、`real_2962_srv_nat_portmap_table.txt`。去識別：公網位址換成 203.0.113.x（寬度不變），
服務名稱裡的公司縮寫換成 abc；2962 的 portmap table 客戶貼到第 92 列就斷了，93～100 列與最後的 ifno 說明照 2952 的版型補上。
**`srv nat showall` 的 Port Redirection 埠號是位元組顛倒的**（25 印成 6400、443 印成 47873、8080 印成 36895），
部分規則的協定印成 `---`（連 TCP 8080、UDP 3478 都是）；`srv nat portmap table` 與 `show nat` 的值才正確。Open Ports 的埠號沒有這個問題。

`srv_nat_portmap_table.txt`：DrayTek Telnet Commands 手冊（DrayOS，`srv nat portmap` 一節）的範例版型
（協定印數字 6 / 17 / 0），值改成跟 `srv_nat_showall.txt` 同一條規則（R01：100 → 10.100.10.10:200）。

客戶 2026-12-17 的 VPN 輸出：`real_2962_vpn_list.txt`（4.4.6.4，有 Active 與即時連線 Status 兩欄）、`real_2952_vpn_list.txt`
（3.9.8.9，只有啟用狀態）、`real_2952_vpn_list_1_in.txt`、`real_2952_vpn_list_3_in.txt`（撥入設定）。去識別：設定檔名稱換成
site-a 之類的通用名、公網位址換成 203.0.113.x；**撥入設定會印出明文的使用者名稱、密碼與 PSK**，樣本裡換成 `fake-*-not-real`，
測試用它確認這些值不會進資料庫。上限是 200 個設定檔（不是手冊說的 32）；2962 的總表客戶貼到第 154 列就斷了，後面照同一版型補齊。
