"""DrayTek Vigor CLI 輸出的解析（純函式，不連線）。

**依原廠文件實作、尚未實機驗證**（使用者 2026-12-02：手上沒有 Vigor 實機與 VigorACS，先以找得到的規格與文件做）。
每個解析器的格式都對照 Vigor2927 User's Guide V1.6 的 Telnet Command 範例（樣本在 tests/fixtures/draytek/）。
規格書（jt-ipam-draytek-vigor-spec v1.0）的硬規則：

- **表格依表頭的欄位位置切**，不可以單純用空白切：VLAN 成員欄的空白就是「不是成員」，ARP 的 HOST ID 常常是空的。
- **完整性**：只有讀到結尾的提示符、表頭也認得出來，才算成功（`complete`）。逾時／截斷（沒有提示符）＝`incomplete`，
  錯誤字串＝`error`，認不出的版型＝`format_unknown`。只有完整成功的零筆可以把上次的資料清成零。
- 0.0.0.0 不推定為真實公網 IP；DMZ 不展開成每個埠；成員欄看不出 tagged／untagged 或 PVID，不可以自己推。
- 密碼、金鑰、帳號類的欄位在解析當下就丟掉，不留在任何回傳值裡（parse_kv）。
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from typing import Any

#: 解析器版本：資料版型改了就加一，記在每一筆採集結果上（規格：記錄解析器／對照表版本）
PARSER_VERSION = 1

#: 分頁提示；翻頁後設備可能用「\r＋空白＋\r」把提示蓋掉，空白一起拿掉，不然會推移下一行的欄位位置
_PAGER = re.compile(r"[ \t]*-{2,} ?MORE ?-{2,}[^\r\n]*(?:\r\n|\r[ \t]*\r|\r|\n)?")
_PROMPT = re.compile(r"^\s*[\w.\-]*>\s*$")
_ERRORS = re.compile(r"%\s*(unknown command|invalid|error|command not found|permission denied)|"
                     r"^\s*(unknown command|invalid command|command not found)", re.I | re.M)
_SECRET_KEY = re.compile(r"pass|pre-?shared|\bpsk\b|secret|private key|user ?name|\bkey\b", re.I)


@dataclass
class ParseResult:
    """一個資料集的解析結果。`status`：ok／incomplete／error／format_unknown。"""

    status: str
    data: Any = None
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.status == "ok"


# ─────────────────── 共用 ───────────────────
def strip_pager(text: str) -> str:
    """拿掉分頁提示（`--- MORE ---   ['q': Quit, …] ---`），統一換行。"""
    text = _PAGER.sub("", text.replace("\r\n", "\n"))
    return text.replace("\r", "")


def strip_echo(text: str, cmd: str) -> str:
    """拿掉設備回顯的指令那一行。

    手冊範例印成 `> vlan status`（上一個提示符＋指令），但互動 session 裡提示符在上一次讀取就收掉了，
    回來的第一行是設備回顯的 `vlan status`（可能帶 \r 或前導空白）。不拿掉會被當成內容的第一行。
    """
    norm = text.replace("\r\n", "\n").replace("\r", "")
    first, sep, rest = norm.partition("\n")
    if sep and first.strip().lstrip(">").strip() == cmd.strip():
        return rest
    return norm


def _body(text: str) -> tuple[list[str], bool]:
    """(去掉指令回顯與提示符的內容行, 有沒有讀到結尾的提示符)。"""
    lines = strip_pager(text).split("\n")
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith(">")):
        lines.pop(0)                                     # 指令回顯（`> vlan status`）
    while lines and not lines[-1].strip():
        lines.pop()
    ended = bool(lines) and bool(_PROMPT.match(lines[-1]))
    if ended:
        lines.pop()
    return lines, ended


def _check(text: str) -> tuple[list[str], ParseResult | None]:
    lines, ended = _body(text)
    joined = "\n".join(lines)
    m = _ERRORS.search(joined)
    if m:
        return lines, ParseResult("error", error=m.group(0).strip()[:120])
    if not ended:
        return lines, ParseResult("incomplete", error="no closing prompt (timeout or truncated output)")
    return lines, None


def _none(v: str | None) -> str | None:
    s = (v or "").strip()
    # 「----」也是空（實機 port status 的 speed= ---- / duplex= ----）
    return None if s in ("", "N/A", "None") or re.fullmatch(r"-+", s) else s


def _ip(v: str | None) -> str | None:
    s = _none(v)
    if s is None:
        return None
    try:
        a = ipaddress.ip_address(s)
    except ValueError:
        return None
    return None if a.is_unspecified else str(a)


def _mac(v: str | None) -> str | None:
    s = re.sub(r"[^0-9a-fA-F]", "", v or "")
    if len(s) != 12 or s in ("000000000000", "ffffffffffff"):
        return None
    return ":".join(s[i:i + 2] for i in range(0, 12, 2)).lower()


def _columns(header: str, labels: list[str] | None = None) -> list[tuple[int, str]]:
    """表頭各欄的起始位置。給 labels（多字的欄名，例如 `IP Address`）就照它找，否則每個字一欄。"""
    if labels:
        out, pos = [], 0
        for lab in labels:
            i = header.find(lab, pos)
            if i < 0:
                return []
            out.append((i, lab))
            pos = i + len(lab)
        return out
    return [(m.start(), m.group(0)) for m in re.finditer(r"\S+", header)]


def _cells(line: str, cols: list[tuple[int, str]]) -> dict[str, str]:
    """一列資料 → {欄名: 值}：每個字放進起點最接近的那一欄（空白的欄就是沒有值）。"""
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"\S+", line):
        name = min(cols, key=lambda c: abs(c[0] - m.start()))[1]
        out.setdefault(name, []).append(m.group(0))
    return {k: " ".join(v) for k, v in out.items()}


# ─────────────────── sys version ───────────────────
def parse_sys_version(text: str) -> ParseResult:
    lines, bad = _check(text)
    if bad:
        return bad
    t = "\n".join(lines)
    model = re.search(r"Router Model:\s*(\S+)", t)
    if not model:
        return ParseResult("format_unknown", error="no 'Router Model' line")

    def grab(pat: str) -> str | None:
        m = re.search(pat, t)
        return _none(m.group(1)) if m else None

    return ParseResult("ok", {
        "model": model.group(1),
        "firmware": grab(r"\bVersion:\s*(\S+)"),
        "router_name": grab(r"Router Name:\s*(.+?)\s*(?:\n|$)"),
        "serial": grab(r"Router serial no:\s*(.+?)\s*(?:\n|$)"),
        "revision": grab(r"Revision:\s*(.+?)\s*(?:\n|$)"),
        "build": grab(r"Firmware Build Date/Time:\s*(.+?)\s*(?:\n|$)"),
        "lan_ip": _ip(grab(r"Router IP:\s*(\S+)")),
    })


# ─────────────────── vlan status ───────────────────
def parse_vlan_status(text: str) -> ParseResult:
    """VLAN 表：索引、啟用、VID、優先權、成員埠（表頭的 p1…／s1…／5gs1… 欄打 V 的）、對應的 LAN。"""
    lines, bad = _check(text)
    if bad:
        return bad
    hi = next((i for i, ln in enumerate(lines) if re.search(r"\bVLAN\b.*\bVID\b.*\bsubnet\b", ln)), None)
    if hi is None:
        return ParseResult("format_unknown", error="no VLAN table header")
    cols = _columns(lines[hi])
    port_cols = [name for _p, name in cols if name not in ("VLAN", "Enable", "VID", "Pri", "subnet")]
    glob = re.search(r"VLAN\s+is\s+(Enable|Disable)", "\n".join(lines[:hi]), re.I)
    vlans = []
    for ln in lines[hi + 1:]:
        if not re.match(r"^\s*\d+\s", ln):
            continue                                    # 分隔線、Note、Permit untagged… 說明
        c = _cells(ln, cols)
        subnet_raw = _none(c.get("subnet"))
        vid = c.get("VID", "")
        vlans.append({
            "index": int(c.get("VLAN", "0")),
            "enabled": (c.get("Enable") or "").upper() == "ON",
            "vid": int(vid) if vid.isdigit() else None,
            "priority": int(c["Pri"]) if c.get("Pri", "").isdigit() else None,
            "members": [p for p in port_cols if (c.get(p) or "").upper() == "V"],
            "subnet": subnet_raw.split(":", 1)[-1] if subnet_raw else None,
            "subnet_raw": subnet_raw,
        })
    return ParseResult("ok", {"enabled": (glob.group(1).lower() == "enable") if glob else None,
                              "ports": port_cols, "vlans": vlans})


# ─────────────────── show lan ───────────────────
_LAN_ROW = re.compile(r"^\[(V|X)\](\S+)\s+(\S+)\s+(\S+)\s+(?:(V|X)\s+)?(\S+)\s+(\d+)\s+(\S+)\s*$")


def parse_show_lan(text: str) -> ParseResult:
    """LAN 介面：啟用、位址／遮罩（→ 網段）、DHCP、發放起點與個數（→ 範圍）、閘道。

    這張表的值沒有對齊表頭（手冊範例的閘道比表頭靠左），依位置切會切錯；每列的欄位是固定的，逐欄比對。
    DHCP 欄是 V／X，留空時當作沒有開。"""
    lines, bad = _check(text)
    if bad:
        return bad
    # 手冊範例的表頭是小寫（ip mask dhcp star_ip pool），實機 Vigor2962 4.4.6.4 是大寫的
    # 「Status IP Mask DHCP Start IP Pool Gateway」（客戶 2026-12-15）—— 不分大小寫
    if not any(re.search(r"\bip\b.*\bmask\b.*\bdhcp\b.*\bpool\b", ln, re.I) for ln in lines):
        return ParseResult("format_unknown", error="no LAN table header")
    out = []
    for ln in lines:
        m = _LAN_ROW.match(ln)
        if not m:
            continue
        flag, name, ip_s, mask, dhcp, start_s, pool_s, gw = m.groups()
        ip = _ip(ip_s)
        try:
            cidr = str(ipaddress.ip_interface(f"{ip}/{mask}").network) if ip else None
        except ValueError:
            cidr = None
        start = _ip(start_s)
        pool = int(pool_s)
        end = str(ipaddress.ip_address(start) + pool - 1) if start and pool > 0 else None
        out.append({"name": name, "enabled": flag == "V", "ip": ip, "mask": _none(mask), "cidr": cidr,
                    "dhcp": dhcp == "V", "pool_start": start if end else None, "pool_end": end,
                    "gateway": _ip(gw)})
    return ParseResult("ok", out)


# ─────────────────── ip arp status ───────────────────
_ARP_LABELS = ["Index", "IP Address", "MAC Address", "HOST ID", "Interface", "VLAN", "Port"]


def parse_arp(text: str) -> ParseResult:
    lines, bad = _check(text)
    if bad:
        return bad
    hi = next((i for i, ln in enumerate(lines) if "IP Address" in ln and "MAC Address" in ln), None)
    cols = _columns(lines[hi], _ARP_LABELS) if hi is not None else []
    if not cols:
        return ParseResult("format_unknown", error="no ARP table header")
    out = []
    for ln in lines[hi + 1:]:
        if not re.match(r"^\s*\d+\s", ln):
            continue
        c = _cells(ln, cols)
        ip, mac = _ip(c.get("IP Address")), _mac(c.get("MAC Address"))
        if ip is None:
            continue
        out.append({"ip": ip, "mac": mac, "host": _none(c.get("HOST ID")), "interface": _none(c.get("Interface")),
                    "vlan": _none(c.get("VLAN")), "port": _none(c.get("Port"))})
    return ParseResult("ok", out)


# ─────────────────── srv dhcp status ───────────────────
_LEASE_LABELS = ["Index", "IP Address", "MAC Address", "Leased Time", "HOST ID"]


def parse_dhcp_status(text: str) -> ParseResult:
    """各介面的 DHCP 伺服器（開／關、發放範圍、閘道）與目前的租約（依介面分段）。"""
    lines, bad = _check(text)
    if bad:
        return bad
    pools: list[dict[str, Any]] = []
    seen_server = False
    for i, ln in enumerate(lines):
        m = re.match(r"^(\S+(?: \S+)?)\s*:\s*DHCP Server (On|Off)(?:\s+IP Pool:\s*(\S+)\s*~\s*(\S+))?", ln)
        if not m:
            continue
        seen_server = True
        if m.group(2) != "On" or not m.group(3):
            continue
        gw = None
        if i + 1 < len(lines):
            g = re.search(r"Default Gateway:\s*(\S+)", lines[i + 1])
            gw = _ip(g.group(1)) if g else None
        pools.append({"interface": m.group(1).strip(), "start": _ip(m.group(3)), "end": _ip(m.group(4)),
                      "gateway": gw})
    hi = next((i for i, ln in enumerate(lines) if "IP Address" in ln and "MAC Address" in ln), None)
    cols = _columns(lines[hi], _LEASE_LABELS) if hi is not None else []
    if not seen_server and not cols:
        return ParseResult("format_unknown", error="no DHCP server or lease table")
    leases = []
    iface = None
    for ln in (lines[hi + 1:] if cols else []):
        if re.match(r"^\s*-+\s*$", ln) or not ln.strip():
            continue
        if not re.match(r"^\s*\d+\s", ln):
            iface = ln.strip() or iface                   # 分段標題（LAN1、LAN2…）
            continue
        c = _cells(ln, cols)
        ip = _ip(c.get("IP Address"))
        if ip is None:
            continue
        leases.append({"ip": ip, "mac": _mac(c.get("MAC Address")), "leased": _none(c.get("Leased Time")),
                       "host": _none(c.get("HOST ID")), "interface": iface})
    return ParseResult("ok", {"pools": pools, "leases": leases})


# ─────────────────── srv nat showall ───────────────────
_NAT_KIND = {"R": "port_redirection", "O": "open_ports", "D": "dmz"}
_NAT_ROW = re.compile(r"^\s*([ROD])(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+([YN])\s*$", re.I)


def _addr_port(v: str) -> tuple[str | None, int | None, int | None]:
    """`0.0.0.0:56~83` → (位址或 None, 起, 迄)；DMZ 只有位址沒有埠。"""
    ip, _sep, port = v.partition(":")
    a = b = None
    m = re.fullmatch(r"(\d+)(?:~(\d+))?", port)
    if m:
        a = int(m.group(1)) or None             # 0 = 沒設定（客戶實機 12-16：O04 All 0.0.0.0:0）
        b = int(m.group(2)) if m.group(2) and int(m.group(2)) != a else None
        if a is None or (b is not None and not 0 < b <= 65535) or a > 65535:
            a = b = None
    return _ip(ip), a, b


def parse_nat_showall(text: str) -> ParseResult:
    """`srv nat showall`：Port Redirection（R）、Open Ports（O）、DMZ（D）的摘要，依類型分開、保留索引與啟用旗標。

    手冊沒有說這個摘要會列出所有停用的規則或來源限制、規則名稱：拿它當「列得出來的部分」，不當完整清單。"""
    lines, bad = _check(text)
    if bad:
        return bad
    if not any("WAN IP" in ln and "Private IP" in ln for ln in lines):
        return ParseResult("format_unknown", error="no NAT summary header")
    out = []
    seen: dict[str, int] = {}
    for ln in lines:
        m = _NAT_ROW.match(ln)
        if not m:
            continue
        kind_code, num, proto, wan, priv, act = m.groups()
        # 一組 Open Ports 可以有好幾個埠，每個埠一行、編號相同（客戶實機 12-16：O01 UDP 53、O01 TCP 25…）
        index = f"{kind_code.upper()}{num}"
        seen[index] = seen.get(index, 0) + 1
        kind = _NAT_KIND[kind_code.upper()]
        wan_ip, wa, wb = _addr_port(wan)
        priv_ip, pa, pb = _addr_port(priv)
        if kind != "dmz" and wa is None and pa is None:
            continue        # 沒有任何埠的轉發／開放埠是空的設定格，什麼都沒開
        p = proto.lower()
        out.append({"index": index, "sub": seen[index], "kind": kind, "number": int(num),
                    "protocol": {"all": "any", "tcp/udp": "tcp_udp"}.get(p, p),
                    "wan_ip": wan_ip, "wan_port": wa, "wan_port_to": wb,
                    "private_ip": priv_ip, "private_port": pa, "private_port_to": pb,
                    "active": act.upper() == "Y"})
    return ParseResult("ok", out)


# ─────────────────── srv nat portmap table ───────────────────
# 客戶實機 12-16（Vigor2952 3.9.8.9 / 2962 4.4.6.4）：showall 的 Port Redirection 埠號位元組顛倒（25 印成 6400）、
# 協定常印成「---」；這張表的值才對，還有服務名稱。手冊的版型協定印數字（6 / 17 / 0）、實機印 TCP / UDP / Disabled。
# 服務名稱可以有空白、數字甚至 IP（「smtp 142  10.0.0.17」），所以從右邊錨定：協定之後一定是數字。
_PM_PROTO = r"TCP/UDP|TCP|UDP|ICMP|All|Any|Disabled|\d{1,3}"
_PM_ROW = re.compile(
    rf"^\s*(\d+)\s+(?:(.*?)\s+)?({_PM_PROTO})\s+(\d+)(?:[-~](\d+))?\s+(?:(\d{{1,3}}(?:\.\d{{1,3}}){{3}})\s+)?"
    rf"(\d+)(?:[-~](\d+))?\s+(-?\d+)\s*$", re.I)
_PM_PROTO_MAP = {"6": "tcp", "17": "udp", "tcp": "tcp", "udp": "udp", "tcp/udp": "tcp_udp", "icmp": "icmp",
                 "all": "any", "any": "any"}


def parse_nat_portmap_table(text: str) -> ParseResult:
    """`srv nat portmap table`：每一格 Port Redirection（含空格），回有內容的那些：編號、服務名稱、協定、埠、內部位址。

    停用的規則協定欄印「Disabled」（手冊版型印 0），協定就不知道（None）、enabled = False；空的設定格（ifno -2、
    沒有內部位址、埠 0）不列。"""
    lines, bad = _check(text)
    if bad:
        return bad
    if not any("Port Redirection Configuration Table" in ln for ln in lines):
        return ParseResult("format_unknown", error="no Port Redirection Configuration Table header")
    out = []
    for ln in lines:
        m = _PM_ROW.match(ln)
        if not m:
            continue
        num, name, proto, pub, pub_to, priv_ip, priv, priv_to, ifno = m.groups()
        p = proto.lower()
        if ifno == "-2" or (not priv_ip and int(pub) == 0):
            continue
        enabled = p not in ("disabled", "0")
        out.append({
            "number": int(num), "service": re.sub(r"\s+", " ", name or "").strip() or None,
            "protocol": _PM_PROTO_MAP.get(p), "enabled": enabled,
            "public_port": int(pub) or None, "public_port_to": int(pub_to) if pub_to else None,
            "private_ip": _ip(priv_ip), "private_port": int(priv) or None,
            "private_port_to": int(priv_to) if priv_to else None, "ifno": int(ifno),
        })
    return ParseResult("ok", out)


# ─────────────────── vpn list（總表）───────────────────
# 客戶實機 12-17：上限 200 個設定檔（手冊範例只到 32）。4.4.x 是「Index Profile Active Status」，Status 是即時連線
# （Online / ---）；3.9.x 是「Index Profile Status」，只有啟用與否。名稱 `???` 是沒用到的設定格。
_VL_ROW4 = re.compile(r"^\s*(\d+)\s+(.+?)\s+(Enable|Disable)\s+(\S+)\s*$", re.I)
_VL_ROW3 = re.compile(r"^\s*(\d+)\s+(.+?)\s+(Enable|Disable)\s*$", re.I)


def parse_vpn_list(text: str) -> ParseResult:
    """`vpn list`：{max, profiles: [{index, name（沒用到是 None）, enabled, online（3.9.x 沒有這欄是 None）}]}。

    列數少於上限＝分頁沒讀完或被截斷，不當成完整清單。"""
    lines, bad = _check(text)
    if bad:
        return bad
    hdr = next((ln for ln in lines if re.match(r"^\s*Index\s+Profile\b", ln)), None)
    if hdr is None:
        return ParseResult("format_unknown", error="no vpn list header")
    live = "Active" in hdr
    mx = next((int(m.group(1)) for ln in lines if (m := re.search(r"Max\. LAN_to_LAN profiles:\s*(\d+)", ln))), None)
    profiles = []
    for ln in lines:
        m = (_VL_ROW4 if live else _VL_ROW3).match(ln)
        if not m:
            continue
        name = m.group(2).strip()
        profiles.append({"index": int(m.group(1)), "name": None if name in ("???", "") else name,
                         "enabled": m.group(3).lower() == "enable",
                         "online": (m.group(4).lower() == "online") if live else None})
    if not profiles:
        return ParseResult("format_unknown", error="no profiles")
    if mx is not None and len(profiles) < mx:
        return ParseResult("incomplete", error=f"{len(profiles)} of {mx} profiles")
    return ParseResult("ok", {"max": mx or len(profiles), "profiles": profiles})


# ─────────────────── wan status ───────────────────
def parse_wan_status(text: str) -> ParseResult:
    lines, bad = _check(text)
    if bad:
        return bad
    wans: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for ln in lines:
        m = re.match(r"^(\S+?):\s*(\w+)\s*,", ln)
        if m and not ln.startswith(" "):
            cur = {"name": m.group(1), "state": m.group(2), "online": m.group(2).lower() == "online",
                   "ip": None, "gateway": None, "mode": None}
            wans.append(cur)
            continue
        if cur is None:
            continue
        ipm = re.search(r"\bIP=([^,\s]+)", ln)
        if ipm:
            cur["ip"] = _ip(ipm.group(1))
        gw = re.search(r"GW IP=([^,\s]+)", ln)
        if gw:
            cur["gateway"] = _ip(gw.group(1))
        mode = re.search(r"Mode:\s*([^,]+)", ln)
        if mode:
            cur["mode"] = _none(mode.group(1))
    if not wans:
        return ParseResult("format_unknown", error="no WAN blocks")
    return ParseResult("ok", wans)


# ─────────────────── vpn list（% 鍵 : 值）───────────────────
def parse_kv(text: str) -> ParseResult:
    """`vpn list <n> com|net|out` 這種「`% 欄位 : 值`」的輸出 → {欄位: 值}。

    帳號、密碼、預先共用金鑰這類欄位**在這裡就丟掉**：不進資料庫、記錄或 AI 上下文（規格第 3 節）。"""
    lines, bad = _check(text)
    if bad:
        return bad
    out: dict[str, str] = {}
    for ln in lines:
        m = re.match(r"^\s*%\s*([^:]+?)\s*:+\s*:?\s*(.*?)\s*$", ln)
        if not m:
            continue
        key = m.group(1).rstrip(":").strip()
        if _SECRET_KEY.search(key):
            continue
        out[key] = m.group(2)
    if not out:
        return ParseResult("format_unknown", error="no '% key : value' lines")
    return ParseResult("ok", out)


# ─────────────────── port status（手冊沒有範例）───────────────────
_PORT_HEADS = ("link", "status", "speed", "state", "duplex")
#: 實機的逐行格式（客戶 2026-12-15）。Vigor2962 4.4.6.4：「% port  2-SFP : link DOWN, speed=   ---- bps, duplex= ----」；
#: Vigor2952 3.9.8.9：「% port 1 : link UP  , speed= 1000 Mbps, duplex= FULL, FlowControl= ON」，WAN 埠寫成「% WAN1   : link UP …」
_PORT_LINE = re.compile(
    r"^\s*%\s*(?:port\s+)?(\S+)\s*:\s*link\s+(\S+?)\s*,\s*speed\s*=\s*(\S+)\s*([KMG]?bps)\s*,"
    r"\s*duplex\s*=\s*([^,\s]+)\s*(?:,.*)?$", re.I)


def _speed(value: str, unit: str) -> str | None:
    """「1G bps」→「1 Gbps」、「1000 Mbps」→「1000 Mbps」、「---- Mbps」→ None。"""
    v = _none(value)
    if v is None:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMG]?)", v, re.I)
    if m and unit.lower() == "bps" and m.group(2):
        return f"{m.group(1)} {m.group(2).upper()}bps"
    return f"{v} {unit}"


def parse_port_status(text: str) -> ParseResult:
    """手冊只有語法、**沒有輸出範例**。認得兩種：實機 Vigor2962 的逐行格式（`% port N : link …`），
    Vigor2952 的另一種逐行格式，以及「看得出表頭」的表格（第一欄是 Port，另有 Link／Status／Speed…）；其他一律 format_unknown，不猜欄位。"""
    lines, bad = _check(text)
    if bad:
        return bad
    per_line = [m.groups() for ln in lines if (m := _PORT_LINE.match(ln))]
    if per_line:
        return ParseResult("ok", [{"port": port, "link": link.upper(), "speed": _speed(speed, unit),
                                   "duplex": _none(duplex)} for port, link, speed, unit, duplex in per_line])
    hi = next((i for i, ln in enumerate(lines)
               if re.match(r"^\s*Port\b", ln, re.I) and any(h in ln.lower() for h in _PORT_HEADS)), None)
    if hi is None:
        return ParseResult("format_unknown", error="unrecognised port status layout (no example in the manual)")
    cols = _columns(lines[hi])
    out = []
    for ln in lines[hi + 1:]:
        if not ln.strip() or re.match(r"^\s*[-=*]+\s*$", ln):
            continue
        c = _cells(ln, cols)
        row = {name.lower(): _none(c.get(name)) for _p, name in cols}
        if row.get("port"):
            out.append(row)
    return ParseResult("ok", out)
