"""模擬 Sophos Firewall 的 XML API（`POST /webconsole/APIController`，表單欄位 `reqxml`）。

回應形狀照官方文件的參數表與 Sophos 官方 SDK（sophos-firewall-sdk）：`<Response APIVersion="…">` 底下
一個登入結果，加上跟要求同名的元素清單；0 筆時是只帶 `<Status>Number of records Zero.</Status>` 的同名元素。
真機驗證後有差異就改這裡與 services/sophos.py。

兩種用法：
- 後端測試：`ENTITIES` 給 monkeypatch 的假傳輸用；`SophosMock()` 起一個真的走 TCP 的本機伺服器
- e2e：`python -m tests.sophos_mock [port]` 起在本機，被測後端要設 OUTBOUND_ALLOW_CIDRS=127.0.0.1/32；
  E2E_SOPHOS_URL=http://127.0.0.1:<port> E2E_SOPHOS_USER=api-ro E2E_SOPHOS_PASS=sophos-pass-1
"""
from __future__ import annotations

import re
import sys
import time
from typing import Any
from urllib.parse import parse_qs
from xml.sax.saxutils import unescape

from tests.isoinsight_mock import MockServer

USER = "api-ro"
PASSWORD = "sophos-pass-1"
HEAD = '<?xml version="1.0" encoding="UTF-8"?><Response APIVersion="2200.1" IPS_CAT_VER="1">'
LOGIN_OK = "<Login><status>Authentication Successful</status></Login>"
LOGIN_FAIL = "<Login><status>Authentication Failure</status></Login>"

ENTITIES: dict[str, str] = {
    "FirewallRule": """
<FirewallRule transactionid=""><Name>Allow web</Name><Description>web servers</Description>
  <IPFamily>IPv4</IPFamily><Status>Enable</Status><Position>Top</Position><PolicyType>Network</PolicyType>
  <NetworkPolicy><Action>Accept</Action>
    <SourceZones><Zone>WAN</Zone></SourceZones><DestinationZones><Zone>DMZ</Zone></DestinationZones>
    <DestinationNetworks><Network>web1</Network><Network>web-group</Network></DestinationNetworks>
    <Services><Service>HTTPS</Service></Services></NetworkPolicy></FirewallRule>
<FirewallRule transactionid=""><Name>Old rule</Name><Status>Disable</Status><PolicyType>Network</PolicyType>
  <NetworkPolicy><Action>Drop</Action></NetworkPolicy></FirewallRule>""",
    "IPHost": """
<IPHost transactionid=""><Name>web1</Name><IPFamily>IPv4</IPFamily><HostType>IP</HostType>
  <IPAddress>192.0.2.10</IPAddress></IPHost>
<IPHost transactionid=""><Name>lan-net</Name><IPFamily>IPv4</IPFamily><HostType>Network</HostType>
  <IPAddress>192.0.2.0</IPAddress><Subnet>255.255.255.0</Subnet></IPHost>
<IPHost transactionid=""><Name>pub-web</Name><IPFamily>IPv4</IPFamily><HostType>IP</HostType>
  <IPAddress>198.51.100.20</IPAddress></IPHost>""",
    "IPHostGroup": """
<IPHostGroup transactionid=""><Name>web-group</Name><HostList><Host>web1</Host></HostList></IPHostGroup>""",
    "FQDNHost": """
<FQDNHost transactionid=""><Name>api-host</Name><FQDN>api.example.net</FQDN></FQDNHost>""",
    "NATRule": """
<NATRule transactionid=""><Name>Publish web</Name><Status>Enable</Status>
  <OriginalDestinationNetworks><Network>pub-web</Network></OriginalDestinationNetworks>
  <TranslatedDestination>web1</TranslatedDestination><TranslatedService>Original</TranslatedService>
  <InboundInterfaces><Interface>Port2</Interface></InboundInterfaces></NATRule>
<NATRule transactionid=""><Name>Default SNAT IPv4</Name><Status>Enable</Status>
  <TranslatedDestination>Original</TranslatedDestination><TranslatedSource>MASQ</TranslatedSource></NATRule>""",
    "ARP": """
<ARP><IPAddress>192.0.2.10</IPAddress><MACAddress>00:1b:44:11:3a:b7</MACAddress><State>REACHABLE</State></ARP>
<ARP><IPAddress>192.0.2.11</IPAddress><MACAddress>00:1b:44:11:3a:b8</MACAddress><State>STALE</State></ARP>
<ARP><IPAddress>192.0.2.12</IPAddress><MACAddress>00:1b:44:11:3a:b9</MACAddress><State>PERMANENT</State></ARP>""",
    "IPSecConnection": """
<IPSecConnection transactionid=""><Name>to-branch</Name><ConnectionType>SiteToSite</ConnectionType>
  <Status>Active</Status><RemoteHost>203.0.113.9</RemoteHost></IPSecConnection>
<IPSecConnection transactionid=""><Name>roadwarriors</Name><ConnectionType>RemoteAccess</ConnectionType>
  <Status>Active</Status></IPSecConnection>""",
}


def respond(reqxml: str, *, status: str | None = None, zero: set[str] | None = None,
            denied: set[str] | None = None) -> str:
    """依一份 reqxml 產生回應本文（帳密不對就回登入失敗）。"""
    if status:
        return f"{HEAD}{status}</Response>"
    user = unescape(re.search(r"<Username>(.*?)</Username>", reqxml, re.S).group(1))     # type: ignore[union-attr]
    pw = unescape(re.search(r"<Password>(.*?)</Password>", reqxml, re.S).group(1))       # type: ignore[union-attr]
    if (user, pw) != (USER, PASSWORD):
        return f"{HEAD}{LOGIN_FAIL}</Response>"
    m = re.search(r"<Get><(\w+)>", reqxml)
    if not m:
        return f"{HEAD}{LOGIN_OK}</Response>"
    ent = m.group(1)
    if ent in (zero or set()):
        body = f"<{ent}><Status>Number of records Zero.</Status></{ent}>"
    elif ent in (denied or set()):
        body = f'<{ent}><Status code="541">You do not have permission to perform this operation.</Status></{ent}>'
    else:
        body = ENTITIES.get(ent, f"<{ent}><Status>Number of records Zero.</Status></{ent}>")
    return f"{HEAD}{LOGIN_OK}{body}</Response>"


class SophosMock(MockServer):
    """真的走 TCP 的 APIController（http；e2e 與「整條連線路徑」的測試用）。"""

    def __init__(self) -> None:
        super().__init__()
        self.status: str | None = None

        def _handle(req: dict[str, Any]) -> tuple[int, list[tuple[str, str]], bytes]:
            form = parse_qs(req["body"].decode())
            reqxml = (form.get("reqxml") or [""])[0]
            out = respond(reqxml, status=self.status)
            return 200, [("Content-Type", "application/xml")], out.encode()

        self.route("POST", "/webconsole/APIController", _handle)


if __name__ == "__main__":       # pragma: no cover - 手動起給 e2e 用
    srv = SophosMock()
    if len(sys.argv) > 1:
        print("port 參數會被忽略：MockServer 一律挑空閒的埠", file=sys.stderr)
    print(srv.url, flush=True)
    while True:
        time.sleep(3600)
