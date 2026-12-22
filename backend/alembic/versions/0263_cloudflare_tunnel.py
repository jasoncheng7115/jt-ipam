"""cloudflare_tunnel：Cloudflare Tunnel（唯讀拉取）

- cf_tunnels／cf_tunnel_ingress／cf_tunnel_routes
- dns_servers.feature_status：選用功能（Tunnel…）讀得到嗎；token 少一項權限不算同步失敗，但要看得到

Revision ID: 0263_cloudflare_tunnel
Revises: 0262_cloudflare_dns
Create Date: 2026-12-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import CIDR, JSONB, UUID

revision: str = "0263_cloudflare_tunnel"
down_revision: str | None = "0262_cloudflare_dns"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _tunnel_ref() -> sa.Column:
    return sa.Column("tunnel_ref", UUID(as_uuid=True), sa.ForeignKey("cf_tunnels.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.add_column("dns_servers", sa.Column("feature_status", JSONB(), nullable=True))
    op.create_table(
        "cf_tunnels", _id(),
        sa.Column("server_id", UUID(as_uuid=True), sa.ForeignKey("dns_servers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(64), nullable=False), sa.Column("account_name", sa.Text()),
        sa.Column("tunnel_id", sa.String(64), nullable=False), sa.Column("name", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("config_source", sa.String(16)),
        sa.Column("config_ok", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        *(sa.Column(n, sa.DateTime(timezone=True))
          for n in ("config_checked_at", "cf_created_at", "active_at", "inactive_at", "last_seen_at")),
        sa.Column("connectors", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("host_ip_id", UUID(as_uuid=True), sa.ForeignKey("ip_addresses.id", ondelete="SET NULL")),
        _ts("created_at"), _ts("updated_at"),
        sa.UniqueConstraint("server_id", "tunnel_id", name="uq_cf_tunnels_server_tunnel"))
    op.create_index("ix_cf_tunnels_tunnel_id", "cf_tunnels", ["tunnel_id"])
    op.create_index("ix_cf_tunnels_host_ip_id", "cf_tunnels", ["host_ip_id"])
    op.create_table(
        "cf_tunnel_ingress", _id(), _tunnel_ref(),
        sa.Column("position", sa.Integer(), nullable=False), sa.Column("hostname", sa.Text()), sa.Column("path", sa.Text()),
        sa.Column("service", sa.Text(), nullable=False), sa.Column("scheme", sa.String(16), nullable=False),
        sa.Column("host", sa.Text()), sa.Column("port", sa.Integer()),
        sa.Column("no_tls_verify", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("access_required", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.create_index("ix_cf_tunnel_ingress_tunnel_ref", "cf_tunnel_ingress", ["tunnel_ref"])
    op.create_table(
        "cf_tunnel_routes", _id(), _tunnel_ref(),
        sa.Column("network", CIDR(), nullable=False), sa.Column("comment", sa.Text()), sa.Column("virtual_network", sa.Text()))
    op.create_index("ix_cf_tunnel_routes_tunnel_ref", "cf_tunnel_routes", ["tunnel_ref"])


def downgrade() -> None:
    op.drop_table("cf_tunnel_routes")
    op.drop_table("cf_tunnel_ingress")
    op.drop_table("cf_tunnels")
    op.drop_column("dns_servers", "feature_status")
