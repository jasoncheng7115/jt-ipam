"""VyOS 整合的資料模型（使用者 2026-11-29「先做 vyOS, OpenWrt」）。

**走 HTTPS REST API**（`service https api`）：`POST /retrieve`（op=showConfig）讀設定、`POST /show`（op=show）
跑唯讀的操作指令（`show arp`、`show dhcp server leases`、`show vpn ipsec connections`）。認證是 API 金鑰
（設定裡 `service https api keys id <名稱> key <金鑰>`），每次請求帶在表單的 `key` 欄位。

VyOS 的 API 金鑰**沒有權限等級**：拿到金鑰就能 `/configure`。jt-ipam 只呼叫 `/retrieve`、`/show`、`/info`，
從不呼叫會改設定的端點（services/vyos.py 守門測試）。建議另開一把只給 jt-ipam 的金鑰，並用
`service https allow-client address` 限定來源。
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class VyOSRouter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一台 VyOS。"""

    __tablename__ = "vyos_routers"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    api_url: Mapped[str] = mapped_column(Text, nullable=False)          # 例：https://192.0.2.1
    # API 金鑰（AES-GCM；AAD 綁這一列的 id，見 services/vyos.py）
    api_key_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    api_key_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: VyOS 出廠是自簽憑證 → 預設不驗；有正式憑證的站台自己打開
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: `/info` 回的版本（1.3／1.4／1.5／rolling 的設定樹不同，解析時用得到）
    version: Mapped[str | None] = mapped_column(String(64))

    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    sync_arp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_dhcp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_rules: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_nat: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_vpn: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default=text("true"))

    scope_subnet_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=True)
    description: Mapped[str | None] = mapped_column(Text)


class VyOSRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """防火牆規則的唯讀鏡像。識別是「規則集＋編號」（`ipv4 forward filter` 的 10 號）。"""

    __tablename__ = "vyos_rules"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vyos_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    #: 規則集：`ipv4 forward filter`、`ipv4 name LAN-IN`、`ipv6 input filter`；1.3 是 `name LAN-IN`
    ruleset: Mapped[str] = mapped_column(String(160), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str | None] = mapped_column(String(16))
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    #: 來源／目的：位址或群組（`group:servers`），沒寫＝any
    source: Mapped[str | None] = mapped_column(Text)
    destination: Mapped[str | None] = mapped_column(Text)
    protocol: Mapped[str | None] = mapped_column(String(32))
    dst_port: Mapped[str | None] = mapped_column(String(128))
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "ruleset", "number", name="vyos_rule_unique"),)


class VyOSGroup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """防火牆群組：address-group／network-group（位址），port-group、domain-group 也收（顯示用）。"""

    __tablename__ = "vyos_groups"

    router_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vyos_routers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    #: address-group／network-group／ipv6-address-group／ipv6-network-group／port-group／domain-group
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    members: Mapped[list | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    description: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("router_id", "kind", "name", name="vyos_group_unique"),)


__all__: list[Any] = ["VyOSGroup", "VyOSRouter", "VyOSRule"]
