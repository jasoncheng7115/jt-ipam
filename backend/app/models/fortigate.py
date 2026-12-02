"""FortiGate 整合 model —— 與 OPNsense / pfSense 分開，獨立資料表與設定。

走 FortiOS 官方 REST API（`/api/v2/monitor` 即時狀態、`/api/v2/cmdb` 設定物件），
以 API token 認證（**`Authorization: Bearer` 標頭**；不用 `?access_token=` 網址參數 ——
該形式有 PSIRT 案 FG-IR-24-268，且 FortiOS 7.4.5 / 7.6.1 起預設停用）。
token 以 AES-GCM 加密（aad 綁實例 id）。**全程唯讀，只打 GET。**

支援多 VDOM：`vdoms` 留空＝自動探索（`/api/v2/cmdb/system/vdom`），非 VDOM 模式退回 root。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class FortiGateFirewall(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """FortiGate 防火牆實例（FortiOS REST API / API token）。"""

    __tablename__ = "fortigate_firewalls"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    api_url: Mapped[str] = mapped_column(Text, nullable=False)   # 例：https://192.0.2.1（可帶自訂埠）
    # API token（AES-GCM 加密；aad 綁實例 id）
    api_token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    api_token_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # 要同步的 VDOM；留空＝自動探索全部（非 VDOM 模式的機器會退回單一 root）
    vdoms: Mapped[list[str] | None] = mapped_column(ARRAY(String(64)), nullable=True)

    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    # 逐項同步開關（DHCP 預設關，比照 pfSense：避免與區網其他 DHCP 來源互相標記）
    sync_dhcp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_dhcp_ranges: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_arp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_vpn: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_policies: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_nat: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_addresses: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: SD-WAN 成員、效能 SLA 與規則（0255；唯讀、預設開：升級後自動可用，裝置沒開 SD-WAN 就是零筆）
    sync_sdwan: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, server_default=text("true"))

    # 關聯子網路範圍（留空＝全域 IP 字串比對）；重疊網段時限定比對範圍
    scope_subnet_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=True,
    )
    description: Mapped[str | None] = mapped_column(Text)


class FortiGatePolicy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """FortiGate 防火牆政策唯讀鏡像（比照 opnsense_rules，可依 VDOM 篩選）。"""

    __tablename__ = "fortigate_policies"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    vdom: Mapped[str] = mapped_column(String(64), nullable=False, default="root")
    policyid: Mapped[str] = mapped_column(String(64), nullable=False)   # FortiOS policyid（數字，存字串保險）
    name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str | None] = mapped_column(String(16))             # enable / disable
    action: Mapped[str | None] = mapped_column(String(16))             # accept / deny
    srcintf: Mapped[str | None] = mapped_column(Text)
    dstintf: Mapped[str | None] = mapped_column(Text)
    srcaddr: Mapped[str | None] = mapped_column(Text)
    dstaddr: Mapped[str | None] = mapped_column(Text)
    service: Mapped[str | None] = mapped_column(Text)
    nat: Mapped[bool | None] = mapped_column(Boolean)
    comments: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)     # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("firewall_id", "vdom", "policyid", name="fortigate_policy_unique"),
    )


class FortiGateAddressObject(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """FortiGate 位址物件／位址群組唯讀鏡像（比照 *_synced_aliases）。"""

    __tablename__ = "fortigate_address_objects"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    vdom: Mapped[str] = mapped_column(String(64), nullable=False, default="root")
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # ipmask / iprange / fqdn / geography / addrgrp …（addrgrp 以 kind='group' 標示）
    obj_type: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="address")  # address / group
    value: Mapped[str | None] = mapped_column(Text)        # 子網路 / 範圍 / FQDN 的可讀值
    members: Mapped[list | None] = mapped_column(JSONB, nullable=True)   # type: ignore[type-arg]
    comment: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("firewall_id", "vdom", "name", "kind", name="fortigate_addr_unique"),
    )


# ─────────────────── SD-WAN（0255）───────────────────
# 設定來自 `cmdb/system/sdwan`（6.2 是 `cmdb/system/virtual-wan-link`），即時狀態來自
# `monitor/virtual-wan/health-check`（Fortinet 管理指南「SLA monitoring using the REST API」的格式）。
# 依文件實作、尚未在實機上驗證（Beta）。每輪以 VDOM 為單位整份取代；讀不到的那一段保留上一次的資料。


class FortiGateSdwanMember(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """SD-WAN 成員（一個介面加入 SD-WAN；seq-num 是 FortiOS 的成員編號）。"""

    __tablename__ = "fortigate_sdwan_members"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"), nullable=False, index=True)
    vdom: Mapped[str] = mapped_column(String(64), nullable=False, default="root")
    seq_num: Mapped[int] = mapped_column(Integer, nullable=False)
    interface: Mapped[str | None] = mapped_column(String(64))
    zone: Mapped[str | None] = mapped_column(String(64))
    #: 下一跳閘道（ISP 的閘道或對端位址；0.0.0.0＝動態，存成 None）
    gateway: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str | None] = mapped_column(String(64))
    priority: Mapped[int | None] = mapped_column(Integer)
    cost: Mapped[int | None] = mapped_column(Integer)
    weight: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("firewall_id", "vdom", "seq_num", name="fortigate_sdwan_member_unique"),)


class FortiGateSdwanHealth(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """效能 SLA（health-check）在某個成員介面上的狀態。ADVPN 捷徑（child_intfs）各自一列，parent 記母介面。"""

    __tablename__ = "fortigate_sdwan_health"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"), nullable=False, index=True)
    vdom: Mapped[str] = mapped_column(String(64), nullable=False, default="root")
    name: Mapped[str] = mapped_column(String(128), nullable=False)        # health-check 名稱
    interface: Mapped[str] = mapped_column(String(64), nullable=False)
    parent: Mapped[str | None] = mapped_column(String(64))                 # ADVPN 捷徑的母介面
    #: 設定：探測目標（可能是多個位址或 FQDN，空白分隔）、協定、SLA 門檻 [{id, latency, jitter, packetloss}]
    server: Mapped[str | None] = mapped_column(String(512))
    protocol: Mapped[str | None] = mapped_column(String(32))
    sla_targets: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    #: 即時狀態：up／down；延遲與抖動（毫秒）、遺失率（%）、符合的 SLA id
    status: Mapped[str | None] = mapped_column(String(16))
    latency_ms: Mapped[float | None] = mapped_column(Float)
    jitter_ms: Mapped[float | None] = mapped_column(Float)
    packet_loss: Mapped[float | None] = mapped_column(Float)
    sla_met: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    session_count: Mapped[int | None] = mapped_column(Integer)
    tx_bandwidth: Mapped[int | None] = mapped_column(Integer)
    rx_bandwidth: Mapped[int | None] = mapped_column(Integer)
    state_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("firewall_id", "vdom", "name", "interface", name="fortigate_sdwan_health_unique"),)


class FortiGateSdwanRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """SD-WAN 規則（service）：哪些流量依什麼策略走哪些成員。"""

    __tablename__ = "fortigate_sdwan_rules"

    firewall_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"), nullable=False, index=True)
    vdom: Mapped[str] = mapped_column(String(64), nullable=False, default="root")
    rule_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    mode: Mapped[str | None] = mapped_column(String(32))           # manual／priority／sla／load-balance…
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    src: Mapped[str | None] = mapped_column(Text)
    dst: Mapped[str | None] = mapped_column(Text)
    #: 依序的成員介面名稱（priority-members 的 seq-num 換成介面名稱）與用到的 health-check
    members: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    health_checks: Mapped[list | None] = mapped_column(JSONB)   # type: ignore[type-arg]
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("firewall_id", "vdom", "rule_id", name="fortigate_sdwan_rule_unique"),)

