"""NAT 規則的來源 → 整合實例，只寫一份（2026-12-16）。

nat_translations.source_origin 是 `<種類>:<整合 id>`。NAT 頁與「對外開放服務」以前各有一份種類清單，
DrayTek 加進 NAT 頁時漏了另一份，客戶兩台 Vigor 在對外開放服務只看得到「draytek」，分不出是哪一台。
新增會寫 NAT 規則的整合時登記在這裡（tests/test_nat_sources.py 會抓漏登記的）。
"""
from __future__ import annotations

import importlib
import ipaddress
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values

#: 種類 → (顯示名稱, "模組:類別")
SOURCES: dict[str, tuple[str, str]] = {
    "opnsense": ("OPNsense", "app.models.firewall:OPNsenseFirewall"),
    "pfsense": ("pfSense", "app.models.pfsense:PfSenseFirewall"),
    "fortigate": ("FortiGate", "app.models.fortigate:FortiGateFirewall"),
    "paloalto": ("Palo Alto", "app.models.paloalto:PaloAltoFirewall"),
    "sophos": ("Sophos", "app.models.sophos:SophosFirewall"),
    "checkpoint": ("Check Point", "app.models.checkpoint:CheckPointServer"),
    "mikrotik": ("MikroTik", "app.models.mikrotik:MikroTikRouter"),
    "vyos": ("VyOS", "app.models.vyos:VyOSRouter"),
    "openwrt": ("OpenWrt", "app.models.openwrt:OpenWrtRouter"),
    "draytek": ("DrayTek", "app.models.draytek:DrayTekRouter"),
}


def single_address(raw: Any) -> str | None:
    """防火牆規則上寫的對外位址 → 單一位址；網段、範圍、別名、介面位址（wanip）、0.0.0.0 回 None。"""
    try:
        net = ipaddress.ip_network(str(raw or "").strip(), strict=False)
    except ValueError:
        return None
    a = net.network_address
    return None if net.num_addresses != 1 or a.is_unspecified else str(a)


def _model(kind: str) -> Any:
    mod, _, cls = SOURCES[kind][1].partition(":")
    return getattr(importlib.import_module(mod), cls)


def label(kind: str) -> str:
    return SOURCES[kind][0] if kind in SOURCES else kind


async def instance_names(session: AsyncSession) -> dict[uuid.UUID, str]:
    """每個登記的整合實例 id → 名稱（id 是 UUID，跨整合不會撞）。"""
    out: dict[uuid.UUID, str] = {}
    for kind in SOURCES:
        m = _model(kind)
        out.update({r[0]: r[1] for r in (await session.execute(select(m.id, m.name))).all()})
    return out


async def instances(session: AsyncSession) -> list[tuple[uuid.UUID, str, str]]:
    """每個登記的整合實例：(id, 名稱, 廠牌顯示名稱)，依廠牌與名稱排。"""
    out: list[tuple[uuid.UUID, str, str]] = []
    for kind in SOURCES:
        m = _model(kind)
        out += [(i, n, label(kind)) for i, n in (await session.execute(select(m.id, m.name).order_by(m.name))).all()]
    return out


async def kinds_of(session: AsyncSession, ids: set[uuid.UUID] | None) -> set[str]:
    """這些實例（None＝全部）屬於哪幾種整合。"""
    out = set()
    for kind in SOURCES if ids is None or ids else ():
        m = _model(kind)
        stmt = select(m.id).limit(1)
        if await session.scalar(stmt if ids is None else stmt.where(in_values(m.id, ids))):
            out.add(kind)
    return out


def models() -> tuple[Any, ...]:
    return tuple(_model(kind) for kind in SOURCES)


def parse_origin(origin: str | None) -> tuple[str, uuid.UUID | None]:
    """`draytek:<uuid>` → ("draytek", UUID)；手動或格式不對時 id 為 None。"""
    kind, _, rest = (origin or "manual").partition(":")
    try:
        return kind, uuid.UUID(rest) if rest else None
    except ValueError:
        return kind, None
