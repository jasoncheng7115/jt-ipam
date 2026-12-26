"""rack_reservations.created_by 的索引：刪除使用者時不必掃整張表

Revision ID: 0272_rack_reservation_fk_index
Revises: 0271_relay_nodes
"""
from __future__ import annotations

from alembic import op

revision: str = "0272_rack_reservation_fk_index"
down_revision: str | None = "0271_relay_nodes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_rack_reservations_created_by", "rack_reservations", ["created_by"], if_not_exists=True)


def downgrade() -> None:
    op.drop_index("ix_rack_reservations_created_by", table_name="rack_reservations")
