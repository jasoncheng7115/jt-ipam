"""Sunshine 遠端桌面：哪些 PC 可以連、誰可以連、每一次連線的紀錄。

配對資料加密存在 sunshine_pairings，要用的時候才交給 Gateway；其他表只留編號與主機識別。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

#: 佔著 PC 的狀態：同一台 PC 同時只能有一筆（uq_sunshine_sessions_live）
LIVE_STATUSES = ("connecting", "active")
#: 還佔著 PC 的：進行中的，加上剛要到、還沒開始連的
OPEN_STATUSES = (*LIVE_STATUSES, "reserved")


class SunshineHost(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一個 IP 上的 Sunshine PC。"""

    __tablename__ = "sunshine_hosts"
    __table_args__ = (
        CheckConstraint("pair_state IN ('unpaired', 'paired', 'frozen')", name="pair_state"),
        CheckConstraint("base_port BETWEEN 1024 AND 65514", name="base_port"),
    )

    address_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_addresses.id", ondelete="CASCADE"), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default=text("false"))
    base_port: Mapped[int] = mapped_column(Integer, default=47989, nullable=False, server_default=text("47989"))
    # 核准的項目：[{id, app_id, name, note, end_mode: keep|quit, keep_seconds}]。瀏覽器只送 id，app_id 由這裡取
    apps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False,
                                                       server_default=text("'[]'::jsonb"))
    max_width: Mapped[int] = mapped_column(Integer, default=1920, nullable=False, server_default=text("1920"))
    max_height: Mapped[int] = mapped_column(Integer, default=1080, nullable=False, server_default=text("1080"))
    max_fps: Mapped[int] = mapped_column(Integer, default=60, nullable=False, server_default=text("60"))
    max_bitrate_kbps: Mapped[int] = mapped_column(Integer, default=20000, nullable=False,
                                                  server_default=text("20000"))
    # 配對（Gateway 上的編號、PC 自報的名稱與識別、配對當時的位址）
    pair_state: Mapped[str] = mapped_column(String(16), default="unpaired", nullable=False,
                                            server_default=text("'unpaired'"))
    frozen_reason: Mapped[str | None] = mapped_column(String(32))
    gateway_host_id: Mapped[int | None] = mapped_column(BigInteger)
    host_name: Mapped[str | None] = mapped_column(String(255))
    host_unique_id: Mapped[str | None] = mapped_column(String(128))
    paired_address: Mapped[str | None] = mapped_column(String(64))
    paired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_check: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # 設定的版本：兩個人同時改時，後存的那個會被擋下來
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False, server_default=text("1"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)


class SunshinePairing(Base):
    """和一台 PC 的配對：用戶端私鑰、用戶端憑證、PC 的憑證（JSON，加密）。編號就是別處的 gateway_host_id。"""

    __tablename__ = "sunshine_pairings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    address: Mapped[str] = mapped_column(String(64), nullable=False)
    http_port: Mapped[int] = mapped_column(Integer, nullable=False)
    data_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    data_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class SunshineGrant(Base, UUIDPrimaryKeyMixin):
    """誰可以連（使用者或群組）。看得到 IP、可以用 RDP／VNC 都不代表可以連，管理員也要列在這裡。"""

    __tablename__ = "sunshine_grants"
    __table_args__ = (
        CheckConstraint("(user_id IS NULL) <> (group_id IS NULL)", name="one_principal"),
        Index("uq_sunshine_grants_user", "host_id", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")),
        Index("uq_sunshine_grants_group", "host_id", "group_id", unique=True,
              postgresql_where=text("group_id IS NOT NULL")),
    )

    host_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sunshine_hosts.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), index=True)


class SunshineSession(Base, UUIDPrimaryKeyMixin):
    """一次連線。也是「這台 PC 有人在用」的鎖，以及「PC 上的程式還要不要結束」的待辦。

    IP、使用者、設定被刪掉之後紀錄還在（SET NULL），名稱另外存一份。
    """

    __tablename__ = "sunshine_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('reserved', 'connecting', 'active', 'closed', 'failed', 'expired')", name="status"),
        # 以 PC 的識別加鎖，不是 IP：同一台 PC 有兩個 IP 時也只能有一個人連
        Index("uq_sunshine_sessions_live", "host_unique_id", unique=True,
              postgresql_where=text("status IN ('connecting', 'active')")),
        Index("uq_sunshine_sessions_request", "user_id", "request_id", unique=True),
        Index("ix_sunshine_sessions_app_open", "host_unique_id", postgresql_where=text("app_open")),
        Index("ix_sunshine_sessions_created_at", "created_at"),
    )

    host_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sunshine_hosts.id", ondelete="SET NULL"), index=True)
    address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_addresses.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    address: Mapped[str] = mapped_column(String(64), nullable=False)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    host_name: Mapped[str | None] = mapped_column(String(255))
    host_unique_id: Mapped[str] = mapped_column(String(128), nullable=False)
    gateway_host_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    app_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    app_name: Mapped[str] = mapped_column(String(255), nullable=False)
    end_mode: Mapped[str] = mapped_column(String(8), nullable=False)
    keep_seconds: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    # 別的行程要這條連線結束：superseded／admin／revoked／removed。連線那邊每秒看一次
    stop_reason: Mapped[str | None] = mapped_column(String(32))
    stop_quit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default=text("false"))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=text("now()"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(String(32))
    # 協商結果與播放器每 10 秒回報一次的摘要（不含任何畫面或按鍵）
    stream: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    stats: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    # PC 上由這次連線啟動的程式還在跑；quit_at 到了就由背景工作結束它
    app_open: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default=text("false"))
    quit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quit_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default=text("0"))
    quit_error: Mapped[str | None] = mapped_column(Text)
