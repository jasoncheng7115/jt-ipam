"""裝在裝置上的擴充卡（card_models、device_cards、device_ports.card_id／card_port）

連接埠多的兩欄既有資料都是空的，不必回填；有 card_id 的埠，各整合的同步不清除。

Revision ID: 0277_device_cards
Revises: 0276_module_library
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0277_device_cards"
down_revision: str | None = "0276_module_library"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column]:
    return [sa.Column(n, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False) for n in ("created_at", "updated_at")]


def upgrade() -> None:
    op.create_table(
        "card_models",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("manufacturer", sa.String(128), nullable=False, server_default=""),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("part_number", sa.String(128)),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("height", sa.String(2)),
        sa.Column("ports", JSONB, nullable=False, server_default="[]"),
        sa.Column("library_key", sa.String(200), nullable=False, unique=True),
        sa.Column("customized", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("description", sa.Text),
        *_stamps(),
        sa.CheckConstraint("height IS NULL OR height IN ('fh','lp')", name="ck_card_models_height"),
    )
    op.create_table(
        "device_cards",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("device_id", UUID(as_uuid=True), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bay_key", sa.String(32), nullable=False),
        sa.Column("card_model_id", UUID(as_uuid=True), sa.ForeignKey("card_models.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("serial", sa.String(128)),
        sa.Column("notes", sa.Text),
        *_stamps(),
        sa.UniqueConstraint("device_id", "bay_key", name="uq_device_cards_slot"),
    )
    op.create_index("ix_device_cards_card_model_id", "device_cards", ["card_model_id"])
    op.add_column("device_ports", sa.Column("card_id", UUID(as_uuid=True), sa.ForeignKey(
        "device_cards.id", ondelete="SET NULL", name="fk_device_ports_card_id")))
    op.add_column("device_ports", sa.Column("card_port", sa.Integer))
    op.create_index("uq_device_ports_card_port", "device_ports", ["card_id", "card_port"], unique=True,
                    postgresql_where=sa.text("card_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("uq_device_ports_card_port", table_name="device_ports")
    op.drop_column("device_ports", "card_port")
    op.drop_column("device_ports", "card_id")
    op.drop_table("device_cards")
    op.drop_table("card_models")
