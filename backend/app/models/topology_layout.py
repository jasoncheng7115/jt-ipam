"""拓樸圖的儲存版面（客戶 2026-12-16：「拉好的版面可以存並設預設，才不用每次打開都重新排」）。

- 版面依檢視方式（`view`：l3 / l2 / switch / auto）分開存，內容是節點 id → 座標。節點 id 在不同篩選下不變，
  所以換了子網路篩選，同一個節點仍放在同一個位置；版面裡沒有的節點由畫面排在它連到的節點旁邊。
- `owner_id` 有值＝個人版面（只有本人看得到）；NULL＝全站版面（大家看得到，只有管理員能建立、修改、刪除）。
- 預設：每個人各自一個（`topology_layout_defaults.user_id`），管理員另外指定全站預設（user_id NULL），
  開頁面時先用自己的、沒有才用全站的、都沒有就自動排版。
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

VIEWS = ("l3", "l2", "switch", "auto")


class TopologyLayout(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "topology_layouts"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    view: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    #: {節點 id: [x, y]}
    positions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    #: NULL＝全站版面
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    #: 建立／最後修改的人（顯示用；帳號刪掉後全站版面仍在）
    updated_by: Mapped[str | None] = mapped_column(String(150))


class TopologyLayoutDefault(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "topology_layout_defaults"
    __table_args__ = (
        # 每人每種檢視一個；全站（user_id NULL）每種檢視一個
        Index("uq_topology_layout_default_user", "user_id", "view", unique=True,
              postgresql_where=text("user_id IS NOT NULL")),
        Index("uq_topology_layout_default_site", "view", unique=True, postgresql_where=text("user_id IS NULL")),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    view: Mapped[str] = mapped_column(String(16), nullable=False)
    layout_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("topology_layouts.id", ondelete="CASCADE"), nullable=False, index=True)
