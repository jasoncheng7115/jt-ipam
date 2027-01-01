"""沒有納管、但看得到在用的位址（unmanaged_sightings；使用者 2026-10-06）。

寫入：掃描代理在「自動收錄」關閉時掃到 IPAM 裡沒有的活位址（scan_agents.agent_report）。
讀取：子網路的指示計（「未納管」格子）與異常偵測的「未授權 IP」。LibreNMS 的 ARP 表本來就留著
未登錄的位址（arp_entries），讀的時候一起算，不重複存。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

#: 多久沒再看到就清掉
RETENTION = timedelta(days=30)
#: 指示計上顯示多久以內看到的（更久的仍保留給異常偵測與之後再看到時接續 first_seen）
GRID_WINDOW = timedelta(days=7)
_BATCH = 1000


async def record_sightings(
    session: AsyncSession, *, source: str, source_id: uuid.UUID | None, now: datetime,
    sightings: dict[tuple[uuid.UUID, str], dict[str, Any]],
) -> int:
    """整批 upsert（同一個子網路＋位址＋來源一列）。MAC／主機名稱這次沒有就保留上次的。"""
    from app.models.unmanaged_sighting import UnmanagedSighting

    rows = [{"id": uuid.uuid4(), "subnet_id": sid, "ip": ip, "source": source, "source_id": source_id,
             "mac": v.get("mac"), "hostname": v.get("hostname"), "first_seen_at": now, "last_seen_at": now}
            for (sid, ip), v in sightings.items()]
    for i in range(0, len(rows), _BATCH):
        stmt = pg_insert(UnmanagedSighting).values(rows[i:i + _BATCH])
        ex = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            constraint="uq_unmanaged_sighting",
            set_={"last_seen_at": ex.last_seen_at, "source_id": ex.source_id,
                  "mac": func.coalesce(ex.mac, UnmanagedSighting.mac),
                  "hostname": func.coalesce(ex.hostname, UnmanagedSighting.hostname)},
        )
        await session.execute(stmt)
    return len(rows)


async def purge(session: AsyncSession, *, now: datetime | None = None) -> int:
    """30 天沒再看到的拿掉（jt-ipam-sync 每輪一次）。"""
    from app.models.unmanaged_sighting import UnmanagedSighting
    cutoff = (now or datetime.now(UTC)) - RETENTION
    res = await session.execute(delete(UnmanagedSighting).where(UnmanagedSighting.last_seen_at < cutoff))
    return int(res.rowcount or 0)


def usable_mac(mac: str | None) -> bool:
    """可以顯示的 MAC：不是全零，也不是只有第一個位元組的殘缺值（LibreNMS 偶爾給 26:00:00:00:00:00 這種）；
    也不是廣播／群播位址（第一個位元組最低位元是 1，例如 ff:ff:ff:ff:ff:ff、01:00:5e:…）—— 那不是某一台機器。"""
    if not mac:
        return False
    parts = str(mac).lower().replace("-", ":").split(":")
    if len(parts) != 6 or not any(p.strip("0") for p in parts[1:]):
        return False
    try:
        return not int(parts[0], 16) & 1
    except ValueError:
        return False


def _not_a_host(cidr: str):  # type: ignore[no-untyped-def]
    """子網路的網路位址與廣播位址（IPv4、/30 以下）→ 判斷函式；這兩個位址不對應到機器。
    路由器的 ARP 表常有它們（廣播 MAC），異常偵測早就排除（anomaly._in_scope），指示計與清單也要。"""
    import ipaddress
    net = ipaddress.ip_network(str(cidr), strict=False)
    if net.version != 4 or net.prefixlen >= 31:
        return lambda ip: False
    edges = {str(net.network_address), str(net.broadcast_address)}
    return lambda ip: ip in edges


async def for_subnet(session: AsyncSession, subnet_id: uuid.UUID, *, now: datetime | None = None,
                     window: timedelta = GRID_WINDOW, limited: bool = False) -> list[dict[str, Any]]:
    """這個子網路裡、IPAM 沒有記錄、最近看得到的位址（掃描代理目擊＋LibreNMS ARP），一個位址一筆。

    limited：結果要給只被授權部分子網路的帳號看。別的單位有更大的網段裝得下這裡時，沒有歸屬的 ARP 不給。"""
    from app.models.address import IPAddress
    from app.models.subnet import Subnet
    from app.models.unmanaged_sighting import UnmanagedSighting

    since = (now or datetime.now(UTC)) - window
    out: dict[str, dict[str, Any]] = {}
    cidr = await session.scalar(select(Subnet.cidr).where(Subnet.id == subnet_id))
    edge = _not_a_host(str(cidr)) if cidr is not None else (lambda ip: False)

    def _merge(ip: str, source: str, last: datetime | None, mac: str | None, hostname: str | None) -> None:
        if edge(ip):
            return
        mac = mac if usable_mac(mac) else None
        e = out.setdefault(ip, {"ip": ip, "last_seen_at": None, "sources": set(), "mac": None, "hostname": None})
        e["sources"].add(source)
        if last and (e["last_seen_at"] is None or last > e["last_seen_at"]):
            e["last_seen_at"] = last
            e["mac"] = mac or e["mac"]
            e["hostname"] = hostname or e["hostname"]
        e["mac"] = e["mac"] or mac
        e["hostname"] = e["hostname"] or hostname

    s_host = func.host(UnmanagedSighting.ip)
    reg_s = select(IPAddress.id).where(IPAddress.subnet_id == subnet_id, func.host(IPAddress.ip) == s_host).exists()
    for ip, source, last, mac, hostname in (await session.execute(
            select(s_host, UnmanagedSighting.source, UnmanagedSighting.last_seen_at,
                   UnmanagedSighting.mac, UnmanagedSighting.hostname)
            .where(UnmanagedSighting.subnet_id == subnet_id, UnmanagedSighting.last_seen_at >= since, ~reg_s))).all():
        _merge(str(ip), str(source), last, mac, hostname)

    # ARP：防火牆、掃描代理的列有 subnet_id（界定了範圍）；LibreNMS 的列沒有 —— 只有當這個子網路是包含該位址、
    # 唯一最細的那一個時才算它的（重疊網段分不出是哪一邊，不猜）。以前只看 subnet_id，LibreNMS 看到的位址從沒合併進來，
    # 掃描代理跟遠端子網路不在同一個二層網路時就永遠沒有 MAC（使用者 2026-10-07）。
    # 同一個位址同一個來源取最新的那筆（以前取字串最大的 MAC，跟時間無關）
    alone = not await _shared_by_others(session, subnet_id, vrf_only=not limited)
    rows = (await session.execute(text("""
        SELECT DISTINCT ON (host(e.ip), e.source) host(e.ip) AS ip, e.source, e.last_seen_at, e.mac::text AS mac
          FROM arp_entries e JOIN subnets s ON s.id = :sid
         WHERE e.last_seen_at >= :since AND e.ip << s.cidr
           AND (e.subnet_id = :sid OR (:alone AND e.subnet_id IS NULL AND NOT EXISTS (
                 SELECT 1 FROM subnets o WHERE o.id <> s.id AND o.archived_at IS NULL
                    AND o.cidr >>= e.ip AND masklen(o.cidr) >= masklen(s.cidr))))
           AND NOT EXISTS (SELECT 1 FROM ip_addresses a WHERE a.subnet_id = :sid AND host(a.ip) = host(e.ip))
         ORDER BY host(e.ip), e.source, e.last_seen_at DESC
    """), {"sid": subnet_id, "since": since, "alone": alone})).all()
    for ip, source, last, mac in rows:
        _merge(str(ip), f"arp:{source}", last, mac if usable_mac(mac) else None, None)

    res = []
    for e in out.values():
        e["sources"] = sorted(e["sources"])
        e["last_seen_at"] = e["last_seen_at"].isoformat() if e["last_seen_at"] else None
        res.append(e)
    return res


async def _shared_by_others(session: AsyncSession, subnet_id: uuid.UUID, *, vrf_only: bool = False) -> bool:
    """有沒有別的單位登記了更大、裝得下整個子網路的網段：VRF 或區段不同，或那一邊的客戶不是這一邊的客戶。

    客戶沒直接填的，算區段的客戶（權限也是這樣繼承的）；大網段整個沒有客戶時，沒有別的單位可言，不算。
    比較細不代表位址是這一邊的。上層網段也照樣看：上層是依範圍與 VRF 自動算的，不代表同一個單位（2027-01 源碼審查）。

    vrf_only：問的是「這個位址有沒有人在用」（配發、指示計），不是「誰可以看」。同一個 VRF 裡不管登記在誰名下都是同一個位址，
    只有別的 VRF 才是另一個。"""
    return bool(await session.scalar(text("""
        SELECT EXISTS (
          SELECT 1 FROM subnets o JOIN sections os ON os.id = o.section_id, subnets s JOIN sections ss ON ss.id = s.section_id
           WHERE s.id = :sid AND o.cidr >> s.cidr AND o.archived_at IS NULL
             AND (o.vrf_id IS DISTINCT FROM s.vrf_id
                  OR (NOT :vrf_only AND (o.section_id <> s.section_id
                      OR (COALESCE(o.customer_id, os.customer_id) IS NOT NULL
                          AND COALESCE(o.customer_id, os.customer_id) IS DISTINCT FROM COALESCE(s.customer_id, ss.customer_id))))))
    """), {"sid": subnet_id, "vrf_only": vrf_only}))


async def owner_of(session: AsyncSession, subnet_id: uuid.UUID | None, customer_id: uuid.UUID | None = None) -> uuid.UUID | None:
    """一個位址屬於哪個客戶：自己的 → 子網路的 → 區段的（權限也是這樣繼承的）。"""
    if customer_id is not None or subnet_id is None:
        return customer_id
    return await session.scalar(text("""
        SELECT COALESCE(s.customer_id, c.customer_id) FROM subnets s JOIN sections c ON c.id = s.section_id WHERE s.id = :sid
    """), {"sid": subnet_id})


async def ip_is_enough(session: AsyncSession, user: Any, subnet_id: uuid.UUID | None, ip: str | None) -> bool:
    """外部系統的資料只靠 IP 對到這個位址時，可不可以給這個人看：各單位的網段可以重複，只被授權部分子網路的帳號
    要這個子網路是唯一裝得下這個 IP 的最細一層，否則可能是別人那台的資料。"""
    from app.services.permission import visible_ids
    if not ip or await visible_ids(session, user=user, object_type="subnet") is None:
        return bool(ip)
    return subnet_id is not None and await sole_container(session, subnet_id, ip)


async def device_ip_is_enough(session: AsyncSession, user: Any, device_id: uuid.UUID, ip: str | None) -> bool:
    """裝置的主要 IP 可不可以拿去對虛擬機（見 ip_is_enough）：看這台裝置自己登記的那一筆 IP 在哪個子網路。"""
    from app.models.address import IPAddress
    sid = await session.scalar(select(IPAddress.subnet_id).where(
        IPAddress.device_id == device_id, func.host(IPAddress.ip) == ip).limit(1)) if ip else None
    return await ip_is_enough(session, user, sid, ip)


async def used_elsewhere(session: AsyncSession, subnet_id: uuid.UUID, *, window: timedelta = GRID_WINDOW) -> list[str]:
    """同一個 VRF 裡，登記在上層或下層子網路名下的目擊：對配發來說就是有人在用（for_subnet 只看這個子網路自己的）。

    範圍完全一樣的另一個子網路不算：沒有設 VRF 的站台用它登記另一個單位的同一段網路，不是同一個位址。"""
    return [str(ip) for (ip,) in (await session.execute(text("""
        SELECT DISTINCT host(e.ip)
          FROM subnets s
          JOIN subnets o ON o.id <> s.id AND o.archived_at IS NULL AND o.vrf_id IS NOT DISTINCT FROM s.vrf_id
                        AND (o.cidr >> s.cidr OR o.cidr << s.cidr)
          JOIN (SELECT ip, subnet_id, last_seen_at FROM arp_entries
                UNION ALL SELECT ip, subnet_id, last_seen_at FROM unmanaged_sightings) e ON e.subnet_id = o.id
         WHERE s.id = :sid AND e.ip << s.cidr AND e.last_seen_at >= :since
    """), {"sid": subnet_id, "since": datetime.now(UTC) - window})).all()]


async def sole_container(session: AsyncSession, subnet_id: uuid.UUID, ip: str, *, vrf_only: bool = False) -> bool:
    """這個子網路是不是包含該位址、唯一最細的那一個（同樣細或更細的其他子網路都不包含它）。

    沒有子網路歸屬的資料（LibreNMS 的 ARP、沒對到 IP 記錄的 DHCP 固定分配）只在這時候才算這個子網路的：
    重疊網段（不同客戶共用 198.51.100.0/24）分不出是哪一邊，不猜（規則同 for_subnet 的 ARP）。
    別的單位登記了更大的網段也一樣分不出來，見 _shared_by_others。"""
    if await _shared_by_others(session, subnet_id, vrf_only=vrf_only):
        return False
    others = await session.scalar(text("""
        SELECT count(*) FROM subnets o, subnets s
         WHERE s.id = :sid AND o.id <> s.id AND o.archived_at IS NULL
           AND o.cidr >>= CAST(:ip AS inet) AND masklen(o.cidr) >= masklen(s.cidr)
    """), {"sid": subnet_id, "ip": ip})
    return not others
