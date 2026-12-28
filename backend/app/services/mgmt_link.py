"""裝置的遠端管理介面：iDRAC、iLO、XCC、CIMC、iRMC、IPMI／BMC、Intel vPro（AMT）、KVM over IP。

客戶 2026-12-28：有 IPMI 的機器，在裝置頁直接看到、點了就開它的網頁。IPMI 常在獨立網段，jt-ipam 連不到，
所以主要靠人填（devices.mgmt_address，不檢查連不連得到、也不要求 IP 已登錄）；IP 記錄對得到的另外列出來：
1. 連到這台、主機名稱是管理介面的 IP
2. 主機名稱是出廠預設（idrac-<服務編號>、ILO<序號>）或「裝置名稱＋idrac／ilo／ipmi…」
3. MAC 等於這台名稱為 iDRAC／iLO／BMC… 的連接埠
只列使用者看得到的網段。
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.address import IPAddress
from app.models.device import Device

_WORDS: tuple[tuple[str, str], ...] = (
    ("idrac", "idrac"), ("drac", "idrac"), ("ilo", "ilo"), ("xcc", "xcc"), ("imm", "xcc"), ("cimc", "cimc"),
    ("irmc", "irmc"), ("ipmi", "ipmi"), ("bmc", "ipmi"), ("vpro", "amt"), ("amt", "amt"),
    ("pikvm", "kvm"), ("jetkvm", "kvm"), ("tinypilot", "kvm"), ("nanokvm", "kvm"), ("blikvm", "kvm"),
)
BMC_HOST = re.compile(r"\b(?:" + "|".join(w for w, _ in _WORDS) + r")\b", re.I)
_DEFAULT_NAME = re.compile(r"^(?:ilo(?=[a-z0-9]*\d)[a-z0-9]{8,14}|imm2 [a-z0-9]+)$", re.I)
_VENDOR: tuple[tuple[str, str], ...] = (
    ("dell", "idrac"), ("hewlett", "ilo"), ("hpe", "ilo"), ("hp", "ilo"), ("lenovo", "xcc"), ("ibm", "xcc"),
    ("cisco", "cimc"), ("fujitsu", "irmc"),
)
_AMT_PORTS = (16992, 16993)


def _spaced(name: str | None) -> str:
    return re.sub(r"[-_.]", " ", name or "").strip()


def is_bmc_name(name: str | None) -> bool:
    """主機名稱像遠端管理介面（srv01-idrac、idrac-7XK2Q12、ILOCZ2345678AB）。"""
    return bool(BMC_HOST.search(_spaced(name))) or bool(_DEFAULT_NAME.match(_spaced((name or "").split(".")[0])))


def parse(value: str) -> tuple[str, str]:
    """人填的位址 → (網址, 主機)。可以是 IP、主機名稱或 http／https 網址；其他一律 ValueError。

    網址會做成可以點的連結，所以通訊協定只收 http 與 https，也不收帳號密碼（會被存成明文、顯示給看得到裝置的人）。"""
    s = value.strip()
    if not s or re.search(r"[\s\x00-\x1f\x7f<>\"'`\\]", s):
        raise ValueError("invalid address")
    if "://" not in s:
        try:
            s = f"[{ipaddress.IPv6Address(s)}]"
        except ValueError:
            pass
        s = f"//{s}"
    u = urlsplit(s)
    host, port = u.hostname, u.port   # 埠超出範圍時 u.port 丟 ValueError
    if u.scheme not in ("", "http", "https") or "@" in u.netloc or not host:
        raise ValueError("invalid address")
    if ":" not in host and not re.fullmatch(r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_])?\.?", host):
        raise ValueError("invalid address")
    scheme = u.scheme or ("http" if port == _AMT_PORTS[0] else "https")
    return f"{scheme}://{u.netloc}{u.path or '/'}" + (f"?{u.query}" if u.query else "") + (
        f"#{u.fragment}" if u.fragment else ""), host


def kind_of(host: str | None, *, port: int | None = None, vendor: str | None = None, dev_type: str | None = None) -> str:
    """哪一種管理介面；名稱與埠看不出來時照廠牌（只限伺服器），都不知道回 other。"""
    if port in _AMT_PORTS:
        return "amt"
    sp = _spaced(host).lower()
    for w, k in _WORDS:
        if re.search(rf"\b{w}\b", sp):
            return k
    if _DEFAULT_NAME.match(sp.split(" ")[0]):
        return "ilo"
    if dev_type == "server":
        v = (vendor or "").lower()
        return next((k for w, k in _VENDOR if re.match(rf"{w}\b", v)), "ipmi")
    return "other"


async def links_for(session: AsyncSession, user: Any, dev: Device) -> list[dict[str, Any]]:
    """這台的遠端管理連結：人填的在最前面，其餘是 IP 記錄對到的（最多 5 個）。"""
    from app.models.physical import DevicePort
    from app.services.permission import visible_ids
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    if dev.mgmt_address:
        try:
            url, host = parse(dev.mgmt_address)
        except ValueError:
            pass   # 匯入別的來源的舊值：不做成連結，編輯視窗看得到原文
        else:
            seen.add(host.lower())
            out.append({"url": url, "text": dev.mgmt_address, "source": "manual", "ip_id": None,
                        "kind": kind_of(host, port=urlsplit(url).port, vendor=dev.vendor, dev_type=dev.type)})
    name = (dev.name or "").split(".")[0].strip().lower()
    serial = (dev.serial or "").strip().lower()
    words = [w for w, _ in _WORDS]
    first = func.lower(func.split_part(IPAddress.hostname, ".", 1))
    exact = [f"{a}{sep}{b}" for w in words for sep in "-_" for a, b in ((name, w), (w, name)) if name]
    if len(serial) >= 6:
        exact += [f"{w}{sep}{serial}" for w in words for sep in ("-", "")]
    macs = [m for m, n in (await session.execute(select(DevicePort.mac_address, DevicePort.name).where(
        DevicePort.device_id == dev.id, DevicePort.mac_address.is_not(None)))).all() if is_bmc_name(n)]
    conds = [IPAddress.device_id == dev.id]
    if exact:
        conds.append(first.in_(exact))   # bounded: 固定的關鍵字數 × 這一台的名稱與序號
    if macs:
        conds.append(IPAddress.mac.in_(macs))   # bounded: 一台裝置的管理埠
    vis = await visible_ids(session, user=user, object_type="subnet")
    rows = [a for a in (await session.execute(select(IPAddress).where(or_(*conds)))).scalars()
            if (vis is None or a.subnet_id in vis) and (a.mac in macs or is_bmc_name(a.hostname))]
    rows.sort(key=lambda a: ipaddress.ip_address(str(a.ip).split("/")[0]))
    for a in rows:
        ip = str(a.ip).split("/")[0]
        if ip in seen or (a.hostname or "").lower() in seen or len(out) >= 5:
            continue
        seen.add(ip)
        kind = kind_of(a.hostname, vendor=dev.vendor, dev_type=dev.type)
        # AMT 出廠是不加密的 16992；其餘的管理介面都是 https
        url = f"http://{ip}:{_AMT_PORTS[0]}/" if kind == "amt" else parse(ip)[0]
        out.append({"url": url, "text": ip, "hostname": a.hostname, "source": "ip", "ip_id": str(a.id), "kind": kind})
    return out
