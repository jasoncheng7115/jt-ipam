"""Cloudflare Tunnel 的資料表（0263；使用者 2026-12-22），以及 Access、網域 TLS、公開 DNS 異動（0264）。

掛在公開 DNS 的整合（`dns_servers.type = cloudflare`）底下，用同一個 token；token 沒有
`Cloudflare Tunnel: Read` 時這幾張表就是空的（狀況記在 `dns_servers.feature_status`）。

- `cf_tunnels`：一條 tunnel。`host_ip_id` 是使用者指定「cloudflared 跑在哪台」，同步不動它
- `cf_tunnel_ingress`：對外發布的服務（主機名稱 → 內部服務），照順序，第一條符合的生效
- `cf_tunnel_routes`：經 tunnel 給 WARP 使用者連的內部網段
內部服務對到哪一台主機是讀的時候才算（services/cloudflare_tunnel.load）：IP 記錄隨時會變，存下來就會過期。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import CIDR, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CfTunnel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "cf_tunnels"

    server_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dns_servers.id", ondelete="CASCADE"), nullable=False)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    account_name: Mapped[str | None] = mapped_column(Text)
    #: Cloudflare 的 tunnel UUID（公開 DNS 的 CNAME 是 `<tunnel_id>.cfargotunnel.com`）
    tunnel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    #: healthy／degraded（還能用，連線數不足）／down（沒有連線）／inactive（從沒連過）
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    #: cloudflare（在 Zero Trust 後台設定）／local（主機上的 config.yml）
    config_source: Mapped[str | None] = mapped_column(String(16))
    #: 服務清單讀到了沒有；false＝不知道發布了什麼，不等於沒有發布
    config_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    #: 最近一次逐條讀取（服務清單與連線端，成功與否都算）：每輪從最久沒讀的開始
    config_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cf_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inactive_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: 正在連線的 cloudflared：[{id, version, arch, origin_ip, colos, since}]；origin_ip 是它連出來的公網位址
    connectors: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    #: 使用者指定的「cloudflared 跑在哪台」
    host_ip_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_addresses.id", ondelete="SET NULL"), index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("server_id", "tunnel_id", name="uq_cf_tunnels_server_tunnel"),)


class CfTunnelIngress(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "cf_tunnel_ingress"

    tunnel_ref: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cf_tunnels.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    #: 空＝全部的名稱（最後那條）
    hostname: Mapped[str | None] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(Text)
    service: Mapped[str] = mapped_column(Text, nullable=False)
    scheme: Mapped[str] = mapped_column(String(16), nullable=False)
    host: Mapped[str | None] = mapped_column(Text)
    port: Mapped[int | None] = mapped_column(Integer)
    no_tls_verify: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    #: cloudflared 自己驗證 Cloudflare Access 的登入（originRequest.access.required）
    access_required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class CfTunnelRoute(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "cf_tunnel_routes"

    tunnel_ref: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cf_tunnels.id", ondelete="CASCADE"), nullable=False, index=True)
    network: Mapped[str] = mapped_column(CIDR, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    virtual_network: Mapped[str | None] = mapped_column(Text)


class CfAccessApp(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Cloudflare Access 的應用程式：連到這些名稱要先通過哪些政策（0264）。"""
    __tablename__ = "cf_access_apps"

    server_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dns_servers.id", ondelete="CASCADE"), nullable=False)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    app_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    #: 保護的「主機名稱[/路徑]」，可以有萬用字元
    hosts: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    #: [{name, decision, everyone}]，照優先序；everyone＝對所有人、沒有其他必要條件
    policies: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    #: login／everyone／bypass／service（services/cloudflare_access.classify）
    protection: Mapped[str] = mapped_column(String(16), nullable=False)
    session_duration: Mapped[str | None] = mapped_column(String(32))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("server_id", "app_id", name="uq_cf_access_apps_server_app"),)


class CfZoneSecurity(Base, UUIDPrimaryKeyMixin):
    """網域在 Cloudflare 邊緣的 TLS 設定與憑證（0264）。沒有這項權限的欄位是空的＝不知道。"""
    __tablename__ = "cf_zone_security"

    zone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dns_zones.id", ondelete="CASCADE"), nullable=False)
    #: off／flexible／full／strict／origin_pull：Cloudflare 到來源站怎麼加密
    ssl_mode: Mapped[str | None] = mapped_column(String(32))
    min_tls_version: Mapped[str | None] = mapped_column(String(8))
    always_use_https: Mapped[bool | None] = mapped_column(Boolean)
    #: [{type, status, hosts, issuer, expires_at}]
    certs: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    settings_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    certs_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: 最近一次嘗試（成功與否都算）：每輪從最久沒試的網域開始
    tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("zone_id", name="uq_cf_zone_security_zone"),)


class DNSPublicChange(Base, UUIDPrimaryKeyMixin):
    """公開 DNS 的異動（0264）。zone 用文字：網域移走之後，歷史還要看得懂。"""
    __tablename__ = "dns_public_changes"

    server_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dns_servers.id", ondelete="CASCADE"), nullable=False, index=True)
    zone: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    #: 紀錄類型；整個網域出現或消失時是 ZONE
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    #: added／removed／changed
    change: Mapped[str] = mapped_column(String(16), nullable=False)
    #: {values: [...], proxied}；ZONE 是 {records: 筆數}
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"), index=True)
