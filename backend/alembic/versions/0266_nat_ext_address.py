"""nat_translations.ext_address：NAT 規則對外的位址

防火牆同一個介面有好幾個公網位址時，只有介面名稱分不出規則是對哪一個開的。
下一輪防火牆同步會填上；對不到單一位址（別名、介面位址、網段）的是 NULL。

Revision ID: 0266_nat_ext_address
Revises: 0265_sunshine
Create Date: 2026-12-24
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0266_nat_ext_address"
down_revision: str | None = "0265_sunshine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("nat_translations", sa.Column("ext_address", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("nat_translations", "ext_address")
