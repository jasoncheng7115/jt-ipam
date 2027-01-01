"""主機板的背板：card_models.panel（孔的種類、位置與名稱）

Revision ID: 0286_board_panels
Revises: 0285_rack_wiring
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0286_board_panels"
down_revision: str | None = "0285_rack_wiring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("card_models", sa.Column("panel", JSONB(none_as_null=True)))


def downgrade() -> None:
    op.drop_column("card_models", "panel")
