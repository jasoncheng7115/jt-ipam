"""relay_nodes：轉送節點（另一台主機替 jt-ipam 轉送 RDP、VNC、Sunshine 連線）

沒有任何啟用中的節點時，所有連線仍由 jt-ipam 自己處理，行為不變。

Revision ID: 0271_relay_nodes
Revises: 0270_sunshine_pairings
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0271_relay_nodes"
down_revision: str | None = "0270_sunshine_pairings"
branch_labels = None
depends_on = None

_TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "relay_nodes",
        sa.Column("id", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("public_url", sa.String(255), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("kinds", sa.ARRAY(sa.String()), server_default=sa.text("ARRAY['rdp','vnc','sunshine']::varchar[]"),
                  nullable=False),
        sa.Column("max_sessions", sa.Integer(), server_default=sa.text("20"), nullable=False),
        sa.Column("priority", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("all_subnets", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("tls_source", sa.String(16), server_default=sa.text("'managed'"), nullable=False),
        sa.Column("certificate_id", pg.UUID(as_uuid=True)),
        sa.Column("key_hash", sa.String(64)),
        sa.Column("enroll_hash", sa.String(64)),
        sa.Column("enroll_expires_at", _TS),
        sa.Column("version", sa.String(32)),
        sa.Column("protocol", sa.Integer()),
        sa.Column("tls_mode", sa.String(16)),
        sa.Column("last_seen_at", _TS),
        sa.Column("last_source_ip", sa.String(64)),
        sa.Column("status", pg.JSONB()),
        sa.Column("verified_at", _TS),
        sa.Column("verified_url", sa.String(255)),
        sa.Column("offline_notified_at", _TS),
        sa.Column("created_at", _TS, server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", _TS, server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_relay_nodes"),
        sa.UniqueConstraint("name", name="uq_relay_nodes_name"),
        sa.UniqueConstraint("key_hash", name="uq_relay_nodes_key_hash"),
        sa.UniqueConstraint("enroll_hash", name="uq_relay_nodes_enroll_hash"),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="SET NULL",
                                name="fk_relay_nodes_certificate_id_certificates"),
        sa.CheckConstraint("tls_source IN ('managed', 'file', 'self_signed')", name="ck_relay_nodes_tls_source"),
        sa.CheckConstraint("max_sessions BETWEEN 1 AND 500", name="ck_relay_nodes_max_sessions"))
    op.create_index("ix_relay_nodes_certificate_id", "relay_nodes", ["certificate_id"])
    op.create_table(
        "relay_node_scopes",
        sa.Column("node_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("object_type", sa.String(16), nullable=False),
        sa.Column("object_id", pg.UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("node_id", "object_type", "object_id", name="pk_relay_node_scopes"),
        sa.ForeignKeyConstraint(["node_id"], ["relay_nodes.id"], ondelete="CASCADE",
                                name="fk_relay_node_scopes_node_id_relay_nodes"),
        sa.CheckConstraint("object_type IN ('section', 'subnet')", name="ck_relay_node_scopes_object_type"))
    op.create_table(
        "relay_sessions",
        sa.Column("id", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("node_id", pg.UUID(as_uuid=True)),
        sa.Column("node_name", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("user_id", pg.UUID(as_uuid=True)),
        sa.Column("username", sa.String(128), nullable=False),
        sa.Column("address_id", pg.UUID(as_uuid=True)),
        sa.Column("address", sa.String(64), nullable=False),
        sa.Column("sunshine_session_id", pg.UUID(as_uuid=True)),
        sa.Column("login_session", sa.String(64)),
        sa.Column("client_ip", sa.String(64)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("stop_reason", sa.String(32)),
        sa.Column("started_at", _TS, server_default=sa.text("now()"), nullable=False),
        sa.Column("connected_at", _TS),
        sa.Column("last_beat_at", _TS, server_default=sa.text("now()"), nullable=False),
        sa.Column("ended_at", _TS),
        sa.Column("reason", sa.String(64)),
        sa.Column("detail", pg.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_relay_sessions"),
        sa.ForeignKeyConstraint(["node_id"], ["relay_nodes.id"], ondelete="SET NULL",
                                name="fk_relay_sessions_node_id_relay_nodes"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL", name="fk_relay_sessions_user_id_users"),
        sa.ForeignKeyConstraint(["address_id"], ["ip_addresses.id"], ondelete="SET NULL",
                                name="fk_relay_sessions_address_id_ip_addresses"),
        sa.ForeignKeyConstraint(["sunshine_session_id"], ["sunshine_sessions.id"], ondelete="SET NULL",
                                name="fk_relay_sessions_sunshine_session_id_sunshine_sessions"),
        sa.CheckConstraint("status IN ('connecting', 'active', 'closed', 'failed')", name="ck_relay_sessions_status"))
    op.create_index("ix_relay_sessions_live", "relay_sessions", ["node_id"],
                    postgresql_where=sa.text("status IN ('connecting', 'active')"))
    op.create_index("ix_relay_sessions_node_id", "relay_sessions", ["node_id"])
    op.create_index("ix_relay_sessions_user_id", "relay_sessions", ["user_id"])
    op.create_index("ix_relay_sessions_address_id", "relay_sessions", ["address_id"])
    op.create_index("ix_relay_sessions_sunshine_session_id", "relay_sessions", ["sunshine_session_id"])
    op.create_index("ix_relay_sessions_started_at", "relay_sessions", ["started_at"])


def downgrade() -> None:
    op.drop_table("relay_sessions")
    op.drop_table("relay_node_scopes")
    op.drop_table("relay_nodes")
