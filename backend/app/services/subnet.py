"""Subnet 業務邏輯：重疊偵測、巢狀計算、first_free、usage。"""

from __future__ import annotations

import ipaddress
import uuid
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.address import IPAddress
from app.models.subnet import Subnet
from app.models.vrf import VRF


class SubnetOverlap(ValueError):
    """同 VRF 內 CIDR 重疊（且該 VRF 不允許重疊）。"""


def _net(cidr: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    return ipaddress.ip_network(cidr, strict=False)


def host_count(net: ipaddress.IPv4Network | ipaddress.IPv6Network) -> int:
    """可配發主機數。

    IPv4：扣除 network + broadcast；/31、/32 特例
    IPv6：用所有位址（不扣 anycast）
    """
    if isinstance(net, ipaddress.IPv6Network):
        # IPv6：直接回傳所有位址數（封頂避免極大值）
        # 上限 2^48（一個 /80 子網）；超過視為「足夠大」回傳 2^48
        n = net.num_addresses
        return n if n <= (1 << 48) else (1 << 48)
    if net.prefixlen >= 31:
        return net.num_addresses  # /31 RFC 3021、/32 主機路由
    return net.num_addresses - 2


async def find_overlapping(
    session: AsyncSession,
    *,
    cidr: str,
    vrf_id: uuid.UUID | None,
    exclude_id: uuid.UUID | None = None,
) -> list[Subnet]:
    """同 VRF（或皆 NULL）下，找出與 cidr 有重疊的 subnet。

    用 PostgreSQL 的 `inet` 操作符 `&&`（重疊）。
    """
    # 全部走 bound param（vrf / exclude 用 NULL 判斷，避免字串拼接 SQL）
    sql = """
        SELECT id FROM subnets
         WHERE ((CAST(:vrf_id AS uuid) IS NULL AND vrf_id IS NULL)
                OR vrf_id = CAST(:vrf_id AS uuid))
           AND archived_at IS NULL
           AND cidr && CAST(:cidr AS cidr)
           AND (CAST(:exclude_id AS uuid) IS NULL
                OR id <> CAST(:exclude_id AS uuid))
    """
    params: dict[str, object | None] = {
        "cidr": cidr,
        "vrf_id": str(vrf_id) if vrf_id is not None else None,
        "exclude_id": str(exclude_id) if exclude_id is not None else None,
    }
    rows = (await session.execute(text(sql), params)).all()
    if not rows:
        return []
    ids = [row[0] for row in rows]
    result = await session.execute(select(Subnet).where(in_values(Subnet.id, ids)))
    return list(result.scalars().all())


async def has_overlapping_subnets(session: AsyncSession) -> bool:
    """全庫是否存在「同 VRF（或皆 NULL）下 CIDR 互相重疊」的子網路。

    用於提醒：有重疊網段時，未設 scope_subnet_ids 的整合（LibreNMS/Wazuh/Proxmox/
    AdGuard/DNS/OPNsense）在比對同一個 IP 字串時可能標到錯誤客戶的那一筆。
    """
    sql = """
        SELECT EXISTS (
            SELECT 1 FROM subnets a JOIN subnets b
              ON a.id < b.id
             AND ((a.vrf_id IS NULL AND b.vrf_id IS NULL) OR a.vrf_id = b.vrf_id)
             AND a.archived_at IS NULL AND b.archived_at IS NULL
             AND a.cidr && b.cidr
        )
    """
    return bool((await session.execute(text(sql))).scalar())


async def assert_no_overlap(
    session: AsyncSession,
    *,
    cidr: str,
    vrf_id: uuid.UUID | None,
    exclude_id: uuid.UUID | None = None,
    allow_overlap: bool = False,
) -> None:
    """若該 VRF 不允許重疊（allow_overlap=false 或 VRF 為 NULL），則禁止重疊新增。
    allow_overlap=True 為使用者明確允許（例如同 CIDR 但單位/地點不同）→ 直接放行。"""
    if allow_overlap:
        return
    if vrf_id is not None:
        vrf = await session.get(VRF, vrf_id)
        if vrf is not None and vrf.allow_overlap:
            return
    overlaps = await find_overlapping(
        session, cidr=cidr, vrf_id=vrf_id, exclude_id=exclude_id
    )
    if overlaps:
        existing = ", ".join(f"{s.cidr}({s.id})" for s in overlaps[:5])
        raise SubnetOverlap(
            f"CIDR {cidr} overlaps with existing subnet(s): {existing}"
        )


async def compute_master_subnet(
    session: AsyncSession,
    *,
    cidr: str,
    vrf_id: uuid.UUID | None,
    exclude_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """找出包含 cidr 的最小（最近）父 subnet — phpIPAM 巢狀邏輯。

    使用 PG 的 `>>` 操作符（嚴格包含）。
    """
    sql = """
        SELECT id FROM subnets
         WHERE ((CAST(:vrf_id AS uuid) IS NULL AND vrf_id IS NULL)
                OR vrf_id = CAST(:vrf_id AS uuid))
           AND archived_at IS NULL
           AND cidr >> CAST(:cidr AS cidr)
           AND (CAST(:exclude_id AS uuid) IS NULL
                OR id <> CAST(:exclude_id AS uuid))
         ORDER BY masklen(cidr) DESC
         LIMIT 1
    """
    params: dict[str, object | None] = {
        "cidr": cidr,
        "vrf_id": str(vrf_id) if vrf_id is not None else None,
        "exclude_id": str(exclude_id) if exclude_id is not None else None,
    }
    row = (await session.execute(text(sql), params)).first()
    return row[0] if row else None


async def get_usage(session: AsyncSession, subnet: Subnet) -> tuple[int, int, int, float]:
    """回傳 (total, used, free, used_pct)。"""
    net = _net(subnet.cidr)
    total = host_count(net)
    used = await session.scalar(
        select(func.count()).select_from(IPAddress).where(IPAddress.subnet_id == subnet.id)
    )
    used = int(used or 0)
    free = max(total - used, 0)
    used_pct = round((used / total) * 100, 2) if total else 0.0
    return total, used, free, used_pct


async def rebuild_subnet_hierarchy(session: AsyncSession) -> int:
    """依 CIDR 包含關係重算所有 subnet 的 master_subnet_id（巢狀階層）。

    建立父網段後可讓既有子網段自動歸位；匯入後也用它補階層。回傳變更筆數。
    """
    rows = (await session.execute(select(Subnet.id, Subnet.cidr, Subnet.vrf_id, Subnet.master_subnet_id))).all()
    changed = 0
    for sid, cidr, vrf_id, cur_master in rows:
        master = await compute_master_subnet(
            session, cidr=str(cidr), vrf_id=vrf_id, exclude_id=sid,
        )
        if cur_master != master:
            await session.execute(
                text("UPDATE subnets SET master_subnet_id = :m WHERE id = :s"),
                {"m": str(master) if master else None, "s": str(sid)},
            )
            changed += 1
    # 子網段繼承上層「單位」：master 有 customer、子網段 customer 為空時補上。只在同一個區段裡繼承 ——
    # 單位也是授權的來源，跨區段繼承會讓別的區段的子網路因為 CIDR 剛好被包住而換了歸屬（2027-01 源碼審查）。
    # 由淺到深反覆執行，支援多層串接（祖→父→孫），直到沒有可補的為止。
    while True:
        res = await session.execute(text(
            """
            UPDATE subnets AS c SET customer_id = p.customer_id
              FROM subnets AS p
             WHERE c.master_subnet_id = p.id
               AND c.section_id = p.section_id
               AND c.customer_id IS NULL
               AND p.customer_id IS NOT NULL
            """
        ))
        n = res.rowcount or 0
        if n <= 0:
            break
        changed += n
    return changed


#: 自動配發不給的範圍用途（GitHub issue #56）：保留（例如給 MetalLB 的 VIP）、DHCP 動態範圍（配成固定 IP 會跟租約衝突）。
#: 「其他」只是標註。只擋自動配發 —— 手動新增給警告、自動收錄（掃描、ARP）照常建記錄（範圍裡真的有設備就該有記錄）
NO_AUTO_ALLOCATE_PURPOSES = ("reserved", "dhcp")


async def blocked_ranges(session: AsyncSession, subnet_id: Any) -> list[tuple[ipaddress.IPv4Address | ipaddress.IPv6Address,
                                                                               ipaddress.IPv4Address | ipaddress.IPv6Address]]:
    """這個子網路裡不給自動配發的範圍（起, 迄，含）。"""
    rows = (await session.execute(text(
        "SELECT host(start_ip), host(end_ip) FROM ip_ranges WHERE subnet_id = :sid AND purpose = ANY(:p)"),
        {"sid": str(subnet_id), "p": list(NO_AUTO_ALLOCATE_PURPOSES)})).all()
    out = []
    for a, b in rows:
        try:
            out.append((ipaddress.ip_address(str(a)), ipaddress.ip_address(str(b))))
        except ValueError:
            continue
    return out


def _in_ranges(addr: Any, ranges: list[tuple[Any, Any]]) -> bool:
    return any(a.version == addr.version and a <= addr <= b for a, b in ranges)


async def seen_in_use(session: AsyncSession, subnet: Subnet) -> list[str]:
    """IPAM 沒有記錄、但最近看得到在用的位址（子網路指示計的「未納管」：掃描代理目擊＋ARP，7 天內）。

    配發「下一個可用」時要跳過（使用者 11-02：另一支 AI 用 MCP 找空位，拿到的位址其實有回應、有 ARP）。
    指示計早就畫出來了，只是算可用位址的地方從沒用到。"""
    from app.services.unmanaged import for_subnet, used_elsewhere
    return sorted({e["ip"] for e in await for_subnet(session, subnet.id)} | set(await used_elsewhere(session, subnet.id)))


async def find_first_free_address(
    session: AsyncSession,
    subnet: Subnet,
) -> str | None:
    """找出 subnet 內第一個可用 IP（host）。

    大網段不列舉：第一個可用的一定是網段的第一個，或緊接在已用位址、保留範圍後面，只比這些候選。

    對 IPv4：跳過 network / broadcast（/31、/32 特例除外）。
    對 IPv6：只跳過 ::（subnet anycast）。
    """
    net = _net(subnet.cidr)
    if isinstance(net, ipaddress.IPv4Network):
        if net.prefixlen >= 31:
            first = int(net.network_address)
            last = int(net.broadcast_address)
        else:
            first = int(net.network_address) + 1
            last = int(net.broadcast_address) - 1
        sql = text(
            """
            WITH used AS (
                SELECT host(ip)::inet AS ip
                  FROM ip_addresses
                 WHERE subnet_id = :sid
                UNION
                -- 冷卻中的位址也不給（2026-10-13）：新增 IP 的 API 會擋，但「配發下一個可用」、IP 申請核准、
                -- AI 工具的配發直接呼叫建立的服務 —— 不排除就會把冷卻中的位址配出去（等於繞過冷卻期）
                SELECT host(ip)::inet
                  FROM ip_cooldowns
                 WHERE subnet_id = :sid AND cleared_at IS NULL AND until > now()
                UNION
                -- 看得到在用、只是 IPAM 沒有記錄（未納管）的也不給
                SELECT unnest(CAST(:seen AS inet[]))
            ), blocked AS (
                -- 用途是保留或 DHCP 的範圍不給（issue #56）
                SELECT host(start_ip)::inet AS a, host(end_ip)::inet AS b
                  FROM ip_ranges WHERE subnet_id = :sid AND purpose = ANY(:purposes)
            ), cand AS (
                -- 第一個可用的位址，不是網段的第一個，就是緊接在某個已用位址或保留範圍後面：
                -- 只看這些，不必把整個網段列舉一遍（/8 有一千六百多萬個）
                SELECT CAST(:base AS inet) AS ip
                UNION SELECT ip + 1 FROM used WHERE ip >= CAST(:base AS inet) AND ip < CAST(:last AS inet)
                UNION SELECT b + 1 FROM blocked WHERE b >= CAST(:base AS inet) AND b < CAST(:last AS inet)
            )
            SELECT host(c.ip) AS candidate
              FROM cand c
             WHERE NOT EXISTS (SELECT 1 FROM used u WHERE u.ip = c.ip)
               AND NOT EXISTS (SELECT 1 FROM blocked r WHERE c.ip BETWEEN r.a AND r.b)
             ORDER BY c.ip
             LIMIT 1
            """
        )
        result = await session.execute(
            sql,
            {
                "sid": str(subnet.id),
                "base": str(ipaddress.IPv4Address(first)),
                "last": str(ipaddress.IPv4Address(last)),
                "purposes": list(NO_AUTO_ALLOCATE_PURPOSES),
                "seen": await seen_in_use(session, subnet),
            },
        )
        row = result.first()
        return row[0] if row else None

    # IPv6 — 範圍極大；採取「找最大現有 +1」策略，初始化為 ::1
    sql = text(
        """
        SELECT MAX(host(ip)::inet) FROM ip_addresses WHERE subnet_id = :sid
        """
    )
    max_ip = (await session.execute(sql, {"sid": str(subnet.id)})).scalar()
    candidate = (net.network_address + 1 if max_ip is None   # 第一個 host = network + 1（::）
                 else ipaddress.ip_address(str(max_ip)) + 1)
    # 冷卻中的位址跳過（見上面 IPv4 的說明）
    from app.services.ip_lifecycle import active_cooldowns
    cooling = set(await active_cooldowns(session, subnet.id)) | set(await seen_in_use(session, subnet))
    ranges = await blocked_ranges(session, subnet.id)
    while candidate in net and (str(candidate) in cooling or _in_ranges(candidate, ranges)):
        hit = next((b for a, b in ranges if a.version == candidate.version and a <= candidate <= b), None)
        candidate = hit + 1 if hit is not None else candidate + 1      # 整段跳過（IPv6 的範圍可能很大）
    if candidate not in net:
        return None
    return str(candidate)


async def find_free_addresses(
    session: AsyncSession,
    subnet: Subnet,
    *,
    count: int = 1,
    consecutive: bool = False,
    scan_limit: int = 100_000,
) -> list[str]:
    """找 subnet 內 count 個可用 IP；consecutive=True 時要求連續一段。

    IPv4：撈出已用 host 整數集合，再在 Python 掃描（scan_limit 上限避免 /8 之類爆掉）。
    IPv6：範圍過大，採序列 best-effort（從第一個可用往後取）。
    找不到足夠數量時回傳能找到的（consecutive 找不到整段則回空）。
    """
    count = max(1, count)
    net = _net(subnet.cidr)

    if isinstance(net, ipaddress.IPv4Network):
        if net.prefixlen >= 31:
            first = int(net.network_address)
            last = int(net.broadcast_address)
        else:
            first = int(net.network_address) + 1
            last = int(net.broadcast_address) - 1
        if last < first:
            return []
        used_rows = (await session.execute(
            text("SELECT host(ip)::text FROM ip_addresses WHERE subnet_id = :sid"),
            {"sid": str(subnet.id)},
        )).scalars().all()
        used: set[int] = set()
        for u in used_rows:
            try:
                used.add(int(ipaddress.IPv4Address(u)))
            except (ValueError, ipaddress.AddressValueError):
                pass
        # 冷卻中的位址也算「不可用」：它剛被釋放，外面的 DNS 快取／防火牆規則還指著它。
        # 這裡不是額外功能，是配發正確性的一部分 —— 少了它，冷卻期等於沒設。
        from app.services.ip_lifecycle import active_cooldowns
        # 看得到在用、只是 IPAM 沒有記錄的（未納管）一樣不給
        for cip in [*(await active_cooldowns(session, subnet.id)), *(await seen_in_use(session, subnet))]:
            try:
                used.add(int(ipaddress.IPv4Address(cip)))
            except (ValueError, ipaddress.AddressValueError):
                pass
        # 保留與 DHCP 範圍（issue #56）：用區間判斷，不展開成集合（DHCP 範圍可能是整個 /16）
        spans = [(int(a), int(b)) for a, b in await blocked_ranges(session, subnet.id) if a.version == 4]

        def _blocked(i: int) -> bool:
            return i in used or any(a <= i <= b for a, b in spans)

        if consecutive:
            run_start: int | None = None
            run_len = 0
            i = first
            scanned = 0
            while i <= last and scanned < scan_limit:
                if not _blocked(i):
                    if run_len == 0:
                        run_start = i
                    run_len += 1
                    if run_len == count and run_start is not None:
                        return [str(ipaddress.IPv4Address(x))
                                for x in range(run_start, run_start + count)]
                else:
                    run_len = 0
                i += 1
                scanned += 1
            return []

        out: list[str] = []
        i = first
        scanned = 0
        while i <= last and len(out) < count and scanned < scan_limit:
            if not _blocked(i):
                out.append(str(ipaddress.IPv4Address(i)))
            i += 1
            scanned += 1
        return out

    # IPv6：best-effort 序列
    base = await find_first_free_address(session, subnet)
    if base is None:
        return []
    start = ipaddress.ip_address(base)
    ranges6 = await blocked_ranges(session, subnet.id)
    out6: list[str] = []
    cand = start
    while len(out6) < count and cand in net:
        if _in_ranges(cand, ranges6):
            if consecutive:
                out6 = []                     # 連續一段不能跨過保留範圍
            cand = next(b for a, b in ranges6 if a.version == cand.version and a <= cand <= b) + 1
            continue
        out6.append(str(cand))
        cand += 1
    return out6
