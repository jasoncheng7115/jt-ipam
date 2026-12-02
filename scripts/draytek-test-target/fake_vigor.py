#!/usr/bin/env python3
"""DrayTek Vigor 與 VigorACS 3 的**模擬**測試靶（沒有實機時跑端到端流程用）。

- SSH（預設 2222）：互動式 CLI，提示符 `DrayTek> `，回顯指令，回應取自 backend/tests/fixtures/draytek/
  （原廠手冊的範例輸出）。`ip arp status` 會出一次分頁提示，測翻頁。只回應 jt-ipam 允許清單裡的查詢，
  其他指令回 `% Unknown command`。
- ACS（預設 8099，HTTP）：/RestfulWebService/rest/devices、/devices/offlineDevice、/cpes/parameterValues，
  Basic Auth，資料格式照 DrayTek「RESTful Web Service API for DrayTek ACS 3」FAQ 的範例。

**這不是實機，也不是認證**：回應版型就是手冊與 FAQ 上印的樣子，用來驗證 jt-ipam 自己的流程
（警語確認、主機金鑰核對、逐資料集狀態、VPN 通道、ACS 清冊）。實機的輸出可能不同。

用法（用 backend 的 venv，裡面有 asyncssh）：
    backend/.venv/bin/python scripts/draytek-test-target/fake_vigor.py --user admin --password <密碼>
啟動時印出 SSH 主機金鑰的指紋，讓測試核對。Ctrl-C 結束；主機金鑰每次啟動重新產生、不寫進磁碟。
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import asyncssh

FX = Path(__file__).resolve().parents[2] / "backend" / "tests" / "fixtures" / "draytek"
FILES = {"sys version": "sys_version.txt", "vlan status": "vlan_status.txt", "show lan": "show_lan.txt",
         "ip arp status": "ip_arp_status.txt", "srv dhcp status": "srv_dhcp_status.txt",
         "srv nat showall": "srv_nat_showall.txt", "wan status": "wan_status.txt"}
UNUSED = "% Common Settings\n\n% Profile Name        : ???\n% Profile Status         : Disable\n"
# 手冊沒有 `vpn list <n> out|net` 的範例：照手冊「% 欄位 : 值」的格式與它列的欄位名稱組出來（同 tests/test_draytek.py）
VPN1 = {
    "com": "% Common Settings\n\n% Profile Name        : branch-hq\n% Profile Status         : Enable\n"
           "% Call Direction      : Dial-Out\n",
    "out": "% Dial-out Settings\n\n% Type of Server         : IPSec Tunnel\n"
           "% Server IP/Host Name for VPN : 203.0.113.9\n% Username                : branchuser\n"
           "% Password                : branchpass\n% Pre-Shared Key         : test-psk\n",
    "net": "% Network Settings\n\n% Remote Network IP      : 192.168.50.0\n% Remote Network Mask    : 255.255.255.0\n"
           "% Local Network IP       : 10.100.10.0\n% Local Network Mask     : 255.255.255.0\n",
}
PAGER = "--- MORE ---   ['q': Quit, 'Enter': New Lines, 'Space Bar': Next Page] ---"
PROMPT = "DrayTek> "
_VPN = re.compile(r"vpn list ([1-9]|[12][0-9]|3[0-2]) (com|out|net)$")


def _manual_body(name: str) -> str:
    """手冊範例去掉開頭的 `> 指令` 與結尾的提示符，只留內容。"""
    lines = (FX / name).read_text().split("\n")
    if lines and lines[0].startswith(">"):
        lines = lines[1:]
    while lines and (not lines[-1].strip() or lines[-1].strip() == ">"):
        lines.pop()
    return "\n".join(lines) + "\n"


def respond(cmd: str) -> str:
    if cmd in FILES:
        return _manual_body(FILES[cmd])
    if cmd == "port status":
        return "Port1 link up 1000Mbps full\n"            # 手冊沒有範例：jt-ipam 應判「格式未知」
    m = _VPN.match(cmd)
    if m:
        return VPN1[m.group(2)] if m.group(1) == "1" else UNUSED
    return "% Unknown command\n"


class _Server(asyncssh.SSHServer):
    def __init__(self, user: str, password: str) -> None:
        self.user, self.password = user, password

    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return username == self.user and password == self.password


async def _shell(process: asyncssh.SSHServerProcess) -> None:
    w = process.stdout.write
    w("\r\nWelcome to Vigor (jt-ipam simulated test target)\r\n" + PROMPT)
    buf = ""
    try:
        while True:
            ch = await process.stdin.read(1)
            if not ch:
                break
            if ch not in "\r\n":
                buf += ch
                continue
            cmd, buf = buf.strip(), ""
            if not cmd:
                w("\r\n" + PROMPT)
                continue
            if cmd in ("exit", "quit"):
                break
            w(cmd + "\r\n")                                   # 設備回顯指令
            out = respond(cmd).replace("\n", "\r\n")
            if cmd == "ip arp status":
                half = out.find("\r\n", len(out) // 2) + 2
                w(out[:half] + PAGER)
                await process.stdin.read(1)                   # 等使用者按空白鍵
                w("\r" + " " * len(PAGER) + "\r" + out[half:])
            else:
                w(out)
            w(PROMPT)
    except (asyncssh.BreakReceived, asyncssh.TerminalSizeChanged, ConnectionError):
        pass
    process.exit(0)


DEVICES = [
    {"connectionRequestUrl": "http://192.0.2.10:8069/cwm/CRN.html", "deviceName": "Vigor2927_HQ", "deviceId": 5,
     "deviceSerialNumber": "001DAA653288"},
    {"connectionRequestUrl": "http://192.0.2.20:8069/cwm/CRN.html", "deviceName": "AP903_Lobby", "deviceId": 7,
     "deviceSerialNumber": "001DAA001122"},
]


def _acs_handler(user: str, password: str) -> type[BaseHTTPRequestHandler]:
    expected = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_a: object) -> None:
            pass

        def _send(self, code: int, body: object) -> None:
            data = json.dumps(body).encode() if not isinstance(body, str) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json" if not isinstance(body, str) else "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _route(self, method: str) -> None:
            if self.headers.get("Authorization") != expected:
                self._send(401, "Unauthorized")
                return
            path = self.path.split("?", 1)[0]
            if not path.startswith("/RestfulWebService/rest/"):
                self._send(404, "Not Found")
                return
            if method == "GET" and path.endswith("/devices/offlineDevice"):
                self._send(200, [{"deviceId": 7, "deviceName": "AP903_Lobby"}])
            elif method == "GET" and path.endswith("/devices"):
                self._send(200, DEVICES)
            elif method == "POST" and path.endswith("/cpes/parameterValues"):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self._send(200, {"parameterList": [
                    {"name": "InternetGatewayDevice.DeviceInfo.ModelName", "value": "Vigor2927"},
                    {"name": "InternetGatewayDevice.DeviceInfo.SoftwareVersion", "value": "4.4.5"},
                    {"name": "InternetGatewayDevice.DeviceInfo.UpTime", "value": "86400"}],
                    "excludeParameterList": []})
            else:
                self._send(404, "Not Found")

        def do_GET(self) -> None:
            self._route("GET")

        def do_POST(self) -> None:
            self._route("POST")

    return H


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--ssh-port", type=int, default=2222)
    ap.add_argument("--acs-port", type=int, default=8099)
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", required=True)
    a = ap.parse_args()

    key = asyncssh.generate_private_key("ssh-ed25519")
    blob = base64.b64decode(key.export_public_key("openssh").split()[1])
    fp = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
    await asyncssh.create_server(lambda: _Server(a.user, a.password), a.host, a.ssh_port, server_host_keys=[key],
                                 process_factory=_shell, line_editor=False, encoding="utf-8")
    httpd = ThreadingHTTPServer((a.host, a.acs_port), _acs_handler(a.user, a.password))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"SSH  {a.host}:{a.ssh_port}  host key {fp}", flush=True)
    print(f"ACS  http://{a.host}:{a.acs_port}", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
