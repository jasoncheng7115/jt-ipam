"""連接埠的 VLAN 設定（0256）：寫進 device_ports 的 vlan_* 欄位。SNMP、MikroTik、LibreNMS 共用。

- 模式：有 tagged VLAN＝trunk；只有 untagged / PVID＝access；什麼都沒有＝不知道（留空，不猜）。
- 來源優先：SNMP（Q-BRIDGE / Cisco）與 MikroTik 讀得到完整成員 → 蓋掉 LibreNMS 的；LibreNMS 只有 PVID，
  只寫還沒有別人回報、或本來就是它寫的埠。
- 完整讀到一台設備時，這個來源先前寫過、這次沒回報的埠清空（VLAN 被拿掉了）；讀不完整就不清。
"""
from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.physical import DevicePort

#: 只回報 PVID 的來源（不知道 tagged，所以不判斷模式，也不蓋過讀得到完整成員的來源）
PVID_ONLY_PREFIXES = ("librenms:",)


def _vids(v: Any) -> list[int]:
    out: set[int] = set()
    for x in v if isinstance(v, list | tuple | set) else []:
        try:
            n = int(x)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= 4094:
            out.add(n)
    return sorted(out)


def normalize(pvid: Any, untagged: Any, tagged: Any, *, pvid_only: bool = False) -> dict[str, Any] | None:
    """→ {vlan_mode, pvid, untagged_vlans, tagged_vlans}；沒有任何 VLAN 資訊回 None。"""
    try:
        p = int(pvid) if pvid not in (None, "") else None
    except (TypeError, ValueError):
        p = None
    if p is not None and not 1 <= p <= 4094:
        p = None
    u, t = _vids(untagged), _vids(tagged)
    t = [x for x in t if x not in u]
    if p is None and not u and not t:
        return None
    mode = None if pvid_only else ("trunk" if t else "access")
    return {"vlan_mode": mode, "pvid": p, "untagged_vlans": None if pvid_only else u,
            "tagged_vlans": None if pvid_only else t}


async def apply(session: AsyncSession, device_id: uuid.UUID, origin: str,
                ports: dict[str, dict[str, Any]], *, complete: bool) -> dict[str, int]:
    """ports：{埠名: normalize() 的結果}。只更新這台設備上同名的埠（不新建埠：埠清單由介面同步負責）。"""
    pvid_only = origin.startswith(PVID_ONLY_PREFIXES)
    now = datetime.now(UTC)
    rows = (await session.execute(select(DevicePort).where(DevicePort.device_id == device_id))).scalars().all()
    updated = cleared = 0
    for p in rows:
        mine = p.vlan_source == origin
        other_full = p.vlan_source is not None and not mine and not p.vlan_source.startswith(PVID_ONLY_PREFIXES)
        v = ports.get(p.name)
        if v is not None:
            if pvid_only and other_full:
                continue            # 已經有讀得到完整成員的來源，PVID 不蓋過去
            for k, val in v.items():
                setattr(p, k, val)
            p.vlan_source, p.vlan_seen_at = origin, now
            updated += 1
        elif complete and mine:
            p.vlan_mode = p.pvid = p.untagged_vlans = p.tagged_vlans = None
            p.vlan_source = p.vlan_seen_at = None
            cleared += 1
    return {"vlan_ports": updated, "vlan_cleared": cleared}


async def forget(session: AsyncSession, origins: Iterable[str]) -> None:
    """刪掉整合實例時：它寫的 VLAN 欄位清空（埠本身由 release_origin_ports／reconcile 處理）。"""
    from sqlalchemy import update

    from app.core.sqlin import in_values
    await session.execute(update(DevicePort).where(in_values(DevicePort.vlan_source, set(origins))).values(
        vlan_mode=None, pvid=None, untagged_vlans=None, tagged_vlans=None, vlan_source=None, vlan_seen_at=None))
