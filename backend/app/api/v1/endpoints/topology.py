"""拓樸圖 endpoint：回傳 Cytoscape.js 可直接吃的 nodes/edges。"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, forbid_zero_visibility
from app.core.db import get_session
from app.services.topology import build_topology

router = APIRouter(prefix="/topology", tags=["topology"])


@router.get("", dependencies=[Depends(forbid_zero_visibility)])
async def topology(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    location_id: uuid.UUID | None = Query(None),
    subnet_id: list[uuid.UUID] | None = Query(None, description="只顯示這些子網路（可複選）"),
    include_wireless: bool = Query(True),
    include_vpn: bool = Query(True),
    include_l3: bool = Query(True),
    include_fdb: bool = Query(True, description="用 FDB 推導存取層與交換器骨幹"),
    include_vms: bool = Query(False, description="畫虛擬機與它所在的實體主機（預設關）"),
    include_tunnels: bool = Query(False, description="畫 Cloudflare Tunnel 與它發布的服務（預設關）"),
    online_only: bool = Query(False, description="只畫上線的裝置"),
) -> dict[str, Any]:
    """拓樸圖。只被授權部分物件的帳號（2026-10-09 起）也看得到，但只有看得到的裝置、子網路與
    兩端都看得到的連線；VPN、虛擬機與 Tunnel 不畫（回應的 hidden_layers）。零權限帳號仍是 403。"""
    from app.services.permission import has_global_read
    limited = not await has_global_read(session, _user)
    return await build_topology(
        session,
        user=_user,
        location_id=location_id,
        subnet_ids=subnet_id or None,
        include_wireless=include_wireless,
        include_vpn=include_vpn,
        include_l3=include_l3,
        include_fdb=include_fdb,
        include_vms=include_vms,
        include_tunnels=include_tunnels,
        online_only=online_only,
        scope_limited=limited,
    )
