"""sunshine：Sunshine 瀏覽器遠端桌面

- sunshine_hosts：哪些 IP 上的 PC 可以連、核准的項目、畫質上限、配對狀態
- sunshine_grants：誰可以連（使用者或群組）
- sunshine_sessions：每次連線；同一台 PC 同時只能有一筆進行中（部分唯一索引）

Revision ID: 0265_sunshine
Revises: 0264_cloudflare_security
Create Date: 2026-12-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0265_sunshine"
down_revision: str | None = "0264_cloudflare_security"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _ts(name: str, *, now: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not now, server_default=sa.func.now() if now else None)


def _fk(name: str, target: str, ondelete: str, *, nullable: bool = True, **kw) -> sa.Column:
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable, **kw)


def _int(name: str, default: int) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False, server_default=sa.text(str(default)))


def _flag(name: str) -> sa.Column:
    return sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("false"))


def upgrade() -> None:
    op.create_table(
        "sunshine_hosts", _id(),
        _fk("address_id", "ip_addresses.id", "CASCADE", nullable=False),
        _flag("enabled"), _int("base_port", 47989),
        sa.Column("apps", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        _int("max_width", 1920), _int("max_height", 1080), _int("max_fps", 60), _int("max_bitrate_kbps", 20000),
        sa.Column("pair_state", sa.String(16), nullable=False, server_default=sa.text("'unpaired'")),
        sa.Column("frozen_reason", sa.String(32)), sa.Column("gateway_host_id", sa.BigInteger()),
        sa.Column("host_name", sa.String(255)), sa.Column("host_unique_id", sa.String(128)),
        sa.Column("paired_address", sa.String(64)), _ts("paired_at"), _ts("last_check_at"),
        sa.Column("last_check", JSONB()), _int("revision", 1), _fk("updated_by", "users.id", "SET NULL"),
        _ts("created_at", now=True), _ts("updated_at", now=True),
        sa.UniqueConstraint("address_id", name="uq_sunshine_hosts_address_id"),
        sa.CheckConstraint("pair_state IN ('unpaired', 'paired', 'frozen')", name="ck_sunshine_hosts_pair_state"),
        sa.CheckConstraint("base_port BETWEEN 1024 AND 65514", name="ck_sunshine_hosts_base_port"))
    op.create_table(
        "sunshine_grants", _id(),
        _fk("host_id", "sunshine_hosts.id", "CASCADE", nullable=False),
        _fk("user_id", "users.id", "CASCADE"), _fk("group_id", "groups.id", "CASCADE"),
        sa.CheckConstraint("(user_id IS NULL) <> (group_id IS NULL)", name="ck_sunshine_grants_one_principal"))
    op.create_index("ix_sunshine_hosts_updated_by", "sunshine_hosts", ["updated_by"])
    op.create_index("ix_sunshine_grants_user_id", "sunshine_grants", ["user_id"])
    op.create_index("ix_sunshine_grants_group_id", "sunshine_grants", ["group_id"])
    op.create_index("uq_sunshine_grants_user", "sunshine_grants", ["host_id", "user_id"], unique=True,
                    postgresql_where=sa.text("user_id IS NOT NULL"))
    op.create_index("uq_sunshine_grants_group", "sunshine_grants", ["host_id", "group_id"], unique=True,
                    postgresql_where=sa.text("group_id IS NOT NULL"))
    op.create_table(
        "sunshine_sessions", _id(),
        _fk("host_id", "sunshine_hosts.id", "SET NULL"), _fk("address_id", "ip_addresses.id", "SET NULL"),
        _fk("user_id", "users.id", "SET NULL"),
        sa.Column("address", sa.String(64), nullable=False), sa.Column("username", sa.String(128), nullable=False),
        sa.Column("host_name", sa.String(255)), sa.Column("host_unique_id", sa.String(128), nullable=False),
        sa.Column("gateway_host_id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", sa.String(64), nullable=False), sa.Column("app_id", sa.BigInteger(), nullable=False),
        sa.Column("app_name", sa.String(255), nullable=False), sa.Column("end_mode", sa.String(8), nullable=False),
        sa.Column("keep_seconds", sa.Integer(), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("stop_reason", sa.String(32)), _flag("stop_quit"), _ts("heartbeat_at"), _ts("created_at", now=True),
        _ts("started_at"), _ts("ended_at"), sa.Column("end_reason", sa.String(32)),
        sa.Column("stream", JSONB()), sa.Column("stats", JSONB()), _flag("app_open"), _ts("quit_at"),
        _int("quit_attempts", 0), sa.Column("quit_error", sa.Text()),
        sa.CheckConstraint("status IN ('reserved', 'connecting', 'active', 'closed', 'failed', 'expired')",
                           name="ck_sunshine_sessions_status"))
    for col in ("host_id", "address_id", "created_at"):
        op.create_index(f"ix_sunshine_sessions_{col}", "sunshine_sessions", [col])
    op.create_index("uq_sunshine_sessions_live", "sunshine_sessions", ["host_unique_id"], unique=True,
                    postgresql_where=sa.text("status IN ('connecting', 'active')"))
    op.create_index("uq_sunshine_sessions_request", "sunshine_sessions", ["user_id", "request_id"], unique=True)
    op.create_index("ix_sunshine_sessions_app_open", "sunshine_sessions", ["host_unique_id"],
                    postgresql_where=sa.text("app_open"))


def downgrade() -> None:
    op.drop_table("sunshine_sessions")
    op.drop_table("sunshine_grants")
    op.drop_table("sunshine_hosts")
