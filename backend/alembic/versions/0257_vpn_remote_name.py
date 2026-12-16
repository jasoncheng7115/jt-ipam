"""VPN 通道的遠端名稱（例如 DrayTek LAN-to-LAN 設定檔名稱），拓樸的遠端站點節點用它命名。

客戶 2026-12-16：兩台 Vigor 的撥入設定檔沒有對端位址，站點節點的名稱只剩設定檔編號 1～4，兩台撞名。

Revision ID: 0257_vpn_remote_name
Revises: 0256_port_vlans
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0257_vpn_remote_name"
down_revision: str | None = "0256_port_vlans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vpn_tunnels", sa.Column("remote_name", sa.String(255)))


def downgrade() -> None:
    op.drop_column("vpn_tunnels", "remote_name")
