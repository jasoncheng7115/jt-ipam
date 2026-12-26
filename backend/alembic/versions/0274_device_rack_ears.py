"""devices.rack_ears：有沒有裝機架耳（安裝托架），機櫃圖要不要畫

Revision ID: 0274_device_rack_ears
Revises: 0273_device_lifecycle
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0274_device_rack_ears"
down_revision: str | None = "0273_device_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("rack_ears", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("devices", "rack_ears")
