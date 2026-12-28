"""devices.side_*：直立裝在機櫃側邊（長條 PDU），不佔 U 位；devices.on_edge：桌上型設備立起來擺

Revision ID: 0282_device_side_mount
Revises: 0281_drive_bay_accessories
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0282_device_side_mount"
down_revision: str | None = "0281_drive_bay_accessories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("side_mount", sa.String(5), nullable=True))
    op.add_column("devices", sa.Column("side_col", sa.SmallInteger(), nullable=False, server_default="0"))
    op.add_column("devices", sa.Column("side_u", sa.SmallInteger(), nullable=True))
    op.add_column("devices", sa.Column("side_len", sa.SmallInteger(), nullable=True))
    op.add_column("devices", sa.Column("side_flip", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("devices", sa.Column("on_edge", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_check_constraint("ck_devices_side_mount", "devices", "side_mount IS NULL OR side_mount IN ('left','right')")


def downgrade() -> None:
    op.drop_constraint("ck_devices_side_mount", "devices", type_="check")
    for c in ("on_edge", "side_flip", "side_len", "side_u", "side_col", "side_mount"):
        op.drop_column("devices", c)
