"""機櫃接線圖：cables.route（手動調整過的走線）、device_ports.model_port（這個埠是型號圖上的哪一孔）

Revision ID: 0285_rack_wiring
Revises: 0284_device_expiry
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0285_rack_wiring"
down_revision: str | None = "0284_device_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cables", sa.Column("route", JSONB()))
    op.add_column("device_ports", sa.Column("model_port", sa.String(128)))


def downgrade() -> None:
    op.drop_column("device_ports", "model_port")
    op.drop_column("cables", "route")
