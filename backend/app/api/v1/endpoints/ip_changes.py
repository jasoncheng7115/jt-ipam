"""全域 IP 異動記錄查詢（feature B）：搜尋 / 篩選 / 分頁。

權限：依 subnet 可見性過濾（與 addresses 跨 subnet 列表一致）。admin 看全部。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser
from app.core.db import get_session
from app.core.sqlin import in_values
from app.models.ip_change_log import EVENT_TYPES, IPChangeLog
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.user import User
from app.schemas.base import Paginated
from app.schemas.ip_change_log import IPChangeLogRead
from app.services.dhcp_scope import change_log_not_dhcp
from app.services.permission import visible_ids

router = APIRouter(prefix="/ip-changes", tags=["ip-changes"])


@router.get("", response_model=Paginated[IPChangeLogRead])
async def list_ip_changes(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    q: str | None = Query(None, max_length=128, description="模糊搜尋 IP / 欄位 / 新舊值"),
    ip_id: uuid.UUID | None = Query(None),
    subnet_id: uuid.UUID | None = Query(None),
    section_id: uuid.UUID | None = Query(None, description="該區段底下所有子網路"),
    customer_id: uuid.UUID | None = Query(None,
        description="該單位的子網路（子網路沒設單位時沿用所屬區段的）"),
    event_type: str | None = Query(None),
    source: str | None = Query(None, max_length=16),
    exclude_dhcp: bool = Query(False,
        description="排除 DHCP：DHCP 範圍內、有租約或固定分配的位址，以及 DHCP 伺服器回報的記錄"),
    since: datetime | None = Query(None, description="起始時間（含）"),
    until: datetime | None = Query(None, description="結束時間（含）"),
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(50, ge=1, le=500),
    sort: str | None = Query(None, max_length=32,
        description="created_at（預設）／ip／event_type／field／source／actor"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
) -> Paginated[IPChangeLogRead]:
    stmt = select(IPChangeLog)
    count_stmt = select(func.count()).select_from(IPChangeLog)

    # 依 subnet 可見性收斂（None=萬用/admin 看全部；set=只看可見子網；已刪子網的 NULL 只給 admin）
    sub_vis = None if user.is_admin else await visible_ids(session, user=user, object_type="subnet")

    # IP 照位址比較與排序：ip_text 是 host(ip) 快照，先確認長得像位址再轉型，
    # 萬一有怪資料也不會整個查詢失敗
    ip_inet = case((IPChangeLog.ip_text.op("~")(r"^[0-9A-Fa-f:.]+(/[0-9]{1,3})?$"),
                    cast(IPChangeLog.ip_text, INET)), else_=None)
    not_dhcp = await change_log_not_dhcp(session, ip_inet) if exclude_dhcp else []

    def _apply(s: Any) -> Any:
        if sub_vis is not None:
            s = s.where(in_values(IPChangeLog.subnet_id, sub_vis)) if sub_vis else s.where(False)
        if ip_id is not None:
            s = s.where(IPChangeLog.ip_id == ip_id)
        if subnet_id is not None:
            s = s.where(IPChangeLog.subnet_id == subnet_id)
        if section_id is not None:
            s = s.where(IPChangeLog.subnet_id.in_(
                select(Subnet.id).where(Subnet.section_id == section_id)))
        if customer_id is not None:
            # 子網路自己有設單位就用它；沒設就沿用所屬區段的（側邊選單的「下層繼承單位」
            # 是同一條規則）。只比對 subnet.customer_id 會漏掉一整批只在區段層設定的站台。
            s = s.where(IPChangeLog.subnet_id.in_(
                select(Subnet.id).join(Section, Section.id == Subnet.section_id).where(
                    or_(Subnet.customer_id == customer_id,
                        and_(Subnet.customer_id.is_(None),
                             Section.customer_id == customer_id)))))
        if event_type in EVENT_TYPES:
            s = s.where(IPChangeLog.event_type == event_type)
        if source:
            # 不比對固定清單：整合一直在增加，漏列的來源以前會靜靜回傳全部
            s = s.where(IPChangeLog.source == source)
        if not_dhcp:
            s = s.where(*not_dhcp)
        if since is not None:
            s = s.where(IPChangeLog.created_at >= since)
        if until is not None:
            s = s.where(IPChangeLog.created_at <= until)
        if q:
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            s = s.where(or_(
                IPChangeLog.ip_text.ilike(pattern, escape="\\"),
                cast(IPChangeLog.field, String).ilike(pattern, escape="\\"),
                IPChangeLog.old_value.ilike(pattern, escape="\\"),
                IPChangeLog.new_value.ilike(pattern, escape="\\"),
                IPChangeLog.note.ilike(pattern, escape="\\"),
            ))
        return s

    # 欄位標題排序（使用者 2026-10-12）：伺服器端分頁，排序也要在伺服器做。IP 照位址大小排；
    # 沒有值的一律排最後；同值時新的在前
    sort_cols: dict[str, Any] = {
        "created_at": IPChangeLog.created_at, "ip": ip_inet, "event_type": IPChangeLog.event_type,
        "field": IPChangeLog.field, "source": IPChangeLog.source,
        "actor": select(User.username).where(User.id == IPChangeLog.actor_user_id).scalar_subquery(),
    }
    if sort in sort_cols:
        col = sort_cols[sort]
        stmt = _apply(stmt).order_by((col.desc() if order == "desc" else col.asc()).nulls_last(),
                                     IPChangeLog.created_at.desc(), IPChangeLog.id)
    else:
        stmt = _apply(stmt).order_by(IPChangeLog.created_at.desc(), IPChangeLog.id)
    count_stmt = _apply(count_stmt)

    total = (await session.execute(count_stmt)).scalar_one()

    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = list((await session.execute(stmt)).scalars().all())

    # 補 actor 帳號名
    actor_ids = list({r.actor_user_id for r in rows if r.actor_user_id is not None})
    name_map: dict[uuid.UUID, str] = {}
    if actor_ids:
        for uid, uname in (await session.execute(
            select(User.id, User.username).where(User.id.in_(actor_ids))  # bounded: actors on one page
        )).all():
            name_map[uid] = uname

    items = []
    for r in rows:
        m = IPChangeLogRead.model_validate(r)
        m.actor_username = name_map.get(r.actor_user_id) if r.actor_user_id else None
        items.append(m)

    return Paginated[IPChangeLogRead](
        items=items, total=total, page=page, page_size=page_size,
    )
