"""轉送節點：替 jt-ipam 轉送 RDP、VNC、Sunshine 連線的另一台主機。

瀏覽器直接連節點，節點拿票證向 jt-ipam 兌換之後才連目標。節點上不存帳號、權限與帳密；
沒有任何啟用中的節點時，全部由 jt-ipam 自己處理。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

#: 節點能處理的連線種類
KINDS = ("rdp", "vnc", "sunshine")
#: 節點的憑證從哪裡來：jt-ipam 保管的憑證／節點上的檔案／安裝時產生的自簽憑證
TLS_SOURCES = ("managed", "file", "self_signed")
#: 還在進行中的
LIVE = ("connecting", "active")


class RelayNode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "relay_nodes"
    __table_args__ = (
        CheckConstraint("tls_source IN ('managed', 'file', 'self_signed')", name="tls_source"),
        CheckConstraint("max_sessions BETWEEN 1 AND 500", name="max_sessions"),
    )

    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    # 瀏覽器連這個網址（https://主機[:埠]，沒有路徑）
    public_url: Mapped[str] = mapped_column(String(255), nullable=False)
    # 檢查清單全部通過才能打開
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default=text("false"))
    kinds: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False,
                                             server_default=text("ARRAY['rdp','vnc','sunshine']::varchar[]"))
    max_sessions: Mapped[int] = mapped_column(Integer, default=20, nullable=False, server_default=text("20"))
    # 小的優先
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False, server_default=text("100"))
    # 處理全部子網路；關閉時只處理 relay_node_scopes 列出的
    all_subnets: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default=text("true"))
    tls_source: Mapped[str] = mapped_column(String(16), default="managed", nullable=False,
                                            server_default=text("'managed'"))
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("certificates.id", ondelete="SET NULL"), index=True)

    # 節點金鑰與登記碼都只存 sha256
    key_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    enroll_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    enroll_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    version: Mapped[str | None] = mapped_column(String(32))
    protocol: Mapped[int | None] = mapped_column(Integer)
    tls_mode: Mapped[str | None] = mapped_column(String(16))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_source_ip: Mapped[str | None] = mapped_column(String(64))
    # 節點自己回報的：{components, cert, system, status_at}
    status: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # 管理員的瀏覽器實際連過這個網址（網址改了要重新測試）
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_url: Mapped[str | None] = mapped_column(String(255))
    # 離線通知只發一次，恢復時清掉
    offline_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RelayNodeScope(Base):
    """節點處理的範圍：區段（含底下所有子網路）或單一子網路。"""

    __tablename__ = "relay_node_scopes"
    __table_args__ = (CheckConstraint("object_type IN ('section', 'subnet')", name="object_type"),)

    node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("relay_nodes.id", ondelete="CASCADE"), primary_key=True)
    object_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    object_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)


class RelaySession(Base, UUIDPrimaryKeyMixin):
    """經由節點的一次連線。節點被刪除後紀錄還在（名稱另外存一份）。"""

    __tablename__ = "relay_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('connecting', 'active', 'closed', 'failed')", name="status"),
        Index("ix_relay_sessions_live", "node_id", postgresql_where=text("status IN ('connecting', 'active')")),
        Index("ix_relay_sessions_started_at", "started_at"),
    )

    node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("relay_nodes.id", ondelete="SET NULL"), index=True)
    node_name: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_addresses.id", ondelete="SET NULL"), index=True)
    address: Mapped[str] = mapped_column(String(64), nullable=False)
    # Sunshine：租約、PC 的使用權與收尾都在這一筆（services/sunshine_sessions）
    sunshine_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sunshine_sessions.id", ondelete="SET NULL"), index=True)
    # 開主控台的那個登入工作階段：登出就一起結束
    login_session: Mapped[str | None] = mapped_column(String(64))
    client_ip: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="connecting")
    # 要節點結束這條連線的原因
    stop_reason: Mapped[str | None] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_beat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                   server_default=text("now()"))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(64))
    # 稽核要用的連線內容（帳號、埠、大小；不含密碼）與流量統計
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict,
                                                   server_default=text("'{}'::jsonb"))
