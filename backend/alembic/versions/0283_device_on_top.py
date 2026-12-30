"""devices.side_mount 多一個值 top：放在機櫃頂端（零食包、小主機），不佔 U 位；左右位置沿用 rack_slot

Revision ID: 0283_device_on_top
Revises: 0282_device_side_mount
"""
from __future__ import annotations

from alembic import op

revision: str = "0283_device_on_top"
down_revision: str | None = "0282_device_side_mount"
branch_labels = None
depends_on = None


def _check(values: str) -> None:
    op.drop_constraint("ck_devices_side_mount", "devices", type_="check")
    op.create_check_constraint("ck_devices_side_mount", "devices", f"side_mount IS NULL OR side_mount IN ({values})")


def upgrade() -> None:
    _check("'left','right','top'")


def downgrade() -> None:
    op.execute("UPDATE devices SET side_mount = NULL WHERE side_mount = 'top'")
    _check("'left','right'")
