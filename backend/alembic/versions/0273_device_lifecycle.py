"""devices：資產生命週期（狀態、資產編號、採購日、保固到期日、停止支援日）

Revision ID: 0273_device_lifecycle
Revises: 0272_rack_reservation_fk_index
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0273_device_lifecycle"
down_revision: str | None = "0272_rack_reservation_fk_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("lifecycle", sa.String(16), nullable=False, server_default="active"))
    op.add_column("devices", sa.Column("asset_tag", sa.Text()))
    for name in ("purchased_on", "warranty_until", "support_until"):
        op.add_column("devices", sa.Column(name, sa.Date()))
    op.create_check_constraint(op.f("ck_devices_device_lifecycle_valid"), "devices",
                               "lifecycle IN ('planned','active','stock','retired')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_devices_device_lifecycle_valid"), "devices", type_="check")
    for name in ("support_until", "warranty_until", "purchased_on", "asset_tag", "lifecycle"):
        op.drop_column("devices", name)
