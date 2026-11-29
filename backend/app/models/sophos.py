"""Sophos Firewall（SFOS v20 以後，舊稱 XG）整合的資料模型。

**走 XML API**：`POST https://<防火牆>:4444/webconsole/APIController`，表單欄位 `reqxml` 放一份
`<Request><Login>…</Login><Get><實體/></Get></Request>`。跟 PAN-OS 不同，**沒有 API 金鑰**：
每一次請求都帶帳號密碼，所以我們保管的是**密碼**（加密，AAD 綁這一列的 id）。
建議在防火牆上開一個只有唯讀權限的專用管理員。

防火牆端要先打開 API（Backup & firmware → API），並把 jt-ipam 的位址加進「Allowed IP address」；
沒加會回 534（IP 不在允許清單）、沒開會回 532（API 未啟用）—— 這兩個是新設整合最常見的錯。

SFOS 23 的 REST API 目前只開放少數功能（規則、NAT、主機物件都讀不到），所以不用它。
舊的 Sophos UTM 9 已在 2026-06-30 停止支援，不在範圍內。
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


class SophosFirewall(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一台 Sophos Firewall。"""

    __tablename__ = "sophos_firewalls"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    api_url: Mapped[str] = mapped_column(Text, nullable=False)   # 例：https://192.0.2.1:4444
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    # 密碼（AES-GCM；AAD 綁這一列的 id，見 services/sophos.py）
    password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    password_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: API 回應帶的版本（`<Response APIVersion="2200.1">`），給畫面顯示與判斷欄位差異
    api_version: Mapped[str | None] = mapped_column(String(32))

    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    # 逐項同步開關（預設保守，比照 Palo Alto：只開 ARP 與 VPN，其餘由管理員自己打開）
    sync_arp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_rules: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_nat: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_hosts: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_vpn: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default=text("true"))

    #: 限定比對的子網路；留空＝全域（重疊網段下建議設定）
    scope_subnet_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=True,
    )
    description: Mapped[str | None] = mapped_column(Text)


class SophosRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """防火牆規則的唯讀鏡像（比照 `paloalto_policies`）。

    SFOS 的規則沒有數字 id，**名稱就是識別**；規則由上而下比對，所以存回應裡的順序。
    """

    __tablename__ = "sophos_rules"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sophos_firewalls.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int | None] = mapped_column(Integer)
    #: Network（一般網路規則）／User（使用者規則）／WAF（Web 伺服器保護）
    policy_type: Mapped[str | None] = mapped_column(String(16))
    action: Mapped[str | None] = mapped_column(String(16))      # Accept / Drop / Reject
    disabled: Mapped[bool | None] = mapped_column(Boolean)
    source_zones: Mapped[str | None] = mapped_column(Text)
    dest_zones: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    destination: Mapped[str | None] = mapped_column(Text)
    service: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("firewall_id", "name", name="sophos_rule_unique"),)


class SophosHostObject(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """主機物件的唯讀鏡像：IP Host（address）、IP Host Group（group）、FQDN Host（fqdn）。"""

    __tablename__ = "sophos_host_objects"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sophos_firewalls.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="address")
    #: IP Host 的 HostType：IP／Network／IPRange／IPList；FQDN Host 為 fqdn；群組為 group
    obj_type: Mapped[str | None] = mapped_column(String(32))
    value: Mapped[str | None] = mapped_column(Text)
    members: Mapped[list | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    description: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("firewall_id", "name", "kind", name="sophos_host_unique"),)


__all__: list[Any] = ["SophosFirewall", "SophosHostObject", "SophosRule"]
