# VyOS／OpenWrt 測試靶

jt-ipam 的 VyOS 與 OpenWrt 整合用真的路由器驗證：兩家都用官方記載的容器跑法，在一台有 docker 的開發機上起，用完就刪。

```bash
bash run.sh up        # 下載映像、起容器、套用測試設定，最後印出 pytest 與 e2e 的環境變數
bash run.sh down      # 刪掉兩個容器（映像留著，下次比較快）
```

- **VyOS**：從 GitHub 的 rolling ISO 取出根檔案系統匯入 docker（VyOS 官方文件「Run VyOS in Docker」），
  privileged、`/sbin/init`。容器裡沒有 IPv6，所以 eth0 不交給 VyOS 管；nginx 要的自簽憑證另外產生。
  設定見 `vyos-setup.sh`（防火牆規則與群組、目的地 NAT、DHCP 範圍與固定配置、IPsec 對端）。
- **OpenWrt**：`openwrt/rootfs` 官方容器加裝 LuCI；LAN 改成 docker 給的位址。另建一個唯讀帳號 `jtipam`，
  ACL 用 `deploy/openwrt/jt-ipam.json`（跟文件教使用者的是同一份）。

金鑰與密碼每次 `up` 隨機產生，放在 `$NS_TARGET_DIR`（預設 /tmp/jt-router-targets），不進版控。
