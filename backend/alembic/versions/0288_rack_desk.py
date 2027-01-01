"""機架型態新增辦公桌（desk）：固定腳或升降桌，主機放在桌面上或桌下的地板。

`leg_type` 只有辦公桌用：fixed＝固定腳、adjustable＝升降桌；null＝固定腳。`casters`＝有沒有輪子，null＝沒有。桌面離地高度存在既有的 `row_height_mm`。

Revision ID: 0288_rack_desk
Revises: 0287_power_wiring
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0288_rack_desk"
down_revision: str | None = "0287_power_wiring"
branch_labels = None
depends_on = None

_KINDS_OLD = "'rack','industrial','shelf','wire_shelf','wood_shelf','angle_shelf','kallax','lackrack'"


def upgrade() -> None:
    op.drop_constraint("ck_racks_kind_valid", "racks", type_="check")
    op.create_check_constraint("ck_racks_kind_valid", "racks", f"kind IN ({_KINDS_OLD},'desk')")
    op.add_column("racks", sa.Column("leg_type", sa.String(16), nullable=True))
    op.add_column("racks", sa.Column("casters", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("racks", "casters")
    op.drop_column("racks", "leg_type")
    # 併回一般層架：高度欄位的意思不同，清掉用預設
    op.execute("UPDATE racks SET kind='shelf', row_height_mm=NULL, finish=NULL WHERE kind='desk'")
    op.drop_constraint("ck_racks_kind_valid", "racks", type_="check")
    op.create_check_constraint("ck_racks_kind_valid", "racks", f"kind IN ({_KINDS_OLD})")
