"""FortiGate SD-WAN：成員、效能 SLA（health-check）狀態與 SD-WAN 規則（Beta，依 Fortinet 文件實作、尚未實機驗證）。

`sync_sdwan` 預設開（server_default true）：升級後既有的 FortiGate 自動開始讀；裝置沒開 SD-WAN 就是零筆。

Revision ID: 0255_fortigate_sdwan
Revises: 0254_draytek
Create Date: 2026-12-02
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0255_fortigate_sdwan"
down_revision: str | None = "0254_draytek"
branch_labels = None
depends_on = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firewall_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("fortigate_firewalls.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vdom", sa.String(64), nullable=False, server_default="root"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def upgrade() -> None:
    op.add_column("fortigate_firewalls",
                  sa.Column("sync_sdwan", sa.Boolean(), nullable=False, server_default=sa.text("true")))

    op.create_table(
        "fortigate_sdwan_members", *_common(),
        sa.Column("seq_num", sa.Integer(), nullable=False),
        sa.Column("interface", sa.String(64)),
        sa.Column("zone", sa.String(64)),
        sa.Column("gateway", sa.String(64)),
        sa.Column("source", sa.String(64)),
        sa.Column("priority", sa.Integer()),
        sa.Column("cost", sa.Integer()),
        sa.Column("weight", sa.Integer()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("comment", sa.Text()),
        sa.UniqueConstraint("firewall_id", "vdom", "seq_num", name="fortigate_sdwan_member_unique"),
    )
    op.create_index("ix_fortigate_sdwan_members_firewall_id", "fortigate_sdwan_members", ["firewall_id"])

    op.create_table(
        "fortigate_sdwan_health", *_common(),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("interface", sa.String(64), nullable=False),
        sa.Column("parent", sa.String(64)),
        sa.Column("server", sa.String(512)),
        sa.Column("protocol", sa.String(32)),
        sa.Column("sla_targets", postgresql.JSONB()),
        sa.Column("status", sa.String(16)),
        sa.Column("latency_ms", sa.Float()),
        sa.Column("jitter_ms", sa.Float()),
        sa.Column("packet_loss", sa.Float()),
        sa.Column("sla_met", postgresql.JSONB()),
        sa.Column("session_count", sa.Integer()),
        sa.Column("tx_bandwidth", sa.Integer()),
        sa.Column("rx_bandwidth", sa.Integer()),
        sa.Column("state_changed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("firewall_id", "vdom", "name", "interface", name="fortigate_sdwan_health_unique"),
    )
    op.create_index("ix_fortigate_sdwan_health_firewall_id", "fortigate_sdwan_health", ["firewall_id"])

    op.create_table(
        "fortigate_sdwan_rules", *_common(),
        sa.Column("rule_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255)),
        sa.Column("mode", sa.String(32)),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("src", sa.Text()),
        sa.Column("dst", sa.Text()),
        sa.Column("members", postgresql.JSONB()),
        sa.Column("health_checks", postgresql.JSONB()),
        sa.UniqueConstraint("firewall_id", "vdom", "rule_id", name="fortigate_sdwan_rule_unique"),
    )
    op.create_index("ix_fortigate_sdwan_rules_firewall_id", "fortigate_sdwan_rules", ["firewall_id"])


def downgrade() -> None:
    op.drop_table("fortigate_sdwan_rules")
    op.drop_table("fortigate_sdwan_health")
    op.drop_table("fortigate_sdwan_members")
    op.drop_column("fortigate_firewalls", "sync_sdwan")
