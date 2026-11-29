"""OpenWrt 整合的資料模型（使用者 2026-11-29「先做 vyOS, OpenWrt」）。

**走 LuCI 的 ubus JSON-RPC**（uhttpd 的 `/ubus`）：先 `session login` 拿 `ubus_rpc_session`，再
`call` 各物件——`uci get`（firewall／dhcp／network 設定）、`luci-rpc getDHCPLeases`（租約）、
`file exec /sbin/ip -4 neigh show`（鄰居表，LuCI 狀態頁也是這樣讀）、`network.interface dump`（介面位址）。

帳號：可以用 root，但建議在 `/etc/config/rpcd` 開一個只有唯讀 ACL 的登入（文件附範例）。
帳號沒權限讀某一項時回 `-32002 Access denied`，那一項記錯誤、其他照常。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class OpenWrtRouter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一台 OpenWrt。"""

    __tablename__ = "openwrt_routers"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    #: LuCI 的網址（例：https://192.0.2.1）；JSON-RPC 路徑 /ubus 自動加上
    api_url: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    password_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: OpenWrt 出廠是自簽憑證（luci-ssl）→ 預設不驗
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: `system board` 回的版本（例：OpenWrt 25.12.6）
    version: Mapped[str | None] = mapped_column(String(64))

    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    sync_arp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_dhcp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_rules: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_nat: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    scope_subnet_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=True)
    description: Mapped[str | None] = mapped_column(Text)


class OpenWrtRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """防火牆規則（fw4 的 `rule` 區段）的唯讀鏡像。

    識別是 uci 的區段名稱（匿名區段是 `cfgXXXXXX`）；順序（`.index`）就是比對順序。
    埠轉發（`redirect`）不在這裡，寫進共用的 nat_translations。
    """

    __tablename__ = "openwrt_rules"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("openwrt_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    section: Mapped[str] = mapped_column(String(64), nullable=False)
    position: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str | None] = mapped_column(String(255))
    target: Mapped[str | None] = mapped_column(String(16))      # ACCEPT / REJECT / DROP / MARK…
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    src_zone: Mapped[str | None] = mapped_column(String(64))
    dest_zone: Mapped[str | None] = mapped_column(String(64))
    #: 位址或 ipset（`ipset:<名稱>`）；沒寫＝any
    source: Mapped[str | None] = mapped_column(Text)
    destination: Mapped[str | None] = mapped_column(Text)
    proto: Mapped[str | None] = mapped_column(String(64))
    dest_port: Mapped[str | None] = mapped_column(String(128))
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "section", name="openwrt_rule_unique"),)


class OpenWrtIPSet(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """防火牆的 ipset（規則與埠轉發用名稱引用它）。"""

    __tablename__ = "openwrt_ipsets"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("openwrt_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    match: Mapped[str | None] = mapped_column(String(64))
    members: Mapped[list | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "name", name="openwrt_ipset_unique"),)


__all__: list[Any] = ["OpenWrtIPSet", "OpenWrtRouter", "OpenWrtRule"]
