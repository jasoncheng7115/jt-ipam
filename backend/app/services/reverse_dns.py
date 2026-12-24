"""反解名稱的由來：掃描代理的「主機名稱」其實是查 PTR 得到的，不是主機自己回報的。

使用者 2026-12-24：主機改過名、PTR 沒跟著改，畫面只寫「掃描代理：<舊名>」，在 jt-ipam 裡查不出為什麼。
這裡拿已經同步進來的 DNS 紀錄核對，說出是哪一筆、在哪台 DNS、那個名字的正解有沒有對上。

只看資料庫，不當場查 DNS（同一份檔案要能重現，也不該因為開一個頁面就對外查詢）。
分不出來就說不知道（`forward="unknown"`、`problem=None`），不猜：不歸 jt-ipam 讀的網域、可能委派出去的子網域、
有萬用字元或 CNAME、正解區域一筆都沒有（可能是沒讀到）。
"""
from __future__ import annotations

import ipaddress
from typing import Any

from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.services.dns_compare import normalize_value
from app.services.public_dns import internal_only

MAX_LIST = 10


def _norm(name: str | None) -> str:
    return (name or "").strip().rstrip(".").lower()


def _short(name: str | None) -> str:
    return _norm(name).split(".", 1)[0]


async def _records(session: AsyncSession, fqdn: str, types: tuple[str, ...]) -> list[tuple[str, str, str]]:
    """啟用中的內部 DNS 上，這個完整名稱的紀錄：[(伺服器, 類型, 正規化後的值)]。"""
    zone = func.rtrim(func.lower(DNSZone.name), ".")
    full = func.rtrim(func.lower(DNSRecord.name), ".")
    parents = [fqdn.split(".", i)[-1] for i in range(fqdn.count(".") + 1)]
    rows = (await session.execute(
        select(DNSServer.name, DNSRecord.type, DNSRecord.value)
        .join(DNSZone, DNSZone.id == DNSRecord.zone_id).join(DNSServer, DNSServer.id == DNSZone.server_id)
        .where(DNSServer.enabled.is_(True), internal_only(), in_values(DNSRecord.type, types),
               in_values(zone, parents, type_=String()),
               # name_norm 是同步時算好的；還沒正規化的舊紀錄看原名，相對名稱補上 zone
               or_(DNSRecord.name_norm == fqdn,
                   and_(DNSRecord.name_norm.is_(None), or_(full == fqdn, func.concat(full, ".", zone) == fqdn))))
        .limit(200))).all()
    return [(s, t, normalize_value(t, v)) for s, t, v in rows]


async def _zone_readable(session: AsyncSession, domain: str) -> bool:
    """這個正解區域由 jt-ipam 讀得到、而且真的有內容。"""
    return await session.scalar(
        select(DNSRecord.id).join(DNSZone, DNSZone.id == DNSRecord.zone_id)
        .join(DNSServer, DNSServer.id == DNSZone.server_id)
        .where(DNSServer.enabled.is_(True), internal_only(), DNSRecord.type.in_(("A", "AAAA")),
               func.rtrim(func.lower(DNSZone.name), ".") == domain).limit(1)) is not None


async def explain_reverse_name(session: AsyncSession, *, ip: str, name: str, current: str | None) -> dict[str, Any]:
    """`ip` 反解成 `name` 的由來。

    - ptr：反解紀錄的名稱；servers：哪幾台 DNS 上有「指到 name」的這筆紀錄
    - now：DNS 上這筆紀錄現在指到的其他名字（代理掃過之後才改的）
    - forward：name 的正解，match／elsewhere（指到 forward_ips）／missing／unknown
    - problem：跟目前採用的名稱不同、而且查得出原因時：no_forward／elsewhere／changed；否則 None
    """
    addr = ipaddress.ip_address(ip.split("/")[0])
    want = _norm(name)
    ptrs = await _records(session, addr.reverse_pointer, ("PTR",))
    servers = sorted({s for s, _t, v in ptrs if v == want})
    now = sorted({v for _s, _t, v in ptrs if v != want})

    forward, ips = "unknown", []
    domain = want.partition(".")[2]
    if domain:
        found = await _records(session, want, ("A", "AAAA", "CNAME"))
        ips = sorted({v for _s, t, v in found if t != "CNAME"})
        if str(addr) in ips:
            forward = "match"
        elif ips:
            forward = "elsewhere"
        elif not found and await _zone_readable(session, domain) \
                and not await _records(session, f"*.{domain}", ("A", "AAAA", "CNAME")):
            forward = "missing"

    problem = None
    if current and _short(current) != _short(want):
        if now and not servers:
            problem = "changed"
        elif forward == "missing":
            problem = "no_forward"
        elif forward == "elsewhere":
            problem = "elsewhere"
    return {"ptr": addr.reverse_pointer, "servers": servers[:MAX_LIST], "now": now[:MAX_LIST],
            "forward": forward, "forward_ips": [i for i in ips if i != str(addr)][:MAX_LIST], "problem": problem}
