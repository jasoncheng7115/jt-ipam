"""devices.front_layout、rear_layout：同一型號有多種硬碟配置時，這一台是哪一種（NULL＝照型號預設）

Revision ID: 0278_device_layouts
Revises: 0277_device_cards
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0278_device_layouts"
down_revision: str | None = "0277_device_cards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for side in ("front", "rear"):
        op.add_column("devices", sa.Column(f"{side}_layout", sa.String(40), nullable=True))


def downgrade() -> None:
    for side in ("rear", "front"):
        op.drop_column("devices", f"{side}_layout")
