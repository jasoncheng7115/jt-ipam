"""DrayTek Vigor 整合（Beta，依原廠文件實作、尚未實機驗證）：SSH 直連的路由器（埠、VLAN）與 VigorACS 3 清冊。

NAT、租約、發放範圍、ARP、站對站 VPN 寫進既有的共用表；這裡只建 DrayTek 自己的表。

Revision ID: 0254_draytek
Revises: 0253_vyos_openwrt
Create Date: 2026-12-02
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0254_draytek"
down_revision: str | None = "0253_vyos_openwrt"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def _router_fk() -> sa.Column:
    return sa.Column("router_id", postgresql.UUID(as_uuid=True),
                     sa.ForeignKey("draytek_routers.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "draytek_routers", _id(),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False, server_default="22"),
        sa.Column("username", sa.String(128), nullable=False),
        sa.Column("password_enc", sa.LargeBinary(), nullable=False),
        sa.Column("password_nonce", sa.LargeBinary(), nullable=False),
        sa.Column("host_key", sa.Text()),
        sa.Column("host_key_fingerprint", sa.String(128)),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("ssh_ack_by", sa.String(128)),
        sa.Column("ssh_ack_at", sa.DateTime(timezone=True)),
        sa.Column("ssh_ack_version", sa.Integer()),
        sa.Column("model", sa.String(64)),
        sa.Column("firmware", sa.String(64)),
        sa.Column("serial", sa.String(128)),
        sa.Column("sync_interval_seconds", sa.Integer(), nullable=False, server_default="900"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("dataset_status", postgresql.JSONB()),
        sa.Column("wan_status", postgresql.JSONB()),
        *[sa.Column(f, sa.Boolean(), nullable=False, server_default=sa.true())
          for f in ("sync_ports", "sync_vlans", "sync_nat", "sync_arp", "sync_dhcp", "sync_vpn")],
        sa.Column("scope_subnet_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True))),
        sa.Column("description", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "draytek_ports", _id(), _router_fk(),
        sa.Column("port", sa.String(32), nullable=False),
        sa.Column("link", sa.String(32)),
        sa.Column("speed", sa.String(32)),
        sa.Column("duplex", sa.String(32)),
        sa.Column("raw", postgresql.JSONB()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "port", name="draytek_port_unique"),
    )
    op.create_index("ix_draytek_ports_router_id", "draytek_ports", ["router_id"])
    op.create_table(
        "draytek_vlans", _id(), _router_fk(),
        sa.Column("vlan_index", sa.Integer(), nullable=False),
        sa.Column("vid", sa.Integer()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("global_enabled", sa.Boolean()),
        sa.Column("priority", sa.Integer()),
        sa.Column("members", postgresql.JSONB()),
        sa.Column("subnet", sa.String(32)),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "vlan_index", name="draytek_vlan_unique"),
    )
    op.create_index("ix_draytek_vlans_router_id", "draytek_vlans", ["router_id"])

    op.create_table(
        "draytek_acs_servers", _id(),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("username", sa.String(128), nullable=False),
        sa.Column("password_enc", sa.LargeBinary(), nullable=False),
        sa.Column("password_nonce", sa.LargeBinary(), nullable=False),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("group_name", sa.String(128)),
        sa.Column("tree_type", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("read_parameters", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sync_interval_seconds", sa.Integer(), nullable=False, server_default="900"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("dataset_status", postgresql.JSONB()),
        sa.Column("description", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "draytek_acs_devices", _id(),
        sa.Column("acs_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("draytek_acs_servers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("acs_device_id", sa.Integer(), nullable=False),
        sa.Column("device_name", sa.String(255)),
        sa.Column("serial", sa.String(128)),
        sa.Column("connection_request_url", sa.Text()),
        sa.Column("reported_ip", sa.String(64)),
        sa.Column("acs_state", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("model", sa.String(64)),
        sa.Column("firmware", sa.String(64)),
        sa.Column("wan_ip", sa.String(64)),
        sa.Column("uptime_seconds", sa.Integer()),
        sa.Column("parameters_at", sa.DateTime(timezone=True)),
        sa.Column("device_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("devices.id", ondelete="SET NULL")),
        sa.Column("raw", postgresql.JSONB()),
        sa.Column("first_seen_at", sa.DateTime(timezone=True)),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("acs_id", "acs_device_id", name="draytek_acs_device_unique"),
    )
    op.create_index("ix_draytek_acs_devices_acs_id", "draytek_acs_devices", ["acs_id"])
    op.create_index("ix_draytek_acs_devices_device_id", "draytek_acs_devices", ["device_id"])


def downgrade() -> None:
    op.drop_index("ix_draytek_acs_devices_device_id", table_name="draytek_acs_devices")
    op.drop_index("ix_draytek_acs_devices_acs_id", table_name="draytek_acs_devices")
    op.drop_table("draytek_acs_devices")
    op.drop_table("draytek_acs_servers")
    op.drop_index("ix_draytek_vlans_router_id", table_name="draytek_vlans")
    op.drop_table("draytek_vlans")
    op.drop_index("ix_draytek_ports_router_id", table_name="draytek_ports")
    op.drop_table("draytek_ports")
    op.drop_table("draytek_routers")
