"""型號庫的擴充卡與電源模組（module_library）

內容由程式匯入（隨附一份，之後每週更新），遷移只建表。裝置型號的插槽（device_models.components.bays）
從名稱改成帶代號與種類的資料，由下一次匯入型號庫時補上；沒補到的在讀取時換算。

Revision ID: 0276_module_library
Revises: 0275_device_front_bezel
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0276_module_library"
down_revision: str | None = "0275_device_front_bezel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "module_library",
        sa.Column("slug", sa.String(160), primary_key=True),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("blob_sha", sa.String(64), nullable=False),
        sa.Column("manufacturer", sa.String(128), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("part_number", sa.String(128)),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("data", JSONB, nullable=False),
        sa.Column("search", sa.Text, nullable=False),
    )
    op.create_index("ix_module_library_kind", "module_library", ["kind"])


def downgrade() -> None:
    op.drop_table("module_library")
