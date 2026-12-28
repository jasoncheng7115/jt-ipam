"""card_models.drives、span：5.25 吋與 3.5 吋外接槽的配件裝幾顆磁碟、占幾槽

Revision ID: 0281_drive_bay_accessories
Revises: 0280_floor_layout
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0281_drive_bay_accessories"
down_revision: str | None = "0280_floor_layout"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("card_models", sa.Column("drives", sa.String(16), nullable=True))
    op.add_column("card_models", sa.Column("span", sa.SmallInteger(), nullable=False, server_default="1"))
    op.create_check_constraint("ck_card_models_span", "card_models", "span BETWEEN 1 AND 6")


def downgrade() -> None:
    op.drop_constraint("ck_card_models_span", "card_models", type_="check")
    op.drop_column("card_models", "span")
    op.drop_column("card_models", "drives")
