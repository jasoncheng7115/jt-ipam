"""接線圖的電力線：插座在哪一台 PDU（UPS）的哪一孔、電源埠在圖上的哪一孔、拖過的走線

`power_outlets.device_id` 是「插座供電給誰」的舊欄位，所以插座所在的設備另外放 `source_device_id`。

Revision ID: 0287_power_wiring
Revises: 0286_board_panels
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0287_power_wiring"
down_revision: str | None = "0286_board_panels"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("power_outlets", sa.Column("source_device_id", UUID(as_uuid=True),
                                             sa.ForeignKey("devices.id", ondelete="SET NULL")))
    op.add_column("power_outlets", sa.Column("model_outlet", sa.String(128)))
    op.create_index("ix_power_outlets_source_device_id", "power_outlets", ["source_device_id"])
    op.create_index("uq_power_outlets_hole", "power_outlets", ["source_device_id", "model_outlet"], unique=True,
                    postgresql_where=sa.text("source_device_id IS NOT NULL AND model_outlet IS NOT NULL"))
    op.add_column("device_power_ports", sa.Column("model_port", sa.String(128)))
    op.add_column("device_power_ports", sa.Column("route", JSONB(none_as_null=True)))


def downgrade() -> None:
    op.drop_column("device_power_ports", "route")
    op.drop_column("device_power_ports", "model_port")
    op.drop_index("uq_power_outlets_hole", table_name="power_outlets")
    op.drop_index("ix_power_outlets_source_device_id", table_name="power_outlets")
    op.drop_column("power_outlets", "model_outlet")
    op.drop_column("power_outlets", "source_device_id")
