"""devices.mgmt_address：遠端管理介面（iDRAC、iLO、IPMI、Intel vPro…）的位址或網址，由人填

Revision ID: 0279_device_mgmt_address
Revises: 0278_device_layouts
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0279_device_mgmt_address"
down_revision: str | None = "0278_device_layouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("mgmt_address", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("devices", "mgmt_address")
