"""拓樸圖的儲存版面與預設（個人與全站）。

客戶 2026-12-16：拉好的拓樸版面可以存並設預設，不必每次打開都重新排。

Revision ID: 0258_topology_layouts
Revises: 0257_vpn_remote_name
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0258_topology_layouts"
down_revision: str | None = "0257_vpn_remote_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "topology_layouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("view", sa.String(16), nullable=False),
        sa.Column("positions", postgresql.JSONB(), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("updated_by", sa.String(150)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_topology_layouts_view", "topology_layouts", ["view"])
    op.create_index("ix_topology_layouts_owner_id", "topology_layouts", ["owner_id"])
    op.create_table(
        "topology_layout_defaults",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("view", sa.String(16), nullable=False),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("topology_layouts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_topology_layout_defaults_layout_id", "topology_layout_defaults", ["layout_id"])
    op.create_index("uq_topology_layout_default_user", "topology_layout_defaults", ["user_id", "view"], unique=True,
                    postgresql_where=sa.text("user_id IS NOT NULL"))
    op.create_index("uq_topology_layout_default_site", "topology_layout_defaults", ["view"], unique=True,
                    postgresql_where=sa.text("user_id IS NULL"))


def downgrade() -> None:
    op.drop_table("topology_layout_defaults")
    op.drop_table("topology_layouts")
