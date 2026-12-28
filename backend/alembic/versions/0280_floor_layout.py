"""locations：房間寬深（mm）、平面圖上的房間物件、底圖透明度

三個都可空：沒設定的機房照原本的樣子顯示（有底圖就依底圖比例，座標不動）。

Revision ID: 0280_floor_layout
Revises: 0279_device_mgmt_address
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0280_floor_layout"
down_revision: str | None = "0279_device_mgmt_address"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("room_width_mm", sa.Integer(), nullable=True))
    op.add_column("locations", sa.Column("room_depth_mm", sa.Integer(), nullable=True))
    op.add_column("locations", sa.Column("floor_objects", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("locations", sa.Column("floor_plan_opacity", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("locations", "floor_plan_opacity")
    op.drop_column("locations", "floor_objects")
    op.drop_column("locations", "room_depth_mm")
    op.drop_column("locations", "room_width_mm")
