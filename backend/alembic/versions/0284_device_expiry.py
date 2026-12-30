"""devices.expires_on／replace_months：到期日與更換週期（耗材、UPS 電池、零食包）

Revision ID: 0284_device_expiry
Revises: 0283_device_on_top
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0284_device_expiry"
down_revision: str | None = "0283_device_on_top"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("expires_on", sa.Date()))
    op.add_column("devices", sa.Column("replace_months", sa.SmallInteger()))


def downgrade() -> None:
    op.drop_column("devices", "replace_months")
    op.drop_column("devices", "expires_on")
