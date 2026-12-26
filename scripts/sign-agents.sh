#!/usr/bin/env bash
# 替會自我更新的代理簽章：憑證派送代理（.sh / .ps1）、掃描代理、RustDesk 代理（.py），以及轉送節點的檔案包清單。
# 每次改了都要重簽，守門測試會擋。
#
# 代理自我更新時只接受用這把金鑰簽過的版本（Linux 用 openssl、Windows 用 .NET 驗），所以假冒或被入侵的
# jt-ipam 都推不了會以 root / SYSTEM 執行的腳本。私鑰不放在程式庫裡：預設讀
# ~/.config/jt-ipam/agent-signing-key.pem（權限 600，另外備份；遺失就只能讓代理重新安裝才能換新金鑰）。
set -euo pipefail
KEY="${JT_IPAM_SIGNING_KEY:-$HOME/.config/jt-ipam/agent-signing-key.pem}"
cd "$(dirname "$0")/.."
[ -r "$KEY" ] || { echo "signing key not found: $KEY" >&2; exit 1; }
# 轉送節點的檔案包：任何一個檔案變了才重寫清單。serial 只會往前，節點不接受比目前舊的（擋重放舊版）
RELAY=agent/relay-package.sha256
relay_files=(agent/jt-ipam-relay-node-installer.sh agent/jt_ipam_relay.py
  scripts/guacd/os-tag.sh scripts/guacd/install.sh scripts/guacd/source.env scripts/guacd/SHA256SUMS
  scripts/sunshine-gateway/install.sh scripts/sunshine-gateway/source.env scripts/sunshine-gateway/SHA256SUMS
  deploy/systemd/jt-ipam-guacd.service deploy/systemd/jt-ipam-sunshine-gateway.service
  deploy/systemd/jt-ipam-sunshine-gateway.json
  deploy/systemd/jt-ipam-relay-node.service deploy/systemd/jt-ipam-relay-update.service
  deploy/systemd/jt-ipam-relay-update.timer)
sums="$(sha256sum "${relay_files[@]}")"
if [ "$sums" != "$(grep -v '^#' "$RELAY" 2>/dev/null || true)" ]; then
  printf '# serial %s\n%s\n' "$(date +%s)" "$sums" > "$RELAY"
fi
for f in "$RELAY" agent/jt_ipam_cert_agent.sh agent/jt_ipam_cert_agent.ps1 agent/jt_ipam_agent.py agent/jt_ipam_rustdesk_agent.py; do
  openssl dgst -sha256 -sign "$KEY" "$f" | base64 -w0 > "$f.sig"
  echo >> "$f.sig"
  echo "signed $f"
done
