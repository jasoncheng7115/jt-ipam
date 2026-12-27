"""devices.front_bezel：可拆的前蓋板有沒有裝（NULL＝照型號預設），機櫃圖要不要蓋上

Revision ID: 0275_device_front_bezel
Revises: 0274_device_rack_ears
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0275_device_front_bezel"
down_revision: str | None = "0274_device_rack_ears"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("front_bezel", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("devices", "front_bezel")
