"""VyOS 與 OpenWrt 整合：各自的實例、防火牆規則、群組（VyOS）／ipset（OpenWrt）。

兩家都是「路由器兼防火牆兼 DHCP 伺服器」：NAT、租約、固定配置、發放範圍寫進既有的共用表，
這裡只建各自的鏡像表。VyOS 走 REST API 金鑰；OpenWrt 走 LuCI 的 ubus JSON-RPC（帳密）。

Revision ID: 0253_vyos_openwrt
Revises: 0252_sophos
Create Date: 2026-11-29
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0253_vyos_openwrt"
down_revision: str | None = "0252_sophos"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def _instance(table: str, secret: str, flags: list[str]) -> None:
    op.create_table(
        table, _id(),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("api_url", sa.Text(), nullable=False),
        *([sa.Column("username", sa.String(128), nullable=False)] if secret == "password" else []),
        sa.Column(f"{secret}_enc", sa.LargeBinary(), nullable=False),
        sa.Column(f"{secret}_nonce", sa.LargeBinary(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.String(64)),
        sa.Column("sync_interval_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        *[sa.Column(f, sa.Boolean(), nullable=False, server_default=sa.true()) for f in flags],
        sa.Column("scope_subnet_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True))),
        sa.Column("description", sa.Text()),
        *_ts(),
    )


def _fk(parent: str) -> sa.Column:
    return sa.Column("router_id", postgresql.UUID(as_uuid=True),
                     sa.ForeignKey(f"{parent}.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    _instance("vyos_routers", "api_key", ["sync_arp", "sync_dhcp", "sync_rules", "sync_nat", "sync_vpn"])
    op.create_table(
        "vyos_rules", _id(), _fk("vyos_routers"),
        sa.Column("ruleset", sa.String(160), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(16)),
        sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("description", sa.Text()),
        sa.Column("source", sa.Text()),
        sa.Column("destination", sa.Text()),
        sa.Column("protocol", sa.String(32)),
        sa.Column("dst_port", sa.String(128)),
        sa.Column("raw", postgresql.JSONB()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "ruleset", "number", name="vyos_rule_unique"),
    )
    op.create_index("ix_vyos_rules_router_id", "vyos_rules", ["router_id"])
    op.create_table(
        "vyos_groups", _id(), _fk("vyos_routers"),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("members", postgresql.JSONB()),
        sa.Column("description", sa.Text()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "kind", "name", name="vyos_group_unique"),
    )
    op.create_index("ix_vyos_groups_router_id", "vyos_groups", ["router_id"])

    _instance("openwrt_routers", "password", ["sync_arp", "sync_dhcp", "sync_rules", "sync_nat"])
    op.create_table(
        "openwrt_rules", _id(), _fk("openwrt_routers"),
        sa.Column("section", sa.String(64), nullable=False),
        sa.Column("position", sa.Integer()),
        sa.Column("name", sa.String(255)),
        sa.Column("target", sa.String(16)),
        sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("src_zone", sa.String(64)),
        sa.Column("dest_zone", sa.String(64)),
        sa.Column("source", sa.Text()),
        sa.Column("destination", sa.Text()),
        sa.Column("proto", sa.String(64)),
        sa.Column("dest_port", sa.String(128)),
        sa.Column("raw", postgresql.JSONB()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "section", name="openwrt_rule_unique"),
    )
    op.create_index("ix_openwrt_rules_router_id", "openwrt_rules", ["router_id"])
    op.create_table(
        "openwrt_ipsets", _id(), _fk("openwrt_routers"),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("match", sa.String(64)),
        sa.Column("members", postgresql.JSONB()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("router_id", "name", name="openwrt_ipset_unique"),
    )
    op.create_index("ix_openwrt_ipsets_router_id", "openwrt_ipsets", ["router_id"])


def downgrade() -> None:
    for t, i in (("openwrt_ipsets", "ix_openwrt_ipsets_router_id"), ("openwrt_rules", "ix_openwrt_rules_router_id"),
                 ("vyos_groups", "ix_vyos_groups_router_id"), ("vyos_rules", "ix_vyos_rules_router_id")):
        op.drop_index(i, table_name=t)
        op.drop_table(t)
    op.drop_table("openwrt_routers")
    op.drop_table("vyos_routers")
