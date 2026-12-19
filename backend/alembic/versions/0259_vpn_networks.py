"""VPN 通道的本端 / 遠端網段，用來配對站對站 VPN 的兩端。

客戶 2026-12-18：DrayTek CLI 把撥入設定檔的遠端閘道 198.51.100.221 印成 `198.51.100.2200000000000000000`，
撥入端拿不到對方位址；兩端的網段剛好相反，可以用來配對。

Revision ID: 0259_vpn_networks
Revises: 0258_topology_layouts
Create Date: 2026-12-18
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0259_vpn_networks"
down_revision: str | None = "0258_topology_layouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vpn_tunnels", sa.Column("a_networks", postgresql.ARRAY(sa.String(64))))
    op.add_column("vpn_tunnels", sa.Column("b_networks", postgresql.ARRAY(sa.String(64))))


def downgrade() -> None:
    op.drop_column("vpn_tunnels", "b_networks")
    op.drop_column("vpn_tunnels", "a_networks")
