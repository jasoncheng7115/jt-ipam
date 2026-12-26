"""sunshine_pairings：Sunshine 的配對資料改由 jt-ipam 加密保管

以前存在 Gateway 自己的檔案裡（沒有加密，也不在備份裡）。改存這裡之後，任何一台 Gateway 都能替同一台 PC 服務，
換主機也不必重新配對。舊檔由後端在升級後第一次用到時搬進來（sunshine_gateway.import_legacy）。

Revision ID: 0270_sunshine_pairings
Revises: 0269_device_models_rack_resv
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0270_sunshine_pairings"
down_revision: str | None = "0269_device_models_rack_resv"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sunshine_pairings",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("address", sa.String(64), nullable=False),
        sa.Column("http_port", sa.Integer(), nullable=False),
        sa.Column("data_enc", sa.LargeBinary(), nullable=True),
        sa.Column("data_nonce", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_sunshine_pairings"))


def downgrade() -> None:
    op.drop_table("sunshine_pairings")
