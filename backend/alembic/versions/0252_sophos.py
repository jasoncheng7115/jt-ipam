"""Sophos Firewall 整合（Beta）：實例 / 防火牆規則 / 主機物件三張表。

比照 Palo Alto 的形狀。差別在 SFOS 的 XML API 沒有金鑰，每次請求都帶帳密，
所以存的是加密過的密碼；版本號從回應的 `APIVersion` 讀，只給顯示用。

Revision ID: 0252_sophos
Revises: 0251_cable_suggestion_fk_index
Create Date: 2026-11-28
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0252_sophos"
down_revision: str | None = "0251_cable_suggestion_fk_index"
branch_labels = None
depends_on = None


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def upgrade() -> None:
    op.create_table(
        "sophos_firewalls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("api_url", sa.Text(), nullable=False),
        sa.Column("username", sa.String(128), nullable=False),
        sa.Column("password_enc", sa.LargeBinary(), nullable=False),
        sa.Column("password_nonce", sa.LargeBinary(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("api_version", sa.String(32)),
        sa.Column("sync_interval_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("sync_arp", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sync_rules", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sync_nat", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sync_hosts", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sync_vpn", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("scope_subnet_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True))),
        sa.Column("description", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "sophos_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firewall_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("sophos_firewalls.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("position", sa.Integer()),
        sa.Column("policy_type", sa.String(16)),
        sa.Column("action", sa.String(16)),
        sa.Column("disabled", sa.Boolean()),
        sa.Column("source_zones", sa.Text()),
        sa.Column("dest_zones", sa.Text()),
        sa.Column("source", sa.Text()),
        sa.Column("destination", sa.Text()),
        sa.Column("service", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("raw", postgresql.JSONB()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("firewall_id", "name", name="sophos_rule_unique"),
    )
    op.create_index("ix_sophos_rules_firewall_id", "sophos_rules", ["firewall_id"])
    op.create_table(
        "sophos_host_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firewall_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("sophos_firewalls.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="address"),
        sa.Column("obj_type", sa.String(32)),
        sa.Column("value", sa.Text()),
        sa.Column("members", postgresql.JSONB()),
        sa.Column("description", sa.Text()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("firewall_id", "name", "kind", name="sophos_host_unique"),
    )
    op.create_index("ix_sophos_host_objects_firewall_id", "sophos_host_objects", ["firewall_id"])


def downgrade() -> None:
    op.drop_index("ix_sophos_host_objects_firewall_id", table_name="sophos_host_objects")
    op.drop_table("sophos_host_objects")
    op.drop_index("ix_sophos_rules_firewall_id", table_name="sophos_rules")
    op.drop_table("sophos_rules")
    op.drop_table("sophos_firewalls")
