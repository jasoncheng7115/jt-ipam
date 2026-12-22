"""cloudflare_security：Cloudflare Access 應用程式、網域的 TLS 設定與憑證、公開 DNS 的異動歷史

- cf_access_apps：哪些公開名稱要先登入（Access: Apps and Policies Read）
- cf_zone_security：每個網域的加密模式與憑證（Zone Settings Read、SSL and Certificates Read）
- dns_public_changes：公開 DNS 的紀錄什麼時候增減、改成什麼

Revision ID: 0264_cloudflare_security
Revises: 0263_cloudflare_tunnel
Create Date: 2026-12-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0264_cloudflare_security"
down_revision: str | None = "0263_cloudflare_tunnel"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _list(name: str) -> sa.Column:
    return sa.Column(name, JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))


def _server() -> sa.Column:
    return sa.Column("server_id", UUID(as_uuid=True), sa.ForeignKey("dns_servers.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "cf_access_apps", _id(), _server(),
        sa.Column("account_id", sa.String(64), nullable=False), sa.Column("app_id", sa.String(64), nullable=False),
        sa.Column("name", sa.Text(), nullable=False), sa.Column("type", sa.String(32), nullable=False),
        _list("hosts"), _list("policies"), sa.Column("protection", sa.String(16), nullable=False),
        sa.Column("session_duration", sa.String(32)), sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        _ts("created_at"), _ts("updated_at"),
        sa.UniqueConstraint("server_id", "app_id", name="uq_cf_access_apps_server_app"))
    op.create_table(
        "cf_zone_security", _id(),
        sa.Column("zone_id", UUID(as_uuid=True), sa.ForeignKey("dns_zones.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ssl_mode", sa.String(32)), sa.Column("min_tls_version", sa.String(8)),
        sa.Column("always_use_https", sa.Boolean()), _list("certs"),
        *(sa.Column(n, sa.DateTime(timezone=True)) for n in ("settings_at", "certs_at", "tried_at")),
        sa.UniqueConstraint("zone_id", name="uq_cf_zone_security_zone"))
    op.create_table(
        "dns_public_changes", _id(), _server(),
        sa.Column("zone", sa.Text(), nullable=False), sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.String(16), nullable=False), sa.Column("change", sa.String(16), nullable=False),
        sa.Column("before", JSONB()), sa.Column("after", JSONB()), _ts("at"))
    op.create_index("ix_dns_public_changes_server_id", "dns_public_changes", ["server_id"])
    op.create_index("ix_dns_public_changes_name", "dns_public_changes", ["name"])
    op.create_index("ix_dns_public_changes_at", "dns_public_changes", ["at"])


def downgrade() -> None:
    op.drop_table("dns_public_changes")
    op.drop_table("cf_zone_security")
    op.drop_table("cf_access_apps")
